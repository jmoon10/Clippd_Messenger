import pymongo
from itemadapter import ItemAdapter


class MongoPipeline:
    collection_name = "team_rankings"

    def __init__(self, mongo_uri, mongo_db):
        self.mongo_uri = mongo_uri
        self.mongo_db = mongo_db

    @classmethod
    def from_crawler(cls, crawler):
        return cls(
            mongo_uri=crawler.settings.get("MONGO_URI"),
            mongo_db=crawler.settings.get("MONGO_DB") or "clippd_rankings",
        )

    def open_spider(self):
        self.client = pymongo.MongoClient(self.mongo_uri)
        self.db = self.client[self.mongo_db]

    def close_spider(self):
        self.client.close()

    def process_item(self, item):
        document = ItemAdapter(item).asdict()
        team = {key: document[key] for key in ("division", "name", "gender")}
        self.db[self.collection_name].update_one(team, {"$set": document}, upsert=True)
        return item
