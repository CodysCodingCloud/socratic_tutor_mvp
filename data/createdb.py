import os
import csv
import json
import glob
from pymongo import MongoClient, ASCENDING,database
from dotenv import load_dotenv
load_dotenv()
MONGO_ROOT_USER= os.environ.get("MONGO_URI", "root")
MONGO_ROOT_PASSWORD= os.environ.get("MONGO_URI", "password")
MONGO_HOST= os.environ.get("MONGO_URI", "localhost")
MONGO_PORT= int(os.environ.get("MONGO_URI", "27017"))
ENV = os.environ.get("MONGO_URI", "DEV")
def get_mongo_uri():
    # mongodb://root:password@localhost:27017/
    url_builder = f"mongodb://{MONGO_ROOT_USER}:{MONGO_ROOT_PASSWORD}@{MONGO_HOST}/"
    if ENV=="PRODUCTION":
        url_builder+="?retryWrites=true&w=majority"
    return os.environ.get("MONGO_URI", url_builder)
MONGO_URI=get_mongo_uri()
csv_path="common_cores_w_descriptions.csv"
json_glob_pattern="./mathcamps_data/*.conv.json"

user_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["email", "name"],
        "properties": {
            "email": {
                "bsonType": "string",
                "pattern": "^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$",
                "description": "must be a valid email address and is required"
            },
            "name": {
                "bsonType": "string",
                "description": "must be a string and is required"
            }
        }
    }
}
credential_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["userId", "passwordHash"],
        "properties": {
            "userId": {
                "bsonType": "objectId",
                "description": "must be a valid ObjectId matching the users collection"
            },
            "passwordHash": {
                "bsonType": "string",
                "description": "must be a secure password hash string and is required"
            },
            # "mfaSecret": {
            #     "bsonType": "string",
            #     "description": "optional multi-factor authentication secret string"
            # }
        }
    }
}
# cc_info_validator = {
#     "$jsonSchema": {
#         "bsonType": "object",
#         "required": [
#             "standardCode", "gradeLevel", "domainId", "domainName",
#             "clusterId", "clusterName", "standardLearningObjectiveText"
#         ],
#         "properties": {
#             "standardCode": {
#                 "bsonType": "string",
#                 "description": "Corresponds to 'Standard ID' (e.g., '8.EE.C.8' or 'CCSS.Math.Content.K.CC.A.1')"
#             },
#             "gradeLevel": {
#                 "bsonType": "string",
#                 "description": "Corresponds to 'Grade Level' (e.g., 'K', '8')"
#             },
#             "domainId": {
#                 "bsonType": "string",
#                 "description": "Corresponds to 'Domain ID' (e.g., 'CC', 'EE')"
#             },
#             "domainName": {
#                 "bsonType": "string",
#                 "description": "Corresponds to 'Domain Name' (e.g., 'Counting & Cardinality')"
#             },
#             "clusterId": {
#                 "bsonType": "string",
#                 "description": "Corresponds to 'Cluster ID' (e.g., 'A', 'C')"
#             },
#             "clusterName": {
#                 "bsonType": "string",
#                 "description": "Corresponds to 'Cluster Name' (e.g., 'Know number names...')"
#             },
#             "standardLearningObjectiveText": {
#                 "bsonType": "string",
#                 "description": "Corresponds to 'Standard Learning Objective Text'"
#             }
#         }
#     }
# }

