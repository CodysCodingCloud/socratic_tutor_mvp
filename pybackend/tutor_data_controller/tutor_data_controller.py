import os
import bcrypt  # pip install bcrypt
from datetime import datetime, timezone
from pymongo import MongoClient, ASCENDING
from dotenv import load_dotenv
from pymongo.errors import DuplicateKeyError, PyMongoError
from bson import ObjectId
from bson.errors import InvalidId
from typing import List, Union

load_dotenv()
MONGO_ROOT_USER = os.environ.get("MONGO_URI", "root")
MONGO_ROOT_PASSWORD = os.environ.get("MONGO_URI", "password")
MONGO_HOST = os.environ.get("MONGO_URI", "localhost")
MONGO_PORT = int(os.environ.get("MONGO_URI", "27017"))
ENV = os.environ.get("MONGO_URI", "DEV")


def get_mongo_uri():
    # mongodb://root:password@localhost:27017/
    url_builder = f"mongodb://{MONGO_ROOT_USER}:{MONGO_ROOT_PASSWORD}@{MONGO_HOST}/"
    if ENV == "PRODUCTION":
        url_builder += "?retryWrites=true&w=majority"
    return os.environ.get("MONGO_URI", url_builder)


MONGO_URI = get_mongo_uri()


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

        # Use a unique index to prevent race condition when registering emails
        self.app_db["credentials"].create_index(
            [("email", ASCENDING)], unique=True, name="unique_email"
        )

    def sign_in(self, email: str, plain_password: str) -> dict | None:
        """
        Authenticates a user by matching email and password hash.
        If successful, it fetches and returns the user's profile and session context.
        """
        credential_record = self.get_user_by_email(email)

        # Email not found
        if not credential_record:
            return None

        password_bytes = plain_password.encode("utf-8")
        hash_bytes = credential_record["passwordHash"].encode("utf-8")

        # Password mismatch
        if not bcrypt.checkpw(password_bytes, hash_bytes):
            return None

        user_profile = self.get_user_profile(credential_record["userId"])
        return {
            "userId": str(credential_record["userId"]),
            "email": email,
            "profile": user_profile,
        }

    def sign_up(
        self,
        first_name: str,
        last_name: str,
        email: str,
        password: str,
        grade_level: int,
    ) -> str | None:
        if self.get_user_by_email(email) is not None:
            # User already exists!
            return None

        password_bytes = password.encode("utf-8")
        salt = bcrypt.gensalt()
        hashed_password = bcrypt.hashpw(password_bytes, salt)

        user_id = ObjectId()

        try:
            self.app_db["credentials"].insert_one(
                {
                    "email": email,
                    "passwordHash": hashed_password.decode("utf-8"),
                    "userId": user_id,
                }
            )
        except DuplicateKeyError:
            return None

        try:
            self.app_db["users"].insert_one(
                {
                    "_id": user_id,
                    "email": email,
                    "first_name": first_name,
                    "last_name": last_name,
                    "grade_level": grade_level,
                }
            )
        except DuplicateKeyError:
            # The email is already used by a profile without a credential record.
            self.app_db["credentials"].delete_one({"userId": user_id})
            return None
        except PyMongoError:
            # Do not leave a credential record without a user profile.
            self.app_db["credentials"].delete_one({"userId": user_id})
            raise

        return str(user_id)

    def get_user_by_email(self, email: str) -> dict | None:
        return self.app_db["credentials"].find_one({"email": email})

    def get_user_profile(self, user_id) -> dict | None:
        """
        Retrieves a user's profile from the db.
        """
        return self.app_db["users"].find_one({"_id": user_id}, {"_id": 0})

    @staticmethod
    def _to_object_id(value) -> ObjectId | None:
        """Convert a value to an ObjectId. Return None when it is not valid."""
        if isinstance(value, ObjectId):
            return value
        try:
            return ObjectId(value)
        except (InvalidId, TypeError):
            return None

    def create_conversation(self, user_id: str) -> str:
        """Create an empty conversation and return its id as a string."""
        user_object_id = self._to_object_id(user_id)
        if user_object_id is None:
            raise ValueError("Invalid user id")

        conversation_id = ObjectId()
        now = datetime.now(timezone.utc)
        self.app_db["conversations"].insert_one(
            {
                "_id": conversation_id,
                "userId": user_object_id,
                "messages": [],
                "createdAt": now,
                "updatedAt": now,
                "version": 0,
            }
        )
        return str(conversation_id)

    def get_conversation(self, conversation_id: str, user_id: str) -> dict | None:
        """Return a conversation only when it belongs to the given user."""
        conversation_object_id = self._to_object_id(conversation_id)
        user_object_id = self._to_object_id(user_id)
        if conversation_object_id is None or user_object_id is None:
            return None

        return self.app_db["conversations"].find_one(
            {
                "_id": conversation_object_id,
                "userId": user_object_id,
            }
        )

    def list_conversations(self, user_id: str) -> list[str]:
        """Return the ids of all conversations that belong to the user."""
        user_object_id = self._to_object_id(user_id)
        if user_object_id is None:
            return []

        cursor = (
            self.app_db["conversations"]
            .find({"userId": user_object_id}, {"_id": 1})
            .sort("updatedAt", -1)
        )
        return [str(document["_id"]) for document in cursor]

    def save_messages(
        self,
        conversation_id: str,
        messages: list[dict],
        usage: dict | None = None,
    ) -> bool:
        """Save the full message list for a conversation."""
        conversation_object_id = self._to_object_id(conversation_id)
        if conversation_object_id is None:
            return False

        now = datetime.now(timezone.utc)
        update = {
            "$set": {"messages": messages, "updatedAt": now},
            "$inc": {"version": 1},
        }
        if usage is not None:
            update["$set"]["usage"] = usage

        result = self.app_db["conversations"].update_one(
            {"_id": conversation_object_id},
            update,
        )
        return result.modified_count == 1

    def get_cc_data(self) -> dict | None:
        """
        Retrieves all common core curriculum information across all grade levels
        and subjects simultaneously from the database.
        """
        # Fetch every grade-level tree document, excluding the internal MongoDB _id
        cursor = self.cc_db["common_core_info"].find({}, {"_id": 0})
        return list(cursor)

    def get_question(
        self,
        grade: Union[str, List[str]],
        domain: Union[str, List[str]] = None,
        cluster: Union[str, List[str]] = None,
        standard_num: Union[str, List[str]] = None,
        question_sub_num_id: int = None,
        question_order: int = None,
        get_follow_up: bool = False,
    ) -> dict | None:
        """
        Retrieves a specific question using direct field queries.
        Supports single strings, lists of allowed values, or None (any allowed).
        Performs an efficient server-side random sample if exact identifiers are missing.
        """
        match_filter = {}

        # Helper function to convert single values or lists into an MongoDB query
        def build_field_query(value):
            if value is None:
                return None
            if isinstance(value, list):
                # Match any value in the array
                return {"$in": [str(v) for v in value]}
            return str(value)  # Direct single value match

        # 1. Apply Curriculum Parameters
        grade_query = build_field_query(grade)
        if grade_query:
            match_filter["grade"] = grade_query

        domain_query = build_field_query(domain)
        if domain_query:
            match_filter["domain"] = domain_query

        cluster_query = build_field_query(cluster)
        if cluster_query:
            match_filter["cluster"] = cluster_query

        std_num_query = build_field_query(standard_num)
        if std_num_query:
            match_filter["standard_num"] = std_num_query

        if question_sub_num_id is not None:
            match_filter["question_sub_num_id"] = int(question_sub_num_id)

        if question_order is not None:
            match_filter["question_order"] = int(question_order)

        match_filter["is_followup"] = bool(get_follow_up)

        pipeline = [{"$match": match_filter}]

        if question_sub_num_id is None and question_order is None:
            pipeline.append({"$sample": {"size": 1}})

        # Strip out the internal database ID for clean application consumption
        pipeline.append({"$project": {"_id": 0}})

        # 6. Execute against the collection
        result = list(self.cc_db["common_core_questions"].aggregate(pipeline))

        return result[0] if result else None
