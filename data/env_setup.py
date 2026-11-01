import os
from dotenv import load_dotenv

load_dotenv()

MONGO_ROOT_USER = os.environ.get("MONGO_ROOT_USER", "root")
MONGO_ROOT_PASSWORD = os.environ.get("MONGO_ROOT_PASSWORD", "password")
MONGO_HOST = os.environ.get("MONGO_HOST", "localhost")
MONGO_PORT = int(os.environ.get("MONGO_PORT", "27017"))
ENV = os.environ.get("ENV", "DEV")


def get_mongo_uri():
    url_builder = (
        f"mongodb://{MONGO_ROOT_USER}:{MONGO_ROOT_PASSWORD}"
        f"@{MONGO_HOST}:{MONGO_PORT}/?authSource=admin"
    )

    return os.environ.get("MONGO_URI", url_builder)


MONGO_URI = get_mongo_uri()