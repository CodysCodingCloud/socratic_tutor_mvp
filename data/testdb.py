import os
import csv
import json
import glob
from pymongo import MongoClient, ASCENDING,database
from dotenv import load_dotenv
from env_setup import *

def check_data():
    print("checking data")
    # Connect using root privileges to bypass administrative filters
    mongo_uri = MONGO_URI
    client = MongoClient(mongo_uri)
    
    # 1. Fetch all system database names present on the server disk
    try:
        db_names = client.list_database_names()
    except Exception as e:
        print(f"Connection Error: {e}")
        return

    # 2. Iterate through each database found
    for db_name in db_names:
        # Skip internal system management databases to keep output clean
        if db_name in ["admin", "config", "local"]:
            print(f"\nDatabase: {db_name} (Internal MongoDB System Database - Skipping)")
            continue
            
        print(f"\nDatabase: {db_name}")
        db_handle = client[db_name]
        
        try:
            col_names = db_handle.list_collection_names()
        except Exception as e:
            print(f"Failed to read collections for {db_name}: {e}")
            continue

        if not col_names:
            print("  (Empty database - No active collections found)")
            continue

        for col_name in col_names:
            if col_name.startswith("system."):
                continue
                
            try:
                count = db_handle[col_name].count_documents({})
                print(f"Collection: '{col_name}' {count} documents")
                
                if count > 0:
                    sample = db_handle[col_name].find_one()
                    if sample and "_id" in sample:
                        sample["_id"] = str(sample["_id"])
                    
                    sample_str = str(sample)
                    # if len(sample_str) > 120:
                        # sample_str = sample_str[:120] + "..."
                        
                    print(f"     Sample: {sample_str}")
            except Exception as e:
                print(f"Collection: '{col_name}' Error reading data count: {e}")


if __name__ == "__main__":
    # init_databases()
    check_data()
