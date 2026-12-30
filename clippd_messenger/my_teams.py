import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from functools import cache

import pymongo
import requests
from dotenv import load_dotenv
from scrapy.crawler import CrawlerProcess
from scrapy.utils.project import get_project_settings

from clippd_messenger.items import RankingItem
from clippd_messenger.spiders.rankings import RankingsSpider

load_dotenv()


@cache
def get_collection():
    client = pymongo.MongoClient(os.getenv("MONGO_URI"), serverSelectionTimeoutMS=10000)
    return client[os.getenv("MONGO_DB") or "clippd_rankings"]["team_rankings"]


def team_details(team):
    return f"{team['division']} · {team['gender'].title()}"


def team_label(team):
    return f"{team['name']}\n{team_details(team)}"


def lookup_ranking(team):
    # A long-lived bot can't restart Scrapy's reactor for each command.
    # Reuse the Scrapy spider's search and matching rules.
    spider = RankingsSpider(team=team)
    response = requests.get(
        spider.search_url(),
        headers={"Accept": "application/json", "User-Agent": spider.custom_settings["USER_AGENT"]},
        timeout=15,
    )
    response.raise_for_status()
    return next(spider.parse(response), None)


def refresh_team(team):
    """Keep the last known rank when Clippd cannot confirm a new one."""
    try:
        item = lookup_ranking(RankingItem(
            name=team["name"], division=team["division"], gender=team["gender"]
        ))
    except requests.RequestException:
        item = None
    if item is None:
        return dict(team, stale=True)

    # A team removed during the lookup should not be added back.
    result = get_collection().update_one(
        {"_id": team["_id"]}, {"$set": {"ranking": item.ranking}}
    )
    if not result.matched_count:
        return None
    return dict(team, ranking=item.ranking)


def refresh_followed_teams():
    teams = get_teams()
    with ThreadPoolExecutor(max_workers=4) as pool:
        return [team for team in pool.map(refresh_team, teams) if team is not None]


def add_team(user_input: dict):
    team = RankingItem(
        name=user_input["name"],
        division=user_input.get("division", "1"),
        gender=user_input.get("gender", "men"),
    )
    item = lookup_ranking(team)
    if item is None:
        return (
            f"No unique ranked match for {team.name}.\n"
            f"{team.division} · {team.gender.title()}\n\n"
            "Check the full or short school name, division and gender. See /help."
        )

    document = asdict(item)
    key = {field: document[field] for field in ("name", "division", "gender")}
    result = get_collection().update_one(key, {"$setOnInsert": document}, upsert=True)
    if result.upserted_id is None:
        return f"Already following\n\n{team_label(document)}"
    return f"⛳ Now following\n\n{team_label(document)} · #{item.ranking}"


def remove_team(team_name, division=None, gender=None):
    name = team_name.strip()
    if not name:
        return "Usage: /remove <team>"
    query = {"name": {"$regex": re.escape(name), "$options": "i"}}
    if division is not None:
        query["division"] = division
    if gender is not None:
        query["gender"] = gender

    collection = get_collection()
    matches = list(collection.find(query))
    exact = [team for team in matches if team["name"].casefold() == name.casefold()]
    matches = exact or matches
    if not matches:
        return f"You aren't following {name}."
    if len(matches) > 1:
        example = matches[0]
        return (
            "Multiple matches. Nothing removed.\n\n"
            "Check /teams, then include the division and gender. For example\n"
            f"/remove {example['name']} {example['division']} {example['gender']}"
        )

    team = matches[0]
    if collection.delete_one({"_id": team["_id"]}).deleted_count:
        return f"Removed from your list\n\n{team_label(team)}"
    return f"You aren't following {name}."


def get_teams():
    return list(get_collection().find())


def is_following(user_input: dict):
    find = {
        "name": {"$regex": re.escape(user_input["name"]), "$options": "i"},
        "division": user_input["division"],
        "gender": user_input["gender"],
    }
    return get_collection().find_one(find) is not None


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
