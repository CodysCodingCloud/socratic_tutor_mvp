import os
import csv
import json
import glob
from pymongo import MongoClient, ASCENDING, database, UpdateOne
from dotenv import load_dotenv
load_dotenv()
from env_setup import *

csv_path="common_cores_w_descriptions.csv"
json_glob_pattern="./mathcamps_data/*.conv.json"

user_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["email", "first_name", "last_name", "grade_level"],
        "properties": {
            "email": {
                "bsonType": "string",
                "pattern": "^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$",
                "description": "must be a valid email address and is required"
            },
            "first_name": {
                "bsonType": "string",
                "description": "must be a string and is required"
            },
            "last_name": {
                "bsonType": "string",
                "description": "must be a string and is required"
            },
            "grade_level": {
                "bsonType": "int",
                "description": "must be an integer and is required"
            }
        }
    }
}
credential_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["email", "userId", "passwordHash"],
        "properties": {
            "email": {
                "bsonType": "string",
                "pattern": "^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$",
                "description": "must be a valid email address and is required"
            },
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
        "required": [
            "id",
            "standardCode",
            "grade",
            "domain",
            "cluster",
            "standard_num",
            "question_sub_num_id",
            "question_order",
            "statement",
            "answer",
            "answerVerificationStatus",
            "equationCount",
            "parsedSymbolicStruct"
        ],
        "properties": {
            # Unique question identifier
            "id": {
                "bsonType": "string",
                "description": "Unique problem identifier (e.g., '7.NS.A.1-fraction-0-0')"
            },

            # Curriculum metadata
            "grade": {
                "bsonType": "string",
                "description": "Grade level (e.g., '7')"
            },
            "domain": {
                "bsonType": "string",
                "description": "Common Core domain (e.g., 'NS', 'EE', 'G')"
            },
            "cluster": {
                "bsonType": "string",
                "description": "Common Core cluster identifier (e.g., 'A', 'B', 'C')"
            },
            "standard_num": {
                "bsonType": "string",
                "description": "Standard number within the cluster (e.g., '1', '2', '8')"
            },

            # Question identifiers
            "question_sub_num_id": {
                "bsonType": "int",
                "description": "Sub-question identifier grouping related questions"
            },
            "question_order": {
                "bsonType": "int",
                "minimum": 0,
                "description": "Question sequence order; 0 represents an original question, values greater than 0 represent follow-ups"
            },

            # Parent standard reference
            "standardCode": {
                "bsonType": "string",
                "description": "Parent reference mapping to cc_info (e.g., '7.NS.A.1')"
            },

            # Problem content
            "statement": {
                "bsonType": "string",
                "description": "Exact instructional math word problem text"
            },
            "answer": {
                "bsonType": "string",
                "description": "Expected literal evaluation answer"
            },

            # Validation metadata
            "answerVerificationStatus": {
                "bsonType": "string",
                "enum": ["pass", "fail", "unchecked"],
                "description": "Algorithmic answer verification status"
            },
            "equationCount": {
                "bsonType": "int",
                "description": "Count of equations or constraints in the problem"
            },

            # Symbolic representation
            "parsedSymbolicStruct": {
                "bsonType": "object",
                "required": ["equations", "question"],
                "properties": {
                    "variables": {
                        "bsonType": "array",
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




def init_data_questions(
    cc_db: database.Database,
    json_glob_pattern=json_glob_pattern
):
    json_files = glob.glob(json_glob_pattern)

    if not json_files:
        print(
            f"\n[Warning] No JSON files found matching: "
            f"{json_glob_pattern}"
        )
        return

    collection = cc_db["common_core_questions"]

    # Prevent duplicate question IDs.
    collection.create_index(
        [("id", ASCENDING)],
        unique=True
    )

    print(
        f"\nProcessing {len(json_files)} JSON data collections..."
    )

    total_questions = 0

    for file_path in json_files:

        with open(file_path, "r", encoding="utf-8") as f:
            try:
                questions_array = json.load(f)
            except json.JSONDecodeError:
                print(f" -> Skipping invalid JSON: {file_path}")
                continue

        operations = []

        for q in questions_array:

            # Extract answer type and normalize standard number.
            raw_standard_num = str(q.get("standard_num", ""))

            if "-" in raw_standard_num:
                standard_num, inferred_type = (
                    raw_standard_num.split("-", 1)
                )
            else:
                standard_num = raw_standard_num
                inferred_type = None

            answer_type = (
                q.get("answer_type")
                or inferred_type
            )

            # Normalize the standard code.
            standard_code = q.get("standard")

            if standard_code and answer_type:
                suffix = f"-{answer_type}"

                if standard_code.endswith(suffix):
                    standard_code = standard_code[:-len(suffix)]

            # Extract parsed symbolic structure.
            raw_struct = q.get("parsed_symbolic_struct", {})

            raw_question_meta = raw_struct.get("question", {})

            parsed_struct = {
                "variables": raw_struct.get("variables", []),

                "equations": [
                    {
                        "lhs": str(eq.get("lhs")),
                        "rhs": str(eq.get("rhs"))
                    }
                    for eq in raw_struct.get("equations", [])
                ],

                "question": {
                    "target": str(
                        raw_question_meta.get("target", "x")
                    ),
                    "dependsOn": raw_question_meta.get(
                        "depends_on",
                        raw_question_meta.get("dependsOn", [])
                    )
                }
            }

            clean_q = {
                "id": q.get("id"),

                "grade": str(q.get("grade")),
                "domain": q.get("domain"),
                "cluster": q.get("cluster"),

                "standard_num": standard_num,
                "answer_type": answer_type,

                "question_sub_num_id": int(
                    q.get("question_sub_num_id", 0)
                ),
                "question_order": int(
                    q.get("question_order", 0)
                ),

                "standardCode": standard_code,

                "statement": q.get("statement"),
                "answer": q.get("answer"),

                "answerVerificationStatus": q.get(
                    "answer_verification_status",
                    "unchecked"
                ),

                "equationCount": int(
                    q.get("equation_count", 0)
                ),

                "parsedSymbolicStruct": parsed_struct
            }

            operations.append(
                UpdateOne(
                    {"id": clean_q["id"]},
                    {"$set": clean_q},
                    upsert=True
                )
            )

        if operations:
            result = collection.bulk_write(
                operations,
                ordered=False
            )

            total_questions += len(operations)

            print(
                f" -> Processed {len(operations)} questions "
                f"from {file_path}"
            )

    print(
        f"\nPipeline finished. Processed "
        f"{total_questions} questions."
    )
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
if __name__ == "__main__":
    init_databases()
    # check_data()
