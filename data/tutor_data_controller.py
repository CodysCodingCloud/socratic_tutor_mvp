import os
import bcrypt  # pip install bcrypt
import os
from pymongo import MongoClient, ASCENDING,database
from dotenv import load_dotenv
from pymongo import MongoClient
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

class TutorDataController:
    def __init__(self, uri: str = None):
        """
        Initializes the MongoDB client connections for both databases.
        Reads from an environment variable by default for security.
        """
        self.mongo_uri = uri or MONGO_URI
        self.client = MongoClient(self.mongo_uri)
        self.app_db = self.client["app_db"]
        self.cc_db = self.client["common_core"]

    def sign_in(self, email: str, plain_password: str) -> dict | None:
        """
        Authenticates a user by matching email and password hash.
        If successful, it fetches and returns the user's profile and session context.
        """
        credential_record = self.app_db["credentials"].find_one({"email": email})
        # Email not found
        if not credential_record:
            return None  
        password_bytes = plain_password.encode('utf-8')
        hash_bytes = credential_record["passwordHash"].encode('utf-8')
        # Password mismatch
        if not bcrypt.checkpw(password_bytes, hash_bytes):
            return None  
        user_profile = self.get_user_profile(credential_record["userId"])
        
        return {
            "userId": str(credential_record["userId"]),
            "email": email,
            "profile": user_profile
        }

    def get_user_profile(self, user_id) -> dict | None:
        """
        Retrieves a user's core application profile. 
        Guarantees sensitive internal credential details are never leaked.
        """
        return self.app_db["users"].find_one({"_id": user_id}, {"_id": 0})

    def get_cc_data(self, standard_code: str) -> dict | None:
        """
        Fetches educational curriculum data packages: 
        Combines the baseline info standard with its matching scalable questions.
        """
        info_record = self.cc_db["common_core_info"].find_one(
            {"standardCode": standard_code}, 
            {"_id": 0}
        )
        
        if not info_record:
            return None  # Standard doesn't exist
        questions_cursor = self.cc_db["common_core_questions"].find(
            {"standardCode": standard_code},
            {"_id": 0}
        )
        questions_list = list(questions_cursor)
        return {
            "info": info_record,
            "questions": questions_list
        }
    def get_question(self):
        pass
    def get_user_profile(self):
        pass
    def get_user_profile(self):
        pass