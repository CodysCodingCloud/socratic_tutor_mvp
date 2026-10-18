import os
import bcrypt  # pip install bcrypt
from pymongo import MongoClient

class TutorDataController:
    def __init__(self, uri: str = None):
        """
        Initializes the MongoDB client connections for both databases.
        Reads from an environment variable by default for security.
        """
        self.mongo_uri = uri or os.getenv("MONGO_URI", "mongodb://localhost:27017")
        self.client = MongoClient(self.mongo_uri)
        self.app_db = self.client["app_db"]
        self.cc_db = self.client["common_core"]

    def sign_in(self, email: str, plain_password: str) -> dict | None:
        """
        Authenticates a user by matching email and password hash.
        If successful, it fetches and returns the user's profile and session context.
        """
        credential_record = self.app_db["credentials"].find_one({"email": email})
        if not credential_record:
            return None  # Email not found
        password_bytes = plain_password.encode('utf-8')
        hash_bytes = credential_record["passwordHash"].encode('utf-8')
        
        if not bcrypt.checkpw(password_bytes, hash_bytes):
            return None  # Password mismatch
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