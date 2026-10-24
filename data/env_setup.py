import os
from dotenv import load_dotenv

load_dotenv()

# This matches data/docker-compose.yaml. Set MONGO_URI to override it.
MONGO_URI = os.environ.get(
    "MONGO_URI", "mongodb://root:password@localhost:27017/"
)
