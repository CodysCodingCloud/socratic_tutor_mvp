import asyncio
import os
import uuid

from agent import Agent, AgentOptions, StepEventError
from openai import AsyncOpenAI, OpenAIError
from rate_limiter import RateLimiter
from request_types import LoginRequest, RegisterRequest, SendMessageRequest
from tutor_data_controller import TutorDataController


class ConversationNotFound(Exception):
    """The conversation does not exist or belongs to another user."""


class AgentFailure(Exception):
    """The AI backend did not return a usable answer."""


class ConversationBusy(Exception):
    """A turn for this conversation is already in progress."""


class RateLimitExceeded(Exception):
    """The provider requests-per-minute limit is reached."""

    def __init__(self, retry_after: float) -> None:
        self.retry_after = retry_after
        super().__init__("The provider requests-per-minute limit is reached.")


class Server:
    def __init__(self):
        self.controller = TutorDataController()
        self.options: AgentOptions = {
            "model": os.getenv("OPENAI_MODEL") or "gpt-4o-mini",
        }
        self._backend: AsyncOpenAI | None = None
        self._locks: dict[str, asyncio.Lock] = {}
        self.limiter = RateLimiter()

    @property
    def backend(self) -> AsyncOpenAI:
        """Create the shared client on first use, not at import."""
        if self._backend is None:
            self._backend = AsyncOpenAI()
        return self._backend

    def login(self, payload: LoginRequest) -> dict | None:
        """Return the signed-in user, or None when credentials are invalid."""
        result = self.controller.sign_in(payload.email, payload.password)
        if result is None:
            return None

        profile = result.get("profile") or {}
        return {
            "userId": result["userId"],
            "email": result["email"],
            **profile,
        }

    def register(self, payload: RegisterRequest) -> dict | None:
        """Return the created user, or None if the email is already taken."""
        user_id = self.controller.sign_up(
            payload.first_name,
            payload.last_name,
            payload.email,
            payload.password,
            payload.grade_level,
        )
        if user_id is None:
            return None

        return {
            "userId": user_id,
            "first_name": payload.first_name,
            "last_name": payload.last_name,
            "email": payload.email,
            "grade_level": payload.grade_level,
        }

    def create_conversation(self, user_id: str) -> str:
        """Create a new conversation and return its id."""
        return self.controller.create_conversation(user_id)

    def list_conversations(self, user_id: str) -> list[str]:
        """Return the ids of all conversations that belong to the user."""
        return self.controller.list_conversations(user_id)

    async def send_message(
        self,
        user_id: str,
        payload: SendMessageRequest,
    ) -> dict:
        """Run one tutor turn and save the new messages."""
        conversation_id = payload.conversationId

        # For now, locks are used to prevent a conversation from getting requests at the same time
        # TODO: this doesn't prevent syncing problems (e.g. client A sends message while client B is still on the old state,
        # and so client B sending a message may lead to a surprising response per the actual message history).
        lock = self._locks.setdefault(conversation_id, asyncio.Lock())
        if lock.locked():
            raise ConversationBusy()

        async with lock:
            conversation = self.controller.get_conversation(conversation_id, user_id)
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
            self.controller.save_messages(conversation_id, messages, usage_data)

            reply = messages[-1]
            return {
                "id": uuid.uuid4().hex,
                "sender": "tutor",
                "text": reply.get("content") or "",
                "conversationId": conversation_id,
            }
