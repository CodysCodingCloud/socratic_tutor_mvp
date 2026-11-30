#!/usr/bin/env bash
# bash t_mongo.sh 0 dev 5
STEP=${1:-"1"}
PYARG=${2:-"1"}


if [ "$STEP" = "0" ]; then
# docker run -d --name some-mongo -p 27017:27017 -v mongo-data:/data/db -e MONGO_INITDB_ROOT_USERNAME=root -e MONGO_INITDB_ROOT_PASSWORD=pass12345 mongo:latest
    docker compose up --build
elif [ "$STEP" = "1" ]; then
    docker compose up
elif [ "$STEP" = "2" ]; then
    python -m venv .venv
elif [ "$STEP" = "3" ]; then
    echo install reqs
    # source .venv/bin/activate
    python -m pip install -r requirements.txt
elif [ "$STEP" = "4" ]; then
    echo set up db: rebuild questions and standards, keep users
    # source .venv/bin/activate
    python createdb.py
elif [ "$STEP" = "5" ]; then
    echo set up db: rebuild everything, including users and credentials
    python createdb.py --reset-all
elif [ "$STEP" = "6" ]; then
    echo check db contents
    # source .venv/bin/activate
    python testdb.py
elif [ "$STEP" = "666" ]; then
    docker compose down -v
elif [ "$STEP" = "666d" ]; then
    echo deleting db contents
    # docker compose down -v
fi