cc_info_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["gradeLevel", "domains"],
        "properties": {
            "gradeLevel": {
                "bsonType": "string",
                "description": "The academic grade level (e.g., 'K', '8')"
            },
            "domains": {
                "bsonType": "array",
                "description": "List of mathematical domains within this grade level",
                "items": {
                    "bsonType": "object",
                    "required": ["domainId", "domainName", "clusters"],
                    "properties": {
                        "domainId": {"bsonType": "string"},
                        "domainName": {"bsonType": "string"},
                        "clusters": {
                            "bsonType": "array",
                            "description": "List of core clusters under this domain",
                            "items": {
                                "bsonType": "object",
                                "required": ["clusterId", "clusterName", "standards"],
                                "properties": {
                                    "clusterId": {"bsonType": "string"},
                                    "clusterName": {"bsonType": "string"},
                                    "standards": {
                                        "bsonType": "array",
                                        "description": "The actual target educational standards",
                                        "items": {
                                            "bsonType": "object",
                                            "required": ["standardCode", "standardLearningObjectiveText"],
                                            "properties": {
                                                "standardCode": {"bsonType": "string"},
                                                "standardLearningObjectiveText": {"bsonType": "string"}
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

cc_questions_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["id", "standardCode", "statement", "answer", "answerVerificationStatus"],
        "properties": {
            "id": {
                "bsonType": "string",
                "description": "Unique problem string identifier (e.g., '8.EE.C.8-0-0')"
            },
            "standardCode": {
                "bsonType": "string",
                "description": "Parent reference string mapping directly back to cc_info (e.g., '8.EE.C.8')"
            },
            "statement": {
                "bsonType": "string",
                "description": "The exact instructional math word problem text prompt"
            },
            "answer": {
                "bsonType": "string",
                "description": "The target expected literal evaluation answer output string"
            },
            "answerVerificationStatus": {
                "bsonType": "string",
                "enum": ["pass", "fail", "unchecked"],
                "description": "Status result tracking for algorithmic processing engines"
            },
            "equationCount": {
                "bsonType": "int",
                "description": "Count metric analyzing problem constraints"
            },
            "parsedSymbolicStruct": {
                "bsonType": "object",
                "required": ["equations", "question"],
                "description": "Deconstructed programmatic mapping elements of the problem",
                "properties": {
                    "variables": {
                        "bsonType": "array",
                        "description": "Array of named problem variables",
                        "items": {
                            "bsonType": "object",
                            "required": ["name"],
                            "properties": {
                                "name": {"bsonType": "string"},
                                "expression": {"bsonType": "string"}
                            }
                        }
                    },
                    "equations": {
                        "bsonType": "array",
                        "items": {
                            "bsonType": "object",
                            "required": ["lhs", "rhs"],
                            "properties": {
                                "lhs": {"bsonType": "string"},
                                "rhs": {"bsonType": "string"}
                            }
                        }
                    },
                    "question": {
                        "bsonType": "object",
                        "required": ["target", "dependsOn"],
                        "properties": {
                            "target": {"bsonType": "string"},
                            "dependsOn": {
                                "bsonType": "array",
                                "items": {"bsonType": "string"}
                            }
                        }
                    }
                }
            }
        }
    }
}

def init_data_cc(cc_db, csv_path=csv_path, flatter_ver=False):
    if os.path.exists(csv_path):
        if flatter_ver:
            print(f"\nProcessing CSV metadata definitions: {csv_path}...")
            info_docs = []
            with open(csv_path, mode="r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    doc = {
                        "gradeLevel": row.get("Grade Level"),
                        "domainId": row.get("Domain ID"),
                        "domainName": row.get("Domain Name"),
                        "clusterId": row.get("Cluster ID"),
                        "clusterName": row.get("Cluster Name"),
                        "standardCode": row.get("Standard ID"),
                        "standardLearningObjectiveText": row.get("Standard Learning Objective Text")
                    }
                    if doc["standardCode"]:  
                        info_docs.append(doc)

            if info_docs:
                cc_db.common_core_info.insert_many(info_docs)
                print(f" -> Successfully loaded {len(info_docs)} structural standards benchmarks.")

        else:
            print(f"\nProcessing CSV metadata definitions and nesting by Grade Tree: {csv_path}...")
            tree = {}
            with open(csv_path, mode="r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    # ⚠️ FIXED: Ensuring keys match the exact capitalization of your CSV data
                    grade = row.get("Grade Level")
                    domain_id = row.get("Domain ID")
                    domain_name = row.get("Domain Name")
                    cluster_id = row.get("Cluster ID")
                    cluster_name = row.get("Cluster Name")
                    standard_code = row.get("Standard ID")
                    objective_text = row.get("Standard Learning Objective Text")

                    if not standard_code or not grade:
                        continue

                    if grade not in tree:
                        tree[grade] = {}

                    if domain_id not in tree[grade]:
                        tree[grade][domain_id] = {
                            "domainName": domain_name,
                            "clusters": {}
                        }

                    if cluster_id not in tree[grade][domain_id]["clusters"]:
                        tree[grade][domain_id]["clusters"][cluster_id] = {
                            "clusterName": cluster_name,
                            "standards": []
                        }

                    tree[grade][domain_id]["clusters"][cluster_id]["standards"].append({
                        "standardCode": standard_code,
                        "standardLearningObjectiveText": objective_text
                    })

            final_documents = []
            for grade, domains_dict in tree.items():
                formatted_domains = []
                
                for d_id, d_data in domains_dict.items():
                    formatted_clusters = []
                    
                    for c_id, c_data in d_data["clusters"].items():
                        formatted_clusters.append({
                            "clusterId": c_id,
                            "clusterName": c_data["clusterName"],
                            "standards": c_data["standards"]
                        })
                    
                    formatted_domains.append({
                        "domainId": d_id,
                        "domainName": d_data["domainName"],
                        "clusters": formatted_clusters
                    })

                grade_doc = {
                    "gradeLevel": str(grade),
                    "domains": formatted_domains
                }
                final_documents.append(grade_doc)

            if final_documents:
                cc_db.common_core_info.insert_many(final_documents)
                print(f" -> Successfully consolidated curriculum data into {len(final_documents)} grade-level tree documents.")
    else:
        print(f"\n[Warning] CSV file target reference omitted or not found at path: {csv_path}")

def init_data_questions(cc_db:database.Database,json_glob_pattern=json_glob_pattern):
    json_files = glob.glob(json_glob_pattern)
    if json_files:
        print(
            f"\nProcessing {len(json_files)} structural algorithmic JSON data collections...")
        total_questions = 0

        for file_path in json_files:
            with open(file_path, mode="r", encoding="utf-8") as f:
                try:
                    questions_array = json.load(f)
                except json.JSONDecodeError:
                    print(
                        f" -> Skiped invalid or broken formatting payload context at: {file_path}")
                    continue

                transformed_questions = []
                for q in questions_array:
                    # Map the raw symbolic sub-objects to meet schema validator layouts
                    raw_struct = q.get("parsed_symbolic_struct", {})
                    raw_question_meta = raw_struct.get("question", {})

                    parsed_struct = {
                        "variables": raw_struct.get("variables", []),
                        "equations": [
                            {"lhs": str(eq.get("lhs")),
                             "rhs": str(eq.get("rhs"))}
                            for eq in raw_struct.get("equations", [])
                        ],
                        "question": {
                            "target": str(raw_question_meta.get("target", "x")),
                            "dependsOn": raw_question_meta.get("depends_on", [])
                        }
                    }

                    # Assemble final document payload conversion
                    clean_q = {
                        "id": q.get("id"),
                        "standardCode": q.get("standard_full") or q.get("standard"),
                        "statement": q.get("statement"),
                        "answer": q.get("answer"),
                        "answerVerificationStatus": q.get("answer_verification_status", "unchecked"),
                        "equationCount": int(q.get("equation_count", 0)),
                        "parsedSymbolicStruct": parsed_struct
                    }
                    transformed_questions.append(clean_q)

                if transformed_questions:
                    cc_db.common_core_questions.insert_many(
                        transformed_questions)
                    total_questions += len(transformed_questions)
                    print(
                        f" -> Loaded {len(transformed_questions)} elements extracted out from: {file_path}")

        print(
            f"\nPipeline finished. Loaded a grand total of {total_questions} questions.")
    else:
        print(
            f"\n[Warning] No JSON file arrays discovered matching the path search parameters: {json_glob_pattern}")


def init_data(app_db:database.Database,cc_db:database.Database):
    init_data_cc(cc_db)
    init_data_questions(cc_db)

def init_databases():
    # Connect to MongoDB
    client = MongoClient(MONGO_URI)
    print("Initializing schemas and indexes...")

    # --- APP_DB SETUP ---
    app_db = client["app_db"]
    app_db.drop_collection("users")
    app_db.drop_collection("credentials")

    app_db.create_collection("users", validator=user_validator)
    app_db.users.create_index([("email", ASCENDING)], unique=True)

    app_db.create_collection("credentials", validator=credential_validator)
    app_db.credentials.create_index([("userId", ASCENDING)], unique=True)

    # --- COMMON_CORE SETUP ---
    cc_db = client["common_core"]
    cc_db.drop_collection("common_core_info")
    cc_db.drop_collection("common_core_questions")

    cc_db.create_collection("common_core_info", validator=cc_info_validator)
    # cc_db.common_core_info.create_index(
    #     [("standardCode", ASCENDING)], unique=True)
    cc_db.common_core_info.create_index(
        [("gradeLevel", ASCENDING)], unique=True)

    cc_db.create_collection("common_core_questions",
                            validator=cc_questions_validator)
    cc_db.common_core_questions.create_index([("standardCode", ASCENDING)])
    print(" -> Validation boundaries and lookup optimization indexes established successfully.")
    init_data(app_db,cc_db)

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
                    if len(sample_str) > 120:
                        sample_str = sample_str[:120] + "..."
                        
                    print(f"     Sample: {sample_str}")
            except Exception as e:
                print(f"Collection: '{col_name}' Error reading data count: {e}")
if __name__ == "__main__":
    init_databases()
    # check_data()
