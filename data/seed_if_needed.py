"""Seed only a completely fresh database; never overwrite partial or existing data."""
from pymongo import MongoClient
from env_setup import MONGO_URI, APP_DB_NAME, CC_DB_NAME
from createdb import init_databases

client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=10000)
client.admin.command('ping')
app = client[APP_DB_NAME]
cc = client[CC_DB_NAME]
app_names = set(app.list_collection_names())
cc_names = set(cc.list_collection_names())
expected_app = {'users', 'credentials'}
expected_cc = {'common_core_info', 'common_core_questions'}

if not ((app_names & expected_app) or (cc_names & expected_cc)):
    print('Fresh database: creating schema and loading curriculum.')
    # The project's existing createdb.py has schema creation within main().
    from createdb import init_databases
    init_databases()
elif expected_app <= app_names and expected_cc <= cc_names and all(
    cc[name].count_documents({}, limit=1) > 0 for name in expected_cc
):
    print('Database already initialized: preserving all data.')
else:
    raise SystemExit('Database is partially initialized. Refusing destructive reseed; inspect manually.')
