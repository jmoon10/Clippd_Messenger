import os
import re
import pymongo
from dotenv import load_dotenv
from pandas import DataFrame

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI")
MONGO_DB = os.getenv("MONGO_DB")

client = pymongo.MongoClient(f"{MONGO_URI}")
db = client[f"{MONGO_DB}"]
collection = db["team_rankings"]

from scrapy.crawler import CrawlerProcess
from scrapy.utils.project import get_project_settings

from clippd_messenger.items import RankingItem
from clippd_messenger.spiders.rankings import RankingsSpider

def add_team(user_input: dict):
    if is_following(user_input):
        print("You are already following this Team!")
        return

    team = RankingItem(name=user_input["name"], division=user_input["division"], gender=user_input["gender"])

    process = CrawlerProcess(get_project_settings())
    process.crawl(RankingsSpider, team=team)
    process.start()


def remove_team(team_name):
    removed_team = collection.find_one_and_delete({"name": {"$regex": re.escape(team_name), "$options": "i"}})
    if removed_team:
        print(f"Removed {removed_team["name"]} from your list!")
    else:
        print(f"You do not follow {team_name}!")

def get_teams():
    df = DataFrame(list(collection.find()))
    return df.to_dict("records")

def is_following(user_input: dict):
    find = {
        "name": {"$regex": re.escape(user_input["name"]), "$options": "i"},
        "division": user_input["division"],
        "gender": user_input["gender"]
    }
    team  = collection.find_one(find)

    if team:
        return True
    return False


def refresh_rankings():
    process = CrawlerProcess(get_project_settings())
    teams = get_teams()

    for team in teams:
        item = RankingItem(
            name=team["name"],
            division=team["division"],
            gender=team["gender"]
        )
        process.crawl(RankingsSpider, team=item)

    process.start()