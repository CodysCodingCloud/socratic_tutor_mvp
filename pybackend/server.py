import asyncio
import base64
import json
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import cast

from agent import (
    Agent,
    AgentOptions,
    Message,
    StepEventError,
    StepEventFinished,
)
from fastapi.concurrency import run_in_threadpool
from openai import AsyncOpenAI
from openai.types.chat import (
    ChatCompletionContentPartImageParam,
    ChatCompletionContentPartParam,
    ChatCompletionContentPartTextParam,
)
from pymongo.errors import PyMongoError
from rate_limiter import RateLimiter
from request_types import (
    LoginRequest,
    RegisterRequest,
    SendMessageRequest,
    decode_image_data_url,
)
from bson import ObjectId
from tutor_data_controller import (
    MathProblemSchema,
    TutorDataController,
    UserPosedQuestionSchema,
    gen_question_prompt,
    user_question_prompt,
)
from tutor_data_controller.symbolic_validation import infer_answer_type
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


class QuestionValidationFailed(Exception):
    """
    A generated question cannot be stored. The statement or answer is
    empty, the standard is not known, the answer check failed, or a
    concept question has a numeric answer.
    """


class NotAcademicQuestion(Exception):
    """The user text is not about mathematics."""


class MessageSaveFailed(Exception):
    """The generated conversation state could not be stored."""


class ConversationBusy(Exception):
    """A turn for this conversation is already in progress."""


