import json
import unittest
from dataclasses import asdict
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlsplit

from scrapy.http import TextResponse

from clippd_messenger.items import RankingItem
from clippd_messenger.pipelines import MongoPipeline
from clippd_messenger.spiders.rankings import RankingsSpider


OKLAHOMA_STATE = {
    "division": "NCAA Division I",
    "schoolName": "Oklahoma State University",
    "boardName": "Oklahoma State",
    "gender": "Men",
    "rank": 1,
}


def search_response(*rows):
    return TextResponse(
        url="https://scoreboard.clippd.com/api/search/rankings",
        body=json.dumps({"result": "success", "results": rows}).encode(),
        encoding="utf-8",
    )


class RankingsTests(unittest.IsolatedAsyncioTestCase):
    async def test_request_uses_team_filters(self):
        spider = RankingsSpider(team="Texas A&M", division="D2", gender="Women’s")
        request = await anext(spider.start())
        params = parse_qs(urlsplit(request.url).query)
        self.assertEqual(params["query"], ["Texas A&M"])
        self.assertEqual(params["rankingType"], ["Team"])
        self.assertEqual(params["division"], ["NCAA Division II"])
        self.assertEqual(params["gender"], ["Women"])

    def test_item_lookup_uses_returned_rank(self):
        team = RankingItem(name="Oklahoma State University", division="Division 1")
        spider = RankingsSpider(team=team)
        response = search_response(
            dict(OKLAHOMA_STATE, schoolName="Southeastern Oklahoma State University"),
            dict(OKLAHOMA_STATE, gender="Women"),
            dict(OKLAHOMA_STATE, division="NCAA Division III"),
            dict(OKLAHOMA_STATE, rank=12),
        )
        self.assertEqual(list(spider.parse(response)), [
            RankingItem(name=team.name, division="NCAA Division I", gender="men", ranking=12)
        ])
        self.assertIsNone(team.ranking)

    def test_short_name_returns_official_name(self):
        spider = RankingsSpider(team=" oklahoma  STATE ")
        [item] = spider.parse(search_response(OKLAHOMA_STATE))
        self.assertEqual(item.name, "Oklahoma State University")
        self.assertEqual(item.ranking, 1)

    def test_no_item_for_missing_ambiguous_or_unranked_team(self):
        spider = RankingsSpider(team="Oklahoma State University")
        for rows in ([], [OKLAHOMA_STATE] * 2, [dict(OKLAHOMA_STATE, rank=None)],
                     [dict(OKLAHOMA_STATE, rank=0)], [{}]):
            with self.subTest(rows=rows), self.assertLogs("rankings", "WARNING"):
                self.assertEqual(list(spider.parse(search_response(*rows))), [])

    def test_rejects_bad_inputs(self):
        for args in ({"team": " "}, {"team": "Auburn", "gender": "other"},
                     {"team": "Auburn", "division": "4"}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                RankingsSpider(**args)

    def test_mongo_updates_by_team_in_configured_database(self):
        crawler = MagicMock(settings={"MONGO_DB": "custom_rankings"})
        pipeline = MongoPipeline.from_crawler(crawler)
        self.assertEqual(pipeline.mongo_db, "custom_rankings")
        pipeline.db = MagicMock()
        item = RankingItem(division="1", name="Oklahoma State University", ranking=1)
        self.assertIs(pipeline.process_item(item), item)
        pipeline.db["team_rankings"].update_one.assert_called_once_with(
            {"division": "NCAA Division I", "gender": "men", "name": item.name},
            {"$set": asdict(item)},
            upsert=True,
        )
