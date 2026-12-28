import warnings
from cryptography.utils import CryptographyDeprecationWarning

warnings.filterwarnings(
    "ignore",
    message="DSA is deprecated.*",
    category=CryptographyDeprecationWarning,
)

import os
from dotenv import load_dotenv

load_dotenv()

URI = os.getenv("MONGO_URI")
DB = os.getenv("MONGO_DB")

import pymongo
from pandas import DataFrame

client = pymongo.MongoClient(f"{URI}")
db = client[f"{DB}"]
collection = db["team_rankings"]

df = DataFrame(list(collection.find()))
team_list = []

for index, team in df.iterrows():
    team_list.append(f"{team['name']} is now rank {team['ranking']}!")

message = "\n".join(team_list)