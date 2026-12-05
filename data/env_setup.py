import os
from dotenv import load_dotenv

load_dotenv()

# This matches data/docker-compose.yaml. Set MONGO_URI to override it.
MONGO_URI = os.environ.get(
    "MONGO_URI", "mongodb://root:password@localhost:27018/"
)

# Database names. These must match the names the backend uses.
APP_DB_NAME = os.environ.get("APP_DB_NAME") or "app_db"
CC_DB_NAME = os.environ.get("CC_DB_NAME") or "common_core"
