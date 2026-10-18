import os
from pymongo import MongoClient, ASCENDING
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
cc_info_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["standardCode", "gradeLevel", "subject", "description"],
        "properties": {
            "standardCode": {
                "bsonType": "string",
                "description": "Unique standard key identifier (e.g., CCSS.MATH.CONTENT.3.OA.A.1)"
            },
            "gradeLevel": {
                "bsonType": "string",
                "description": "Target academic grade level"
            },
            "subject": {
                "bsonType": "string",
                "description": "Subject domain (e.g., Math, English)"
            },
            "description": {
                "bsonType": "string",
                "description": "Text overview of what the standard covers"
            }
        }
    }
}
cc_questions_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["standardCode", "questionText", "options", "correctAnswer", "difficulty"],
        "properties": {
            "standardCode": {
                "bsonType": "string",
                "description": "Links directly back to common_core_info.standardCode (Parent Reference)"
            },
            "questionText": {
                "bsonType": "string",
                "description": "The actual question prompt text"
            },
            "options": {
                "bsonType": "array",
                "minItems": 2,
                "items": {"bsonType": "string"},
                "description": "Array of multiple choice structural answers"
            },
            "correctAnswer": {
                "bsonType": "string",
                "description": "Must match one of the items inside options array"
            },
            "difficulty": {
                "bsonType": "string",
                "enum": ["easy", "medium", "hard"],
                "description": "Categorized constraint bounds for structured lookups"
            }
        }
    }
}
    
def init_databases():
    # Connect to MongoDB
    client = MongoClient(os.environ.get("MONGO_URI", "mongodb://localhost:27017/"))
    
    print("Initializing schemas and indexes...")
    
    app_db = client["app_db"]
    
    app_db.drop_collection("users")
    app_db.drop_collection("credentials")
    
    app_db.create_collection("users", validator=user_validator)
    app_db.users.create_index([("email", ASCENDING)], unique=True)
    print(" -> 'app_db.users' created with strict email validation and unique index.")
    # Define validation for credentials collection (Split Pattern)
    app_db.create_collection("credentials", validator=credential_validator)
    app_db.credentials.create_index([("userId", ASCENDING)], unique=True)
    print(" -> 'app_db.credentials' created with 1:1 userId unique isolation index.")
    
    # -------------------------------------------------------------
    # 2. COMMON CORE DATABASE (common_core)
    # -------------------------------------------------------------
    cc_db = client["common_core"]
    
    cc_db.drop_collection("common_core_info")
    cc_db.drop_collection("common_core_questions")
    
    # Info metadata validation
    cc_db.create_collection("common_core_info", validator=cc_info_validator)
    cc_db.common_core_info.create_index([("standardCode", ASCENDING)], unique=True)
    print(" -> 'common_core.common_core_info' created with standardCode unique index.")
    
    cc_db.create_collection("common_core_questions", validator=cc_questions_validator)
    cc_db.common_core_questions.create_index([("standardCode", ASCENDING), ("difficulty", ASCENDING)])
    print(" -> 'common_core.common_core_questions' created with compound lookup optimization index.")
    
    print("\nDatabase schema initialization completed successfully.")

if __name__ == "__main__":
    init_databases()
