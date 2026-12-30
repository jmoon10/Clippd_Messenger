from urllib.parse import urlencode

import scrapy

from clippd_messenger.items import RankingItem


class RankingsSpider(scrapy.Spider):
    name = "rankings"
    allowed_domains = ["scoreboard.clippd.com"]
    # The scoreboard rejects Scrapy's default user agent with HTTP 403.
    custom_settings = {
        "USER_AGENT": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) ClippdMessenger/1.0 Safari/537.36"
        ),
    }

    def __init__(self, team: RankingItem | str, division="1", gender="men", **kwargs):
        super().__init__(**kwargs)
        if isinstance(team, str):
            team = RankingItem(name=team, division=division, gender=gender)
        self.team = team

    def search_url(self):
        # Omitting season selects Clippd's current rankings.
        params = {
            "rankingType": "Team",
            "gender": self.team.gender.title(),
            "division": self.team.division,
            "sortField": "rank",
            "query": self.team.name,
        }
        return f"https://scoreboard.clippd.com/api/search/rankings?{urlencode(params)}"

    async def start(self):
        yield scrapy.Request(self.search_url(), headers={"Accept": "application/json"})

    def _matches(self, row):
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("schoolName"), str)
            or not row["schoolName"].strip()
            or row.get("division") != self.team.division
            or row.get("gender") != self.team.gender.title()
        ):
            return False

        # Search also returns partial matches, including similarly named schools.
        return any(
            isinstance(name, str) and name.casefold() == self.team.name.casefold()
            for name in (row["schoolName"], row.get("boardName"))
        )

    def parse(self, response):
        try:
            data = response.json()
        except ValueError:
            self.logger.error("Clippd returned invalid JSON for %s", self.team)
            return
        if (
            not isinstance(data, dict)
            or data.get("result") != "success"
            or not isinstance(data.get("results"), list)
        ):
            self.logger.error("Unexpected Clippd search response for %s", self.team)
            return

        matches = [row for row in data["results"] if self._matches(row)]
        if len(matches) != 1:
            self.logger.warning("Found %d exact matches for %s", len(matches), self.team)
            return

        row = matches[0]
        rank = row.get("rank")
        if type(rank) is not int or rank < 1:
            self.logger.warning("No valid rank for %s", self.team)
            return

        yield RankingItem(
            division=row["division"],
            name=row["schoolName"],
            gender=row["gender"].lower(),
            ranking=rank,
        )
