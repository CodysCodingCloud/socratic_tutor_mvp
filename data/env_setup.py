import os
import csv
import json
import glob
from pymongo import MongoClient, ASCENDING, database
from dotenv import load_dotenv
load_dotenv()

MONGO_ROOT_USER = os.environ.get("MONGO_URI", "root")
MONGO_ROOT_PASSWORD = os.environ.get("MONGO_URI", "password")
MONGO_HOST = os.environ.get("MONGO_URI", "localhost")
MONGO_PORT = int(os.environ.get("MONGO_URI", "27017"))
ENV = os.environ.get("MONGO_URI", "DEV")


def get_mongo_uri():
    # mongodb://root:password@localhost:27017/
    url_builder = f"mongodb://{MONGO_ROOT_USER}:{MONGO_ROOT_PASSWORD}@{MONGO_HOST}/"
    if ENV == "PRODUCTION":
        url_builder += "?retryWrites=true&w=majority"
    return os.environ.get("MONGO_URI", url_builder)


MONGO_URI = get_mongo_uri()