class ConversationClosed(Exception):
    """The conversation is completed or reached its turn limit."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


class RateLimitExceeded(Exception):
    """The provider requests-per-minute limit is reached."""

    def __init__(self, retry_after: float) -> None:
        self.retry_after = retry_after
        super().__init__("RPM exceeded.")


HINT_LIMIT = 3
# Rule 3 in sysprompt.md tells the tutor to conclude at this turn number.
MAX_TURNS = 10
# The tutor model. OPENAI_BASE_URL must point at a provider that knows this id.
# "or" also uses the default when the variable is set but empty.
TUTOR_MODEL = os.getenv("TUTOR_MODEL") or "nvidia/nemotron-3.5-super-vl:free"
# The model that generates new questions. Default: the tutor model.
QUESTION_GENERATION_MODEL = os.getenv(
    "QUESTION_GENERATION_MODEL") or TUTOR_MODEL
# Requests per minute sent to the model provider. Keep this at or below
# the provider's limit.
try:
    RATE_LIMIT_RPM = int(os.getenv("RATE_LIMIT_RPM") or 40)
except ValueError:
    print(
        f"RATE_LIMIT_RPM must be a whole number got {os.getenv('RATE_LIMIT_RPM')!r}"
    )
    RATE_LIMIT_RPM = 40
# Fields that are not sent to the user, because they show the answer.
HIDDEN_QUESTION_FIELDS = (
    "answer",
    "new_symbolic_struct",
    "parsedSymbolicStruct",
    "answerVerificationDetail",
)
# Placeholder until streak days are recorded.
DUMMY_STREAK = {"current": 0, "longest": 0}
SYSTEM_PROMPT_PATH = (
    Path(__file__).parent / "tutor_data_controller" / "sysprompt.md"
)
QUESTION_GENERATION_SYSTEM_PROMPT_PATH = (
    Path(__file__).parent / "tutor_data_controller" /
    "question_generation_sysprompt.md"
)


class Sysprompts:
    CONTROLLER = 0
    QUESTION_GENERATOR = 1


def _load_system_prompt(sysprompt_enum=0) -> str:
    sys_prompt_path = SYSTEM_PROMPT_PATH
    match sysprompt_enum:
        case Sysprompts.CONTROLLER:
            sys_prompt_path = SYSTEM_PROMPT_PATH
        case Sysprompts.QUESTION_GENERATOR:
            sys_prompt_path = QUESTION_GENERATION_SYSTEM_PROMPT_PATH
        case Sysprompts_:
            sys_prompt_path = SYSTEM_PROMPT_PATH
    with sys_prompt_path.open(encoding="utf-8") as file:
        return file.read()


def _next_answer_status(current: str, turn: TutorTurn) -> str:
    """Return the answer status to store after one turn."""
    if current == "completed":
        # Completion is final. A later turn cannot reopen the problem.
        return current
    if turn.ready_to_move_on:
        return "completed"
    if turn.correct:
        return "correct_unverified"
    if turn.answer_attempted:
        return "incorrect"
    return current


def _closed_reason(conversation: dict) -> str | None:
    """Return why the conversation accepts no further turn, or None."""
    if conversation.get("answer_status") == "completed":
        return "completed"
    if int(conversation.get("chat_attempt_num", 0)) >= MAX_TURNS:
        return "turn_limit_reached"
    return None


def _image_content_part(
    mime_type: str, data: bytes
) -> ChatCompletionContentPartImageParam:
    """Return one image part for a Chat Completions message."""
    encoded = base64.b64encode(data).decode("ascii")
    return {
        "type": "image_url",
        "image_url": {
            "url": f"data:{mime_type};base64,{encoded}",
            "detail": "high",
        },
    }


def _image_attachment(mime_type: str, data: bytes) -> dict:
    """Return one image in the shape used by the fetch response."""
    encoded = base64.b64encode(data).decode("ascii")
    return {
        "mimeType": mime_type,
        "dataUrl": f"data:{mime_type};base64,{encoded}",
    }


def _format_symbolic_struct(struct: dict) -> list[str]:
    """Format symbolic variables, equations, and targets as plain-text lines."""
    if not isinstance(struct, dict):
        return []

    lines: list[str] = []
    for variable in struct.get("variables") or []:
        if not isinstance(variable, dict):
            continue
        name = variable.get("name")
        expression = variable.get("expression")
        if name and expression:
            lines.append(f"Variable: {name} = {expression}")
        elif name:
            lines.append(f"Variable: {name}")

    for equation in struct.get("equations") or []:
        if not isinstance(equation, dict):
            continue
        lhs = equation.get("lhs")
        rhs = equation.get("rhs")
        if lhs is not None and rhs is not None:
            lines.append(f"Equation: {lhs} = {rhs}")

    question_meta = struct.get("question")
    if isinstance(question_meta, dict):
        target = question_meta.get("target")
        depends_on = (
            question_meta.get("dependsOn")
            or question_meta.get("depends_on")
            or []
        )
        if target and depends_on:
            deps = ", ".join(str(item) for item in depends_on)
            lines.append(f"Target: {target} (depends on: {deps})")
        elif target:
            lines.append(f"Target: {target}")

    return lines


def _pair_images_by_message(
    messages: list[dict], images: list[dict]
) -> dict[int, list[dict]]:
    """Group the stored images under the index of their user message."""
    paired: dict[int, list[dict]] = {}
    for index, message in enumerate(messages):
        if message.get("role") == "user":
            paired[index] = []

    for image in images:
        target = paired.get(image.get("messageIndex"))
        if target is not None:
            target.append(image)

    return paired


def _conversation_messages(
    conversation: dict, images: list[dict]
) -> list[dict]:
    """Return the stored transcript with images attached to user messages."""
    raw_messages = conversation.get("messages", [])
    paired = _pair_images_by_message(raw_messages, images)

    items: list[dict] = []
    for index, message in enumerate(raw_messages):
        role = message.get("role")
        if role not in ("user", "assistant"):
            continue

        item: dict = {
            "sender": "student" if role == "user" else "tutor",
            "text": str(message.get("content", "")),
        }
        if role == "user":
            item["images"] = [
                _image_attachment(image["mimeType"], image["data"])
                for image in paired.get(index, [])
            ]
        items.append(item)

    return items


def _history_messages(
    conversation: dict, images: list[dict]
) -> list[Message]:
    """Build Chat Completions history messages with images on their user turns."""
    raw_messages = conversation.get("messages", [])
    paired = _pair_images_by_message(raw_messages, images)

    history: list[Message] = []
    for index, message in enumerate(raw_messages):
        role = message.get("role")
        text = str(message.get("content", ""))
        if role == "user":
            turn_images = paired.get(index, [])
            parts: list[ChatCompletionContentPartParam] = []
            # A message can hold an image without text. Send a text part only
            # when there is text, because some providers reject an empty one.
            if text:
                text_part: ChatCompletionContentPartTextParam = {
                    "type": "text",
                    "text": text,
                }
                parts.append(text_part)
            parts.extend(
                _image_content_part(image["mimeType"], image["data"])
                for image in turn_images
            )
            content: str | list[ChatCompletionContentPartParam] = (
                parts if turn_images else text
            )
            history.append({"role": "user", "content": content})
        elif role == "assistant":
            history.append({"role": "assistant", "content": text})

    return history


class Server:
    def __init__(self):
        self.controller = TutorDataController()
        self.system_prompt = _load_system_prompt()
        self.question_generator_system_prompt = _load_system_prompt(1)
        self.options: AgentOptions = {
            "model": TUTOR_MODEL,
            "reasoning_effort": "high",
        }
        self._backend: AsyncOpenAI | None = None
        self._conversation_locks: dict[tuple[str, str], asyncio.Lock] = {}
        self.common_core_standard_info: dict | None = None
        self.limiter = RateLimiter(RATE_LIMIT_RPM)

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

    def list_conversations(self, user_id: str) -> list[dict]:
        """Return the newest conversations of the user, without messages."""
        summaries: list[dict] = []
        for record in self.controller.list_conversations(user_id):
            question = self.controller.get_question_by_id(record["questionId"])
            if question is None:
                # The conversation cannot be opened without its question.
                continue
            summaries.append(
                {
                    "conversationId": record["conversationId"],
                    "statement": question.get("statement", ""),
                    "grade": question.get("grade", ""),
                    "standardCode": question.get("standardCode", ""),
                    "answerStatus": record["answer_status"],
                    "chatAttemptNum": record["chat_attempt_num"],
                    "updatedAt": record["updatedAt"],
                    "closedReason": _closed_reason(record),
                }
            )
        return summaries

    def get_conversation_full(self, conversation_id: str, user_id: str) -> dict | None:
        """Return a full conversation by id"""
        return self.controller.get_conversation_full(conversation_id, user_id)

    def fetch_conversation(
        self, user_id: str, conversation_id: str
    ) -> dict:
        """Return one conversation in the shape the frontend renders."""
        conversation = self.controller.get_conversation(
            conversation_id, user_id
        )
        if conversation is None:
            raise ConversationNotFound()

        question = self.controller.get_question_by_id(
            str(conversation.get("questionId", ""))
        )
        if question is None:
            raise QuestionNotFound()

        images = self.controller.get_conversation_images(
            conversation_id, user_id
        )
        return {
            "question": question,
            "messages": _conversation_messages(conversation, images),
            "answerStatus": conversation.get("answer_status", "unanswered"),
            "hintsReceived": int(conversation.get("hints_received", 0)),
            "chatAttemptNum": int(conversation.get("chat_attempt_num", 0)),
            "answerAttemptNum": int(conversation.get("answer_attempt_num", 0)),
            "closedReason": _closed_reason(conversation),
        }

    def get_stats(self, user_id: str) -> dict:
        """Return the streak, performance counts, and areas for improvement."""
        return {
            "streak": dict(DUMMY_STREAK),
            "performance": self.controller.count_performance(user_id),
            "areasForImprovement": "",
        }

    def _format_user_turn(
        self,
        conversation: dict,
        user_input: str,
        question: dict,
    ) -> str:
        """Prepend current turn statistics and problem data to the user message."""
        attempt_num = int(conversation.get("chat_attempt_num", 0)) + 1
        hints_received = int(conversation.get("hints_received", 0))
        answer_status = conversation.get("answer_status", "unanswered")

        lines = [
            "<turn_context>",
            f"Turn number: {attempt_num}",
            f"Hints given: {hints_received} of {HINT_LIMIT}",
            f"Answer status: {answer_status}",
            f"Grade: {question.get('grade', '')}",
            f"Standard: {question.get('standardCode', '')}",
            f"Problem statement: {question.get('statement', '')}",
            f"Reference answer: {question.get('answer', '')}",
            (
                "Answer verification: "
                f"{question.get('answerVerificationStatus', 'unchecked')}"
            ),
        ]
        symbolic_lines = _format_symbolic_struct(
            question.get("parsedSymbolicStruct") or {}
        )
        if symbolic_lines:
            lines.append("Symbolic relationships:")
            lines.extend(f"  {line}" for line in symbolic_lines)
        lines.append("</turn_context>")

        header = "\n".join(lines)
        return f"{header}\n\n{user_input}"

    async def send_message(
        self,
        user_id: str,
        payload: SendMessageRequest,
    ) -> dict:
        """Run one tutor turn and save the new messages."""
        conversation_id = payload.conversationId

        async with self._try_get_lock(user_id, conversation_id):
            conversation = await run_in_threadpool(
                self.controller.get_conversation, conversation_id, user_id
            )
            if conversation is None:
                raise ConversationNotFound()

            closed_reason = _closed_reason(conversation)
            if closed_reason is not None:
                raise ConversationClosed(closed_reason)

            question = await run_in_threadpool(
                self.controller.get_question_by_id,
                str(conversation.get("questionId", "")),
            )
            if question is None:
                raise QuestionNotFound()

            new_image = None
            if payload.image is not None:
                mime_type, image_data = decode_image_data_url(payload.image)
                new_image = {
                    "mimeType": mime_type,
                    "data": image_data,
                    "messageIndex": len(conversation.get("messages", [])),
                }

            user_text = payload.message

            stored_images = await run_in_threadpool(
                self.controller.get_conversation_images,
                conversation_id,
                user_id,
            )

            if not self.limiter.allow():
                raise RateLimitExceeded(self.limiter.retry_after())

            history = _history_messages(conversation, stored_images)
            turn_text = self._format_user_turn(
                conversation, user_text, question
            )

            content: str | list[ChatCompletionContentPartParam]
            if new_image is not None:
                text_part: ChatCompletionContentPartTextParam = {
                    "type": "text",
                    "text": turn_text,
                }
                content = [
                    text_part,
                    _image_content_part(
                        new_image["mimeType"], new_image["data"]
                    ),
                ]
            else:
                content = turn_text

            agent = Agent.with_messages(
                self.backend,
                self.options,
                [
                    {"role": "system", "content": self.system_prompt},
                    *history,
                ],
            )

            agent.start_turn(content)
            event = await agent.step([], TutorTurn)

            if isinstance(event, StepEventError):
                raise AgentFailure(str(event.error))

            turn = event.result if isinstance(
                event, StepEventFinished) else None
            if turn is None:
                raise AgentFailure("The model returned no structured output.")
            turn = cast(TutorTurn, turn)


            chat_attempt_num = int(conversation.get("chat_attempt_num", 0)) + 1
            hints_received = int(conversation.get("hints_received", 0))
            answer_attempt_num = int(conversation.get("answer_attempt_num", 0))
            if turn.answer_attempted:
                answer_attempt_num += 1
            if turn.response_is_hint:
                hints_received = min(hints_received + 1, HINT_LIMIT)

            answer_status = _next_answer_status(
                conversation.get("answer_status", "unanswered"), turn
            )

            # A correct answer stays counted after a later incorrect turn.
            solved_correctly = bool(
                conversation.get("solved_correctly")
            ) or turn.correct

            # Append the new messages to history
            stored_messages = list(conversation.get("messages", [])) + [
                {"role": "user", "content": user_text},
                {
                    "role": "assistant",
                    "content": turn.response_text,
                    "misconception": turn.misconception,
                },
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
                answer_attempt_num,
                hints_received,
                answer_status,
                usage_data,
                images=[new_image] if new_image else None,
                solved_correctly=solved_correctly,
            )
            if not saved:
                raise MessageSaveFailed()

            closed_after_turn = _closed_reason(
                {
                    "answer_status": answer_status,
                    "chat_attempt_num": chat_attempt_num,
                }
            )
            return {
                "id": uuid.uuid4().hex,
                "sender": "tutor",
                "text": turn.response_text,
                "conversationId": conversation_id,
                "answerStatus": answer_status,
                "answerAttemptNum": answer_attempt_num,
                "chatAttemptNum": chat_attempt_num,
                "hintsReceived": hints_received,
                "closedReason": closed_after_turn,
            }

    def get_common_core(self):
        """
        caches common core data and pulls from cache if available.
        data is called often enough that it does not need to be repulled to reduce data retrieval speed
        """
        if self.common_core_standard_info:
            return self.common_core_standard_info
        result = self.controller.get_cc_data()
        self.common_core_standard_info = result
        return result

    def get_question(self, payload):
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
        return result

    def _standards_by_code(self) -> dict[str, dict]:
        """
        Return each standard by its standardCode. The values have the
        same keys as the standard that generate_new_question accepts.
        """
        standards: dict[str, dict] = {}
        for grade_doc in self.get_common_core():
            for domain in grade_doc.get("domains", []):
                for cluster in domain.get("clusters", []):
                    for standard in cluster.get("standards", []):
                        standards[standard["standardCode"]] = {
                            "grade": str(grade_doc["gradeLevel"]),
                            "domain": domain["domainId"],
                            "domainName": domain.get("domainName"),
                            "cluster": cluster["clusterId"],
                            "clusterName": cluster.get("clusterName"),
                            "standard_num": standard["standardNum"],
                            "standardLearningObjectiveText": standard.get(
                                "standardLearningObjectiveText"
                            ),
                            "standard": standard["standardCode"],
                        }
        return standards

    async def _run_question_agent(
        self, prompt: str, schema
    ):
        """Send one prompt to the question model and return the parsed result."""
        options: AgentOptions = {"model": QUESTION_GENERATION_MODEL}
        messages: list[Message] = [
            {"role": "system", "content": self.question_generator_system_prompt},
            {"role": "user", "content": prompt},
        ]
        agent = Agent.with_messages(
            self.backend,
            options=options,
            messages=messages
        )
        event = await agent.step([], schema)

        if isinstance(event, StepEventError):
            raise AgentFailure(f"Question generation failed: {event.error}")
        if not isinstance(event, StepEventFinished):
            raise AgentFailure(f"Unexpected agent event: {event}")
        if event.result is None:
            raise AgentFailure(
                "Agent finished without returning a parsed result.")

        # Validate again so the return type is always the given schema.
        return schema.model_validate(event.result.model_dump())

    async def _gen_new_question(self, standard: dict) -> MathProblemSchema:
        """Ask the model for one question for a standard. Does not store it."""
        prompt = gen_question_prompt.replace(
            "{standard_info}", json.dumps(standard, indent=2)
        )
        return await self._run_question_agent(prompt, MathProblemSchema)

    async def generate_new_question(self, standard: dict) -> dict:
        """
        Generate a question for a standard, validate it, and insert it.
        Returns the stored question document.
        """
        generated = await self._gen_new_question(standard)

        try:
            question_doc = await run_in_threadpool(
                self.controller.build_question_doc,
                generated,
                standard,
                QUESTION_GENERATION_MODEL,
            )
        except ValueError as error:
            # Only a missing statement or missing standard information
            # gets here. Parse and verification failures do not.
            raise QuestionValidationFailed(str(error)) from error

        return await run_in_threadpool(
            self.controller.insert_new_question, question_doc
        )

    @staticmethod
    def _public_question(
        question: dict, standards: dict[str, dict], is_existing: bool
    ) -> dict:
        """Return the question without the fields that show the answer."""
        public = {
            key: value
            for key, value in question.items()
            if key not in HIDDEN_QUESTION_FIELDS
        }
        if "userId" in public:
            public["userId"] = str(public["userId"])
        standard = standards.get(question.get("standardCode", ""), {})
        public["standardLearningObjectiveText"] = standard.get(
            "standardLearningObjectiveText"
        )
        public["isExisting"] = is_existing
        return public

    async def user_posed_academic_question(
        self, user_id: str, message: str
    ) -> dict:
        """
        Convert a math question from the user into a stored question.

        If a stored question has the same statement as the message, that
        question is returned and the model is not used. Otherwise the model finds the
        standard of the question and writes the statement, symbolic
        structure and answer. The question is stored only if the standard
        exists and the answer check does not fail. A concept question has
        no calculated answer, so its answer is a reference answer in words
        and is not checked.
        Returns the question without the fields that show the answer, so
        that the user cannot see the answer. isExisting is True if the
        question was already stored.
        """
        standards = await run_in_threadpool(self._standards_by_code)

        existing = await run_in_threadpool(
            self.controller.find_question_by_statement, message
        )
        if existing is not None:
            return self._public_question(existing, standards, True)

        standard_lines = "\n".join(
            f"{code}: {info['standardLearningObjectiveText']}"
            for code, info in standards.items()
        )
        # Replace the standards first, so that text in the user message
        # cannot add placeholders.
        prompt = user_question_prompt.replace(
            "{standards}", standard_lines
        ).replace("{user_question}", message)

        if not self.limiter.allow():
            raise RateLimitExceeded(self.limiter.retry_after())
        generated = await self._run_question_agent(
            prompt, UserPosedQuestionSchema
        )

        if not generated.is_math_question:
            raise NotAcademicQuestion()
        if not generated.answer.strip():
            raise QuestionValidationFailed("Generated question has no answer.")
        if generated.is_concept_question:
            # An answer that is only a number has a calculation. As a
            # concept question it would skip the answer check.
            if infer_answer_type(generated.answer) != "string":
                raise QuestionValidationFailed(
                    "Concept question has a numeric answer: "
                    f"{generated.answer!r}"
                )
            # There is no calculation, so there is nothing to parse.
            generated.new_symbolic_struct = ""
            generated.answer_type = "string"
            generated.accepted_answer_types = ["string"]
        standard = standards.get(generated.standard.strip())
        if standard is None:
            raise QuestionValidationFailed(
                f"Unknown standard code: {generated.standard!r}"
            )

        try:
            question_doc = await run_in_threadpool(
                self.controller.build_question_doc,
                generated,
                standard,
                QUESTION_GENERATION_MODEL,
            )
        except ValueError as error:
            raise QuestionValidationFailed(str(error)) from error

        if generated.is_concept_question:
            question_doc["answerVerificationStatus"] = "unchecked"
            question_doc["answerVerificationDetail"] = (
                "Concept question: there is no calculated answer to check"
            )
        # A wrong reference answer would make the tutor give wrong feedback.
        if question_doc["answerVerificationStatus"] == "fail":
            raise QuestionValidationFailed(
                question_doc["answerVerificationDetail"]
            )
        question_doc["user_generated"] = True
        question_doc["is_concept_question"] = generated.is_concept_question
        question_doc["userId"] = ObjectId(user_id)

        inserted = await run_in_threadpool(
            self.controller.insert_new_question, question_doc
        )
        return self._public_question(inserted, standards, False)
