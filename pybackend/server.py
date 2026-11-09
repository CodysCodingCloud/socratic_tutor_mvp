import asyncio
import json
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import cast

from agent import Agent, AgentOptions, StepEventError
from fastapi.concurrency import run_in_threadpool
from openai import AsyncOpenAI, OpenAIError
from openai.types.chat.parsed_chat_completion import ParsedChatCompletionMessage
from pymongo.errors import PyMongoError
from rate_limiter import RateLimiter
from request_types import LoginRequest, RegisterRequest, SendMessageRequest
from tutor_data_controller import TutorDataController
from tutor_turn import TutorTurn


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


HINT_LIMIT = 3
SYSTEM_PROMPT_PATH = (
    Path(__file__).parent / "tutor_data_controller" / "sysprompt.md"
)


def _load_system_prompt() -> str:
    with SYSTEM_PROMPT_PATH.open(encoding="utf-8") as file:
        return file.read()


def _next_answer_status(current: str, turn: TutorTurn) -> str:
    """Return the answer status to store after one turn."""
    if turn.ready_to_move_on:
        return "completed"
    if turn.correct:
        return "correct_unverified"
    if turn.answer_attempted:
        return "incorrect"
    return current


class Server:
    def __init__(self):
        model = os.getenv("OPENAI_MODEL")
        if not model:
            raise RuntimeError(
                "OPENAI_MODEL is not set. Configure the model explicitly; "
                "there is no default."
            )

        self.controller = TutorDataController()
        self.system_prompt = _load_system_prompt()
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
            base_url = (
                os.getenv("OPENAI_BASE_URL")
                or "https://api.openai.com/v1"
            )
            self._backend = AsyncOpenAI(base_url=base_url)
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

    def _tutor_input(
        self,
        conversation_id: str,
        conversation: dict,
        user_input: str,
        question: dict,
    ) -> str:
        """Build the input for one turn without changing the stored transcript."""
        return json.dumps(
            {
                "user_input": user_input,
                "conversation_id": conversation_id,
                "chat_attempt_num": int(conversation.get("chat_attempt_num", 0)) + 1,
                "hints_received": int(conversation.get("hints_received", 0)),
                "problem": question,
                "context": conversation.get("messages", []),
            },
            ensure_ascii=False,
        )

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

            question = await run_in_threadpool(
                self.controller.get_question_by_id,
                str(conversation.get("questionId", "")),
            )
            if question is None:
                raise ConversationNotFound()

            if not self.limiter.allow():
                raise RateLimitExceeded(self.limiter.retry_after())

            try:
                agent = Agent.with_messages(
                    self.backend,
                    self.options,
                    [{"role": "system", "content": self.system_prompt}],
                )
            except OpenAIError as error:
                raise AgentFailure(str(error))

            agent.start_turn(
                self._tutor_input(
                    conversation_id, conversation, payload.message, question
                )
            )
            event = await agent.step([], TutorTurn)

            if isinstance(event, StepEventError):
                raise AgentFailure(str(event.error))

            completion = agent.last_completion()
            if completion is None or not completion.choices:
                raise AgentFailure("The model returned no choices.")

            message = cast(
                ParsedChatCompletionMessage[TutorTurn],
                completion.choices[0].message,
            )
            turn = message.parsed
            if turn is None:
                raise AgentFailure("The model returned no structured turn.")

            chat_attempt_num = int(conversation.get("chat_attempt_num", 0)) + 1
            hints_received = int(conversation.get("hints_received", 0))
            if turn.response_is_hint:
                hints_received = min(hints_received + 1, HINT_LIMIT)
            answer_status = _next_answer_status(
                conversation.get("answer_status", "unanswered"), turn
            )

            # The model transcript holds the wrapper input and the JSON reply.
            # History keeps the student's text and the reply text.
            stored_messages = list(conversation.get("messages", [])) + [
                {"role": "user", "content": payload.message},
                {"role": "assistant", "content": turn.response_text},
            ]

            usage = agent.usage()
            usage_data = usage.model_dump() if hasattr(usage, "model_dump") else None
            saved = await run_in_threadpool(
                self.controller.save_messages,
                conversation_id,
                user_id,
                conversation.get("version", 0),
                stored_messages,
                chat_attempt_num,
                hints_received,
                answer_status,
                usage_data,
            )
            if not saved:
                raise MessageSaveFailed()

            return {
                "id": uuid.uuid4().hex,
                "sender": "tutor",
                "text": turn.response_text,
                "conversationId": conversation_id,
            }

    def get_common_core(self):
        result = self.controller.get_cc_data()
        return result

    def get_question(self, payload):
        print(payload)
        grade = payload.grade
        domain = payload.domain
        cluster = payload.cluster
        standard_num = payload.standard_num
        question_sub_num_id = payload.question_sub_num_id
        question_order = payload.question_order
        get_follow_up = payload.get_follow_up
        result = self.controller.get_question(
            grade=grade,
            domain=domain,
            cluster=cluster,
            standard_num=standard_num,
            question_sub_num_id=question_sub_num_id,
            question_order=question_order,
            get_follow_up=bool(get_follow_up),
        )
        print(result)
        return result
