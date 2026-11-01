import asyncio
import os
import uuid
from contextlib import asynccontextmanager

from agent import Agent, AgentOptions, StepEventError
from fastapi.concurrency import run_in_threadpool
from openai import AsyncOpenAI, OpenAIError
from pymongo.errors import PyMongoError
from rate_limiter import RateLimiter
from request_types import LoginRequest, RegisterRequest, SendMessageRequest
from tutor_data_controller import TutorDataController


class ConversationNotFound(Exception):
    """The conversation does not exist or belongs to another user."""


class QuestionNotFound(Exception):
    """The question does not exist or the id is not valid."""


class AccountIncomplete(Exception):
    """The account has a credential record but no user profile."""


class RegistrationFailed(Exception):
    """The account could not be stored."""


class AgentFailure(Exception):
    """The AI backend did not return a usable answer."""


class MessageSaveFailed(Exception):
    """The generated conversation state could not be stored."""


class ConversationBusy(Exception):
    """A turn for this conversation is already in progress."""


class RateLimitExceeded(Exception):
    """The provider requests-per-minute limit is reached."""

    def __init__(self, retry_after: float) -> None:
        self.retry_after = retry_after
        super().__init__("RPM exceeded.")


class Server:
    def __init__(self):
        model = os.getenv("OPENAI_MODEL")
        if not model:
            raise RuntimeError(
                "OPENAI_MODEL is not set. Configure the model explicitly; "
                "there is no default."
            )

        self.controller = TutorDataController()
        self.options: AgentOptions = {"model": model}
        self._backend: AsyncOpenAI | None = None
        self._conversation_locks: dict[tuple[str, str], asyncio.Lock] = {}
        self.limiter = RateLimiter()

    @asynccontextmanager
    async def _try_get_lock(self, user_id: str, conversation_id: str):
        """Hold the lock for one user's conversation, or raise ConversationBusy."""
        key = (user_id, conversation_id)
        lock = self._conversation_locks.setdefault(key, asyncio.Lock())
        if lock.locked():
            raise ConversationBusy()

        try:
            async with lock:
                yield
        finally:
            # Remove the entry after done to free memory.
            if self._conversation_locks.get(key) is lock and not lock.locked():
                del self._conversation_locks[key]

    @property
    def backend(self) -> AsyncOpenAI:
        """Lazy-init the backend"""
        if self._backend is None:
            self._backend = AsyncOpenAI()
        return self._backend

    def login(self, payload: LoginRequest) -> dict | None:
        """Return the signed-in user and session token, or None on failure."""
        result = self.controller.sign_in(payload.email, payload.password)
        if result is None:
            return None

        profile = result.get("profile")
        if profile is None:
            raise AccountIncomplete()

        return {
            "user": {
                "userId": result["userId"],
                "email": result["email"],
                **profile,
            },
            "token": self.controller.create_session(result["userId"]),
        }

    def register(self, payload: RegisterRequest) -> dict | None:
        """Return the created user, or None if the email is already taken."""
        try:
            user_id = self.controller.sign_up(
                payload.first_name,
                payload.last_name,
                payload.email,
                payload.password,
                payload.grade_level,
            )
        except PyMongoError as error:
            raise RegistrationFailed(str(error)) from error

        if user_id is None:
            return None

        return {
            "user": {
                "userId": user_id,
                "first_name": payload.first_name,
                "last_name": payload.last_name,
                "email": payload.email,
                "grade_level": payload.grade_level,
            },
            "token": self.controller.create_session(user_id),
        }

    def resolve_session(self, token: str) -> str | None:
        """Return the user id for a valid session token."""
        return self.controller.resolve_session(token)

    def create_conversation(self, user_id: str, question_id: str) -> str:
        """Create a new conversation for the given question and return its id."""
        if self.controller.get_question_by_id(question_id) is None:
            raise QuestionNotFound()
        return self.controller.create_conversation(user_id, question_id)

    def list_conversations(self, user_id: str) -> list[str]:
        """Return the ids of all conversations that belong to the user."""
        return self.controller.list_conversations(user_id)

    # TODO Remve
    async def decide(self, conversation_id: str, user_id: str):
        """
        Trigger the decision router for what the user wants. Transitions the conversation state
        from inactive (user explains what they want) to active (working through an assigned
        question).
        """
        # Must check whether the conversation exists for that user first before taking a lock, to avoid another user
        # from creating a lock for that convo.
        conversation = self.controller.get_conversation(
            conversation_id, user_id)
        if conversation is None:
            raise ConversationNotFound()

        async with self._try_get_lock(user_id, conversation_id):
            # Read again under the lock so the turn uses the current messages.
            conversation = self.controller.get_conversation(
                conversation_id, user_id)
            if conversation is None:
                raise ConversationNotFound()

            # TODO: Agent needs to support structured output! Or, it can make a tool call?
            # Here, the agent must report what it routes the user to?

    async def send_message(
        self,
        user_id: str,
        payload: SendMessageRequest,
    ) -> dict:
        """Run one tutor turn and save the new messages."""
        conversation_id = payload.conversationId

        # The lock serializes turns in this server process. The version check on
        # save_messages also rejects a stale write if that assumption changes.
        conversation = await run_in_threadpool(
            self.controller.get_conversation, conversation_id, user_id
        )
        if conversation is None:
            raise ConversationNotFound()

        async with self._try_get_lock(user_id, conversation_id):
            # Read again under the lock so the turn uses the current messages.
            conversation = await run_in_threadpool(
                self.controller.get_conversation, conversation_id, user_id
            )
            if conversation is None:
                raise ConversationNotFound()

            if not self.limiter.allow():
                raise RateLimitExceeded(self.limiter.retry_after())

            try:
                agent = Agent.with_messages(
                    self.backend,
                    self.options,
                    conversation.get("messages", []),
                )
            except OpenAIError as error:
                raise AgentFailure(str(error))

            agent.start_turn(payload.message)
            event = await agent.step([])

            if isinstance(event, StepEventError):
                raise AgentFailure(str(event.error))

            messages = agent.messages()
            usage = agent.usage()
            usage_data = usage.model_dump() if hasattr(usage, "model_dump") else None
            saved = await run_in_threadpool(
                self.controller.save_messages,
                conversation_id,
                user_id,
                conversation.get("version", 0),
                messages,
                usage_data,
            )
            if not saved:
                raise MessageSaveFailed()

            reply = messages[-1]
            return {
                "id": uuid.uuid4().hex,
                "sender": "tutor",
                "text": reply.get("content") or "",
                "conversationId": conversation_id,
            }

    def get_common_core(self):
        result = self.controller.get_cc_data()
        return result

    def get_question(self, payload):
        grade = payload.get("grade", None)
        domain = payload.get("domain", None)
        cluster = payload.get("cluster", None)
        standard_num = payload.get("standard_num", None)
        question_sub_num_id = payload.get("question_sub_num_id", None)
        question_order = payload.get("question_order", None)
        get_follow_up = payload.get("get_follow_up", None)
        result = self.controller.get_question(
            grade,
            domain,
            cluster,
            standard_num,
            question_sub_num_id,
            question_order,
            get_follow_up)
        return result
