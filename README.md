# Clippd team rankings

Look up one team's current national golf ranking with Scrapy and save it to MongoDB.

## Run a lookup

From the repository root, activate the existing virtual environment and enter the directory containing `scrapy.cfg`.

```bash
source .venv/bin/activate
cd clippd_messenger
scrapy crawl rankings -a team="Oklahoma State University" -a division=1 -a gender=men -O -:json
```

This prints the result and saves it to MongoDB. To preview without writing to MongoDB, add `-s ITEM_PIPELINES='{}'` to the command.

Example from [Clippd's November 19, 2026 leaderboard](https://scoreboard.clippd.com/rankings/leaderboard?rankingType=Team&gender=Men&division=NCAA+Division+I&season=2027)

```json
[
  {"division": "NCAA Division I", "name": "Oklahoma State University", "gender": "men", "ranking": 1}
]
```

Use Clippd's full school name or its short leaderboard name. The spider ignores case and accepts `men` or `women`. Division defaults to NCAA Division I and gender defaults to men. Use `1`, `2`, or `3` for NCAA divisions. The spider also accepts `NAIA`, `NJCAA I`, `NJCAA II`, and `NJCAA III`.

## Specify a RankingItem in Python

Run this from the same directory as `scrapy.cfg`. Change the three fields in `team` to select a different team.

```python
from scrapy.crawler import CrawlerProcess
from scrapy.utils.project import get_project_settings

from clippd_messenger.items import RankingItem
from clippd_messenger.spiders.rankings import RankingsSpider

team = RankingItem(name="Oklahoma State University", division="1", gender="men")

process = CrawlerProcess(get_project_settings())
process.crawl(RankingsSpider, team=team)
process.start()
```

The spider sends the team filters to the JSON search used by [Clippd's rankings page](https://scoreboard.clippd.com/rankings). This covers teams beyond the initially visible rows. It checks the returned division, gender and exact full or short name because search can also return partial matches. It yields a new `RankingItem` with the full school name and integer `rank` from Clippd. The input object stays unchanged. Missing, ambiguous or unranked results produce a warning and leave any saved rank unchanged.

## MongoDB and tests

Set `MONGO_URI` and `MONGO_DB` in the repository root's `.env`. The defaults are local MongoDB and the database `clippd_rankings`. The pipeline updates the matching document in `team_rankings` or inserts one on the first lookup. It matches on division, full school name and gender, so repeated runs keep the latest successful ranking for each team.

The existing environment includes Scrapy, PyMongo and python-dotenv. For a fresh virtual environment, install them with `python -m pip install "Scrapy>=2.14,<3" "pymongo>=4,<5" python-dotenv`.

Run the offline tests from the directory containing `scrapy.cfg` with `python -m unittest discover -s tests -v`.
