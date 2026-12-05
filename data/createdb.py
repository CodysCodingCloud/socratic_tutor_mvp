from env_setup import *
import os
import csv
import json
import glob
import traceback
from pymongo import MongoClient, ASCENDING, database, UpdateOne
from dotenv import load_dotenv
load_dotenv()

csv_path = "common_cores_w_descriptions.csv"
json_glob_pattern = "./mathcamps_data/*.conv.json"
json_glob_pattern_2 = "./new_question_data/*.conv.json"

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
                                            "required": ["standardCode", "standardNum", "standardLearningObjectiveText"],
                                            "properties": {
                                                # Same form as standardCode in common_core_questions: grade.domain.cluster.standardNum
                                                "standardCode": {"bsonType": "string"},
                                                "standardNum": {"bsonType": "string"},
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
            "answerVerificationStatus"
            # "equationCount",
            # "parsedSymbolicStruct"
            # equationCount and parsedSymbolicStruct are optional so parsing does not affect insertion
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


def standard_code_parts(row: dict) -> tuple[str, str] | None:
    """Return (standardCode, standardNum) for one CSV row, or None.

    The CSV "Standard ID" column has the form
    "CCSS.Math.Content.6.NS.C.7". Only its last segment, the standard
    number, is used. standardCode is made from the grade, domain, cluster
    and standard number, the same way as in common_core_questions,
    for example "6.NS.C.7" or "High School.HSN-RN.A.1".
    """
    standard_id = (row.get("Standard ID") or "").strip()
    grade = row.get("Grade Level")
    domain_id = row.get("Domain ID")
    cluster_id = row.get("Cluster ID")
    if not (standard_id and grade and domain_id and cluster_id):
        return None
    standard_num = standard_id.split(".")[-1]
    return f"{grade}.{domain_id}.{cluster_id}.{standard_num}", standard_num


def init_data_cc(cc_db, csv_path=csv_path, flatter_ver=False):
    if os.path.exists(csv_path):
        if flatter_ver:
            print(f"\nProcessing CSV metadata definitions: {csv_path}...")
            info_docs = []
            with open(csv_path, mode="r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    parts = standard_code_parts(row)
                    if parts is None:
                        continue
                    standard_code, standard_num = parts
                    info_docs.append({
                        "gradeLevel": row.get("Grade Level"),
                        "domainId": row.get("Domain ID"),
                        "domainName": row.get("Domain Name"),
                        "clusterId": row.get("Cluster ID"),
                        "clusterName": row.get("Cluster Name"),
                        "standardCode": standard_code,
                        "standardNum": standard_num,
                        "standardLearningObjectiveText": row.get("Standard Learning Objective Text")
                    })

            if info_docs:
                cc_db.common_core_info.insert_many(info_docs)
                print(
                    f" -> Successfully loaded {len(info_docs)} structural standards benchmarks.")

        else:
            print(
                f"\nProcessing CSV metadata definitions and nesting by Grade Tree: {csv_path}...")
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
                    objective_text = row.get(
                        "Standard Learning Objective Text")

                    parts = standard_code_parts(row)
                    if parts is None:
                        continue
                    standard_code, standard_num = parts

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
                        "standardNum": standard_num,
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
                print(
                    f" -> Successfully consolidated curriculum data into {len(final_documents)} grade-level tree documents.")
    else:
        print(
            f"\n[Warning] CSV file target reference omitted or not found at path: {csv_path}")



def init_data_questions(
    cc_db: database.Database,
    json_glob_pattern=json_glob_pattern
):
    json_files = (
        glob.glob(json_glob_pattern)
        + glob.glob(json_glob_pattern_2)
    )

    if not json_files:
        print(
            f"\n[Warning] No JSON files found matching: "
            f"{json_glob_pattern}"
        )
        return

    collection = cc_db["common_core_questions"]

    collection.create_index(
        [("id", ASCENDING)],
        unique=True
    )

    print(
        f"\nProcessing {len(json_files)} JSON data collections..."
    )

    total_questions = 0
    failed_questions = 0

    for file_path in json_files:

        with open(file_path, "r", encoding="utf-8") as f:
            try:
                questions_array = json.load(f)
            except json.JSONDecodeError:
                print(f" -> Skipping invalid JSON: {file_path}")
                continue

        if not isinstance(questions_array, list):
            print(f" -> Skipping non-list JSON file: {file_path}")
            continue

        operations = []

        for index, q in enumerate(questions_array):

            try:
                if not isinstance(q, dict):
                    raise ValueError(
                        f"Expected question dictionary, got "
                        f"{type(q).__name__}"
                    )

                # --------------------------------------------------
                # Standard and answer type normalization
                # --------------------------------------------------

                raw_standard_num = str(
                    q.get("standard_num") or ""
                )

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

                # Build standardCode from its parts, the same way as in
                # common_core_info. The "standard" value in the files can
                # have a suffix such as "-decimal" that does not match
                # answer_type, so it is used only if a part is missing.
                if all(q.get(k) for k in ("grade", "domain", "cluster")) and standard_num:
                    standard_code = (
                        f"{q['grade']}.{q['domain']}.{q['cluster']}.{standard_num}"
                    )
                else:
                    standard_code = q.get("standard")

                if standard_code and answer_type:
                    suffix = f"-{answer_type}"

                    if standard_code.endswith(suffix):
                        standard_code = standard_code[:-len(suffix)]

                # --------------------------------------------------
                # Parsed symbolic structure normalization
                # --------------------------------------------------

                raw_struct = q.get("parsed_symbolic_struct")

                if not isinstance(raw_struct, dict):
                    raw_struct = {}

                # Variables
                raw_variables = raw_struct.get("variables") or []

                if not isinstance(raw_variables, list):
                    raise ValueError(
                        "Variables must be a list"
                    )

                variables = []

                for var in raw_variables:
                    if not isinstance(var, dict):
                        raise ValueError(
                            f"Invalid variable definition: {var!r}"
                        )

                    name = var.get("name")
                    expression = var.get("expression")

                    if not name or expression is None:
                        raise ValueError(
                            f"Variable missing name or expression: {var}"
                        )

                    variables.append({
                        "name": str(name),
                        "expression": str(expression)
                    })

                # Equations
                raw_equations = raw_struct.get("equations") or []

                if not isinstance(raw_equations, list):
                    raise ValueError(
                        "Equations must be a list"
                    )

                equations = []

                for eq in raw_equations:
                    if not isinstance(eq, dict):
                        raise ValueError(
                            f"Invalid equation definition: {eq!r}"
                        )

                    lhs = eq.get("lhs")
                    rhs = eq.get("rhs")

                    if lhs is None or rhs is None:
                        raise ValueError(
                            f"Equation missing lhs or rhs: {eq}"
                        )

                    equations.append({
                        "lhs": str(lhs),
                        "rhs": str(rhs)
                    })

                # Question metadata
                raw_question_meta = raw_struct.get("question")

                if raw_question_meta is None:
                    raw_question_meta = {}

                if not isinstance(raw_question_meta, dict):
                    raise ValueError(
                        "Question metadata must be a dictionary"
                    )

                target = raw_question_meta.get("target")

                depends_on = raw_question_meta.get(
                    "depends_on",
                    raw_question_meta.get("dependsOn", [])
                )

                if depends_on is None:
                    depends_on = []

                if not isinstance(depends_on, list) or not all(
                    isinstance(x, str) for x in depends_on
                ):
                    raise ValueError(
                        "Question dependencies must be a list of strings"
                    )

                question_meta = {
                    "target": str(target) if target is not None else "",
                    "dependsOn": depends_on
                }

                parsed_struct = {
                    "variables": variables,
                    "equations": equations,
                    "question": question_meta
                }

                # --------------------------------------------------
                # Build MongoDB document
                # --------------------------------------------------

                clean_q = {
                    "id": q.get("id") or "",
                    "grade": q.get("grade") or "",
                    "domain": q.get("domain") or "",
                    "cluster": q.get("cluster") or "",
                    "standard_num": standard_num,
                    "answer_type": answer_type or "",

                    "question_sub_num_id": (
                        q.get("question_sub_num_id")
                        if q.get("question_sub_num_id") is not None
                        else 0
                    ),

                    "question_order": (
                        q.get("question_order")
                        if q.get("question_order") is not None
                        else 0
                    ),

                    "standardCode": standard_code or "",
                    "statement": q.get("statement") or "",
                    "answer": q.get("answer") or "",

                    "answerVerificationStatus": {
                        "pass": "pass",
                        "fail": "fail",
                    }.get(
                        q.get("answerVerificationStatus")
                        or q.get("answer_verification_status"),
                        "unchecked"
                    ),

                    "equationCount": (
                        q.get("equationCount")
                        if q.get("equationCount") is not None
                        else len(equations)
                    ),

                    "parsedSymbolicStruct": parsed_struct
                }

                if not clean_q["id"]:
                    raise ValueError("Missing question ID")

                operations.append(
                    UpdateOne(
                        {"id": clean_q["id"]},
                        {"$set": clean_q},
                        upsert=True
                    )
                )

            except Exception as e:
                failed_questions += 1

                print("\n" + "=" * 70)
                print("FAILED QUESTION")
                print(f"File: {file_path}")
                print(f"Index: {index}")
                print(
                    f"ID: {q.get('id') if isinstance(q, dict) else 'Unknown'}"
                )
                print(f"Error: {e}")
                print(f"Question: {q}")
                traceback.print_exc()
                print("=" * 70)

                # Stop instead of silently inserting incomplete data.
                raise

        # ----------------------------------------------------------
        # Insert/update batch
        # ----------------------------------------------------------

        if operations:
            result = collection.bulk_write(
                operations,
                ordered=False
            )

            total_questions += len(operations)

            print(
                f" -> Processed {len(operations)} questions "
                f"from {file_path} "
                f"(inserted: {result.upserted_count}, "
                f"modified: {result.modified_count})"
            )

    print(
        f"\nPipeline finished."
        f"\nProcessed: {total_questions}"
        f"\nFailed: {failed_questions}"
    )



def init_data(app_db: database.Database, cc_db: database.Database):
    init_data_cc(cc_db)
    init_data_questions(cc_db)


def init_app_db(app_db: database.Database, reset_all=False):
    """Set up the users and credentials collections.

    With reset_all=True, drop them first: this deletes all user accounts.
    Otherwise, create only the collections that do not exist yet.
    """
    if reset_all:
        print("Resetting app_db: deleting all users and credentials.")
        app_db.drop_collection("users")
        app_db.drop_collection("credentials")

    existing = set(app_db.list_collection_names())

    if "users" not in existing:
        app_db.create_collection("users", validator=user_validator)
    app_db.users.create_index([("email", ASCENDING)], unique=True)

    if "credentials" not in existing:
        app_db.create_collection("credentials", validator=credential_validator)
    app_db.credentials.create_index([("userId", ASCENDING)], unique=True)


def init_databases(reset_all=False):
    """Rebuild the common_core database.

    The users and credentials in app_db are kept, unless reset_all is True.
    """
    # Connect to MongoDB
    client = MongoClient(MONGO_URI)
    print("Initializing schemas and indexes...")

    # --- APP_DB SETUP ---
    app_db = client[APP_DB_NAME]
    init_app_db(app_db, reset_all=reset_all)

    # --- COMMON_CORE SETUP ---
    cc_db = client[CC_DB_NAME]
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
    init_data(app_db, cc_db)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description=(
            "Rebuild the common_core database (standards and questions). "
            "User accounts are kept unless --reset-all is given."
        )
    )
    parser.add_argument(
        "--reset-all",
        action="store_true",
        help="also delete and recreate the users and credentials collections",
    )
    args = parser.parse_args()
    init_databases(reset_all=args.reset_all)
    # check_data()
