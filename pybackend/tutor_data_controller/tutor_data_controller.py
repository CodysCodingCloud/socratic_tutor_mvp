import os
import hashlib
import logging
import secrets
import bcrypt  # pip install bcrypt
from datetime import datetime, timedelta, timezone
from pymongo import MongoClient, ASCENDING, ReturnDocument
from dotenv import load_dotenv
from pymongo.errors import DuplicateKeyError, PyMongoError
from bson import Binary, ObjectId
from bson.errors import InvalidId
from typing import List, Union

from .symbolic_validation import check_question

logger = logging.getLogger(__name__)

load_dotenv()
# This matches data/docker-compose.yaml. Set MONGO_URI to override it.
MONGO_URI = os.environ.get(
    "MONGO_URI", "mongodb://root:password@localhost:27018/"
)

# Database names. Use other names (e.g. app_db_dev) to keep local test
# data out of the production database on the same cluster.
APP_DB_NAME = os.environ.get("APP_DB_NAME") or "app_db"
CC_DB_NAME = os.environ.get("CC_DB_NAME") or "common_core"

SIGNUP_RECLAIM_AFTER = timedelta(minutes=5)
SESSION_TTL = timedelta(days=7)
# Strength 2 compares letters without case.
STATEMENT_COLLATION = {"locale": "en", "strength": 2}


class TutorDataController:
    def __init__(self, uri: str = None):
        """
        Initializes the MongoDB client connections for both databases.
        Reads from an environment variable by default for security.
        """
        self.mongo_uri = uri or MONGO_URI
        self.client = MongoClient(self.mongo_uri)
        self.app_db = self.client[APP_DB_NAME]
        self.cc_db = self.client[CC_DB_NAME]

        # Unique indexes protect registration when requests run concurrently.
        self.app_db["credentials"].create_index(
            [("email", ASCENDING)], unique=True, name="unique_email"
        )
        self.app_db["users"].create_index(
            [("email", ASCENDING)], unique=True, name="email_1"
        )
        self.app_db["sessions"].create_index(
            [("expiresAt", ASCENDING)],
            expireAfterSeconds=0,
            name="session_ttl",
        )
        self.app_db["conversations"].create_index(
            [("userId", ASCENDING)], name="user_conversations"
        )
        self.app_db["conversation_images"].create_index(
            [
                ("conversationId", ASCENDING),
                ("createdAt", ASCENDING),
            ],
            name="conversation_images",
        )
        # A unique id stops two questions from getting the same id.
        # data/createdb.py makes the same index when it seeds the database.
        self.cc_db["common_core_questions"].create_index(
            [("id", ASCENDING)], unique=True
        )
        # Finds a question by its statement. Case is ignored.
        # It is not unique, because seeded questions can have the same
        # statement, and two requests can insert one statement at one time.
        self.cc_db["common_core_questions"].create_index(
            [("statement", ASCENDING)],
            collation=STATEMENT_COLLATION,
            name="statement_case_insensitive",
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

        password_hash = credential_record.get("passwordHash")
        if not isinstance(password_hash, str):
            return None

        try:
            password_matches = bcrypt.checkpw(
                plain_password.encode("utf-8"),
                password_hash.encode("utf-8"),
            )
        except ValueError:
            # Treat a malformed stored hash as an unsuccessful login.
            return None

        if not password_matches:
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
        existing_credential = self.get_user_by_email(email)
        if existing_credential is not None and not self._reclaim_stale_credential(
            existing_credential
        ):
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
                    "createdAt": datetime.now(timezone.utc),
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

    def _reclaim_stale_credential(self, credential: dict) -> bool:
        """Delete an old credential whose profile was never created."""
        user_id = credential.get("userId")
        if user_id is None:
            return False

        profile = self.app_db["users"].find_one({"_id": user_id}, {"_id": 1})
        if profile is not None:
            return False

        created_at = credential.get("createdAt")
        if created_at is not None:
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) - created_at < SIGNUP_RECLAIM_AFTER:
                return False

        result = self.app_db["credentials"].delete_one(
            {"_id": credential.get("_id")}
        )
        return result.deleted_count == 1

    def get_user_by_email(self, email: str) -> dict | None:
        return self.app_db["credentials"].find_one({"email": email})

    def get_user_profile(self, user_id) -> dict | None:
        """
        Retrieves a user's profile from the db.
        """
        return self.app_db["users"].find_one({"_id": user_id}, {"_id": 0})

    def create_session(self, user_id: str) -> str:
        """Create a session and return its opaque bearer token."""
        user_object_id = self._to_object_id(user_id)
        if user_object_id is None:
            raise ValueError("Invalid user id")

        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        self.app_db["sessions"].insert_one(
            {
                "tokenHash": hashlib.sha256(token.encode("utf-8")).hexdigest(),
                "userId": user_object_id,
                "createdAt": now,
                "expiresAt": now + SESSION_TTL,
            }
        )
        return token

    def resolve_session(self, token: str) -> str | None:
        """Return the user id for a valid session token."""
        if not token:
            return None

        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        session = self.app_db["sessions"].find_one({"tokenHash": token_hash})
        if session is None:
            return None

        expires_at = session.get("expiresAt")
        if expires_at is None:
            return None
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= datetime.now(timezone.utc):
            self.app_db["sessions"].delete_one({"_id": session["_id"]})
            return None

        return str(session["userId"])

    @staticmethod
    def _to_object_id(value) -> ObjectId | None:
        """Convert a value to an ObjectId. Return None when it is not valid."""
        if isinstance(value, ObjectId):
            return value
        try:
            return ObjectId(value)
        except (InvalidId, TypeError):
            return None

    def create_conversation(self, user_id: str, question_id: str) -> str:
        """
        Create a conversation linked to one question and return its id as a string.
        The link stores only the question id.
        """
        user_object_id = self._to_object_id(user_id)
        if user_object_id is None:
            raise ValueError("Invalid user id")

        question_object_id = self._to_object_id(question_id)
        if question_object_id is None:
            raise ValueError("Invalid question id")

        conversation_id = ObjectId()
        now = datetime.now(timezone.utc)
        self.app_db["conversations"].insert_one(
            {
                "_id": conversation_id,
                "userId": user_object_id,
                "questionId": question_object_id,
                "chat_attempt_num": 0,
                "answer_attempt_num": 0,
                "hints_received": 0,
                "answer_status": "unanswered",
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

    def get_conversation_full(self, conversation_id: str, user_id: str) -> dict | None:
        """
        Return a full conversation with messages and images only when it belongs to the given user.
        """
        conversation = self.get_conversation(conversation_id, user_id)
        if conversation is None:
            return None
        try:
            images = self.get_conversation_images(conversation_id, user_id)
            if images:
                conversation["images"] = images
        except Exception:
            logger.exception(
                "Could not read images for conversation %s", conversation_id
            )
        return conversation

    def get_conversation_images(
        self, conversation_id: str, user_id: str
    ) -> list[dict]:
        """Return the stored images for a conversation, oldest first."""
        conversation_object_id = self._to_object_id(conversation_id)
        user_object_id = self._to_object_id(user_id)
        if conversation_object_id is None or user_object_id is None:
            return []

        cursor = (
            self.app_db["conversation_images"]
            .find(
                {
                    "conversationId": conversation_object_id,
                    "userId": user_object_id,
                }
            )
            .sort([("createdAt", ASCENDING), ("_id", ASCENDING)])
        )
        return [
            {
                "mimeType": document["mimeType"],
                "data": bytes(document["data"]),
                "messageIndex": document.get("messageIndex"),
            }
            for document in cursor
        ]

    def list_conversations(self, user_id: str, limit: int = 20) -> list[dict]:
        """Return the newest conversations of the user that have a message.

        Messages and usage data are left out, so that the result stays small.
        """
        user_object_id = self._to_object_id(user_id)
        if user_object_id is None:
            return []

        cursor = (
            self.app_db["conversations"]
            .find(
                {"userId": user_object_id, "chat_attempt_num": {"$gt": 0}},
                {"messages": 0, "usage": 0},
            )
            .sort("updatedAt", -1)
            .limit(limit)
        )
        return [
            {
                "conversationId": str(document["_id"]),
                "questionId": str(document["questionId"]),
                "answer_status": document.get("answer_status", "unanswered"),
                "chat_attempt_num": int(document.get("chat_attempt_num", 0)),
                "updatedAt": document.get("updatedAt"),
            }
            for document in cursor
        ]

    def count_performance(self, user_id: str) -> dict:
        """
        Count the conversations of the user that have at least one message,
        and those where the student's answer was correct at least once.
        """
        user_object_id = self._to_object_id(user_id)
        if user_object_id is None:
            return {"problemsTried": 0, "solvedCorrectly": 0}

        conversations = self.app_db["conversations"]
        tried = conversations.count_documents(
            {"userId": user_object_id, "chat_attempt_num": {"$gt": 0}}
        )
        # Conversations stored before solved_correctly existed have no flag.
        # For those, the answer status is an approximate rule.
        solved = conversations.count_documents(
            {
                "userId": user_object_id,
                "$or": [
                    {"solved_correctly": True},
                    {
                        "solved_correctly": {"$exists": False},
                        "answer_status": {
                            "$in": ["correct_unverified", "completed"]
                        },
                    },
                ],
            }
        )
        return {"problemsTried": tried, "solvedCorrectly": solved}

    def save_messages(
        self,
        conversation_id: str,
        user_id: str,
        expected_version: int,
        messages: list[dict],
        chat_attempt_num: int,
        answer_attempt_num: int,
        hints_received: int,
        answer_status: str,
        usage: dict | None = None,
        *,
        images: list[dict] | None = None,
        solved_correctly: bool | None = None,
    ) -> bool:
        """
        Save messages and turn state only when ownership and the version match.
        solved_correctly is stored only when it is not None.
        """
        conversation_object_id = self._to_object_id(conversation_id)
        user_object_id = self._to_object_id(user_id)
        if conversation_object_id is None or user_object_id is None:
            return False

        now = datetime.now(timezone.utc)
        update = {
            "$set": {
                "messages": messages,
                "chat_attempt_num": chat_attempt_num,
                "answer_attempt_num": answer_attempt_num,
                "hints_received": hints_received,
                "answer_status": answer_status,
                "updatedAt": now,
            },
            "$inc": {"version": 1},
        }
        if usage is not None:
            update["$set"]["usage"] = usage
        if solved_correctly is not None:
            update["$set"]["solved_correctly"] = solved_correctly

        image_ids: list[ObjectId] = []
        if images:
            image_documents = [
                {
                    "conversationId": conversation_object_id,
                    "userId": user_object_id,
                    "mimeType": image["mimeType"],
                    "data": Binary(image["data"]),
                    "messageIndex": image.get("messageIndex"),
                    "createdAt": now,
                }
                for image in images
            ]
            inserted = self.app_db["conversation_images"].insert_many(
                image_documents
            )
            image_ids = inserted.inserted_ids

        try:
            result = self.app_db["conversations"].update_one(
                {
                    "_id": conversation_object_id,
                    "userId": user_object_id,
                    "version": int(expected_version),
                },
                update,
            )
        except PyMongoError:
            self._delete_images(image_ids)
            raise

        if result.modified_count != 1:
            self._delete_images(image_ids)
            return False

        return True

    def _delete_images(self, image_ids: list[ObjectId]) -> None:
        """Delete images that were not committed with a conversation update."""
        if image_ids:
            self.app_db["conversation_images"].delete_many(
                {"_id": {"$in": image_ids}}
            )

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
        question_sub_num_id: Union[int, List[int]] = None,
        question_order: Union[int, List[int]] = None,
        answer_type: Union[str, List[str]] = None,
        standardCode: Union[str, List[str]] = None,
        get_follow_up: bool = False,
    ) -> dict | None:

        match_filter = {}

        def add_filter(field, value, cast=str):
            if value is None:
                return

            if isinstance(value, list):
                match_filter[field] = {
                    "$in": [cast(v) for v in value]
                }
            else:
                match_filter[field] = cast(value)
        # Curriculum filters
        add_filter("grade", grade)
        add_filter("domain", domain)
        add_filter("cluster", cluster)
        add_filter("standard_num", standard_num)
        add_filter("standardCode", standardCode)

        # Question metadata filters
        add_filter("question_sub_num_id", question_sub_num_id, int)
        add_filter("answer_type", answer_type)

        # Follow-up selection
        if question_order is not None:
            add_filter("question_order", question_order, int)

        elif get_follow_up:
            match_filter["question_order"] = {"$gt": 0}

        else:
            match_filter["question_order"] = 0

        # Questions marked as excluded are kept but never shown.
        match_filter["excluded"] = {"$ne": True}

        # Retrieve one random matching question
        pipeline = [
            {"$match": match_filter},
            {"$sample": {"size": 1}},
        ]

        result = list(
            self.cc_db["common_core_questions"].aggregate(pipeline)
        )
        if not result:
            return None

        question = result[0]
        # Return the id as a string so the client can use it to link a
        # conversation to this question.
        question["_id"] = str(question["_id"])
        return question

    def get_question_by_id(self, question_id: str) -> dict | None:
        """Return one question by its id, or None when it does not exist."""
        question_object_id = self._to_object_id(question_id)
        if question_object_id is None:
            return None

        question = self.cc_db["common_core_questions"].find_one(
            {"_id": question_object_id}
        )
        if question is None:
            return None

        question["_id"] = str(question["_id"])
        return question

    def find_question_by_statement(self, statement: str) -> dict | None:
        """
        Return the question that has the same statement, or None.
        Case is ignored
        """
        normalized = " ".join(statement.split())
        question = self.cc_db["common_core_questions"].find_one(
            {"statement": normalized, "excluded": {"$ne": True}},
            sort=[("createdAt", ASCENDING)],
            collation=STATEMENT_COLLATION,
        )
        if question is None:
            return None

        question["_id"] = str(question["_id"])
        return question

    def tester(self):
        print("tutordata controller tester")
        dat = self.cc_db.common_core_questions.find_one()
        print(dat)

    def build_question_doc(self, generated, standard: dict, tag: str) -> dict:
        """
        Make a question document from a generated question.
        Parse or verification failures do not stop the question.
        Raises ValueError only if the statement or the standard
        information (grade, domain, cluster, standard_num) is missing.
        """
        if not (generated.statement or "").strip():
            raise ValueError("Generated question has no statement.")
        missing = [
            key
            for key in ("grade", "domain", "cluster", "standard_num")
            if not str(standard.get(key) or "").strip()
        ]
        if missing:
            raise ValueError(
                f"Standard information is missing: {', '.join(missing)}"
            )

        checked = check_question(
            statement=generated.statement,
            symbolic_struct=generated.new_symbolic_struct,
            answer=generated.answer,
            answer_type=generated.answer_type,
            accepted_answer_types=list(generated.accepted_answer_types),
        )

        grade = str(standard["grade"])
        domain = str(standard["domain"])
        cluster = str(standard["cluster"])
        standard_num = str(standard["standard_num"])
        standard_code = f"{grade}.{domain}.{cluster}.{standard_num}"

        accepted = list(generated.accepted_answer_types)
        if checked["answer_type"] not in accepted:
            accepted.append(checked["answer_type"])

        doc = {
            "standardCode": standard_code,
            "grade": grade,
            "domain": domain,
            "cluster": cluster,
            "standard_num": standard_num,
            # There is no method to make follow-up questions yet.
            "question_order": 0,
            "statement": generated.statement,
            "answer": generated.answer,
            "new_symbolic_struct": generated.new_symbolic_struct,
            "answer_type": checked["answer_type"],
            "accepted_answer_types": accepted,
            "answerVerificationStatus": checked["answerVerificationStatus"],
            "answerVerificationDetail": checked["answerVerificationDetail"],
            "tag": tag,
            "createdAt": datetime.now(timezone.utc),
        }
        # These fields exist only when the symbolic structure was parsed.
        for key in ("equationCount", "parsedSymbolicStruct"):
            if key in checked:
                doc[key] = checked[key]
        return doc

    def _next_question_sub_num_id(self, standard_code: str) -> int:
        """
        Return the next free question_sub_num_id for a standard.

        A counter document for each standard holds the last number used.
        Before each increment, the counter is raised to the largest number
        already in common_core_questions, so seeded questions are never
        reused. Both updates are atomic, so concurrent calls get different
        numbers.
        """
        questions = self.cc_db["common_core_questions"]
        counters = self.cc_db["question_sub_num_counters"]

        highest = next(
            questions.aggregate([
                {"$match": {"standardCode": standard_code}},
                {"$group": {"_id": None, "max": {"$max": "$question_sub_num_id"}}},
            ]),
            None,
        )
        current_max = int(highest["max"]) if highest and highest["max"] is not None else -1

        counters.update_one(
            {"_id": standard_code},
            {"$max": {"seq": current_max}},
            upsert=True,
        )
        counter = counters.find_one_and_update(
            {"_id": standard_code},
            {"$inc": {"seq": 1}},
            return_document=ReturnDocument.AFTER,
        )
        return int(counter["seq"])

    def insert_new_question(self, question_doc: dict, max_attempts: int = 3) -> dict:
        """
        Give the question a new question_sub_num_id and id, then insert it.

        This never replaces a question that already exists. If the id is
        already used, it tries again with the next number.
        """
        collection = self.cc_db["common_core_questions"]
        standard_code = question_doc["standardCode"]

        for _ in range(max_attempts):
            sub_num_id = self._next_question_sub_num_id(standard_code)
            doc = {
                **question_doc,
                "question_sub_num_id": sub_num_id,
                "id": (
                    f"{standard_code}-{question_doc['answer_type']}-"
                    f"{sub_num_id}-{question_doc['question_order']}"
                ),
            }
            try:
                result = collection.insert_one(doc)
            except DuplicateKeyError:
                logger.warning("Question id %s already exists; trying again", doc["id"])
                continue

            doc["_id"] = str(result.inserted_id)
            return doc

        raise RuntimeError(
            f"Could not find a free question id for {standard_code} "
            f"after {max_attempts} attempts."
        )
