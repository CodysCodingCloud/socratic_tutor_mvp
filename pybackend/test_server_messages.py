import asyncio
import base64
import json
import os
import random
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from openai.types.chat.parsed_chat_completion import (
    ParsedChatCompletion,
    ParsedChatCompletionMessage,
    ParsedChoice,
)
from openai.types.completion_usage import CompletionUsage
from rate_limiter import RateLimiter
from request_types import SendMessageRequest
from server import (
    MAX_TURNS,
    QUESTION_GENERATION_MODEL,
    ConversationClosed,
    Server,
    _next_answer_status,
)
from tutor_turn import TutorTurn


def _sample_question() -> dict:
    return {
        "_id": "q1",
        "grade": "7",
        "standardCode": "7.EE.B.4",
        "statement": "Solve for x: 2 * x + 3 = 11",
        "answer": "4",
        "answerVerificationStatus": "pass",
        "parsedSymbolicStruct": {
            "variables": [],
            "equations": [{"lhs": "2 * x + 3", "rhs": "11"}],
            "question": {"target": "x", "dependsOn": ["x"]},
        },
    }


def _make_completion(turn: TutorTurn) -> ParsedChatCompletion[TutorTurn]:
    return ParsedChatCompletion[TutorTurn](
        id="chatcmpl-1",
        choices=[
            ParsedChoice[TutorTurn](
                index=0,
                finish_reason="stop",
                message=ParsedChatCompletionMessage[TutorTurn](
                    role="assistant",
                    content=turn.response_text,
                    parsed=turn,
                ),
            )
        ],
        created=0,
        model="test-model",
        object="chat.completion",
        usage=CompletionUsage(
            prompt_tokens=10,
            completion_tokens=5,
            total_tokens=15,
        ),
    )


class _FakeController:
    def __init__(self, question: dict) -> None:
        self.question = question
        self.conversations: dict[tuple[str, str], dict] = {}
        self.images: dict[tuple[str, str], list[dict]] = {}

    def add_conversation(
        self, conversation_id: str, user_id: str, **fields
    ) -> None:
        self.conversations[(conversation_id, user_id)] = {
            "_id": conversation_id,
            "userId": user_id,
            "questionId": self.question["_id"],
            "chat_attempt_num": 0,
            "answer_attempt_num": 0,
            "hints_received": 0,
            "answer_status": "unanswered",
            "messages": [],
            "version": 0,
            **fields,
        }
        self.images[(conversation_id, user_id)] = []

    def get_conversation(self, conversation_id: str, user_id: str) -> dict | None:
        record = self.conversations.get((conversation_id, user_id))
        return dict(record) if record is not None else None

    def get_question_by_id(self, question_id: str) -> dict | None:
        if question_id == self.question["_id"]:
            return dict(self.question)
        return None

    def get_conversation_images(
        self, conversation_id: str, user_id: str
    ) -> list[dict]:
        return list(self.images.get((conversation_id, user_id), []))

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
        key = (conversation_id, user_id)
        record = self.conversations.get(key)
        if record is None or record["version"] != expected_version:
            return False

        record["messages"] = list(messages)
        record["chat_attempt_num"] = chat_attempt_num
        record["answer_attempt_num"] = answer_attempt_num
        record["hints_received"] = hints_received
        record["answer_status"] = answer_status
        record["version"] += 1
        if usage is not None:
            record["usage"] = usage
        if solved_correctly is not None:
            record["solved_correctly"] = solved_correctly
        if images:
            self.images[key].extend(images)
        return True

    def count_performance(self, user_id: str) -> dict:
        """Count the user's conversations with the same rules as the database."""
        records = [
            record
            for (_, owner_id), record in self.conversations.items()
            if owner_id == user_id
        ]
        solved_statuses = ("correct_unverified", "completed")
        tried = sum(1 for record in records if record["chat_attempt_num"] > 0)
        solved = sum(
            1
            for record in records
            if record.get("solved_correctly")
            or (
                "solved_correctly" not in record
                and record["answer_status"] in solved_statuses
            )
        )
        return {"problemsTried": tried, "solvedCorrectly": solved}

    def list_conversations(self, user_id: str) -> list[dict]:
        """List the user's conversations that have a message, as stored."""
        return [
            {
                "conversationId": conversation_id,
                "questionId": record["questionId"],
                "answer_status": record["answer_status"],
                "chat_attempt_num": record["chat_attempt_num"],
                "updatedAt": None,
            }
            for (conversation_id, owner_id), record in self.conversations.items()
            if owner_id == user_id and record["chat_attempt_num"] > 0
        ]


class _FakeBackend:
    def __init__(self, turns: list[TutorTurn]) -> None:
        self._turns = list(turns)
        self.calls: list[list[dict]] = []
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(parse=self._parse)
        )

    async def _parse(self, *, messages: list[dict], **_kwargs):
        self.calls.append(messages)
        turn = self._turns.pop(0)
        return _make_completion(turn)


def _turn(**overrides) -> TutorTurn:
    """Return a turn that changes no state, with the given fields replaced."""
    values = {
        "misconception": "",
        "answer_attempted": False,
        "correct": False,
        "ready_to_move_on": False,
        "response_text": "Reply.",
        "response_is_hint": False,
    }
    values.update(overrides)
    return TutorTurn(**values)


def _png(data: bytes) -> str:
    """Return one image as the data URL that a request accepts."""
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def _build_server(controller: _FakeController, backend: _FakeBackend) -> Server:
    with patch("server.TutorDataController", return_value=controller):
        srv = Server()
    srv._backend = backend  # type: ignore[assignment]
    srv.limiter = RateLimiter(requests_per_minute=100)
    return srv


class ServerMessageTests(unittest.TestCase):
    def test_first_turn_uses_plain_text_context_and_saves_only_chat(self) -> None:
        controller = _FakeController(_sample_question())
        controller.add_conversation("c1", "u1")
        backend = _FakeBackend(
            [
                TutorTurn(
                    misconception="",
                    answer_attempted=False,
                    correct=False,
                    ready_to_move_on=False,
                    response_text="Subtract 3 from both sides first.",
                    response_is_hint=True,
                )
            ]
        )
        srv = _build_server(controller, backend)

        result = asyncio.run(
            srv.send_message(
                "u1",
                SendMessageRequest(
                    conversationId="c1",
                    message="How do I start?",
                ),
            )
        )

        self.assertEqual(result["text"], "Subtract 3 from both sides first.")
        self.assertEqual(result["answerStatus"], "unanswered")
        self.assertEqual(result["answerAttemptNum"], 0)
        self.assertEqual(result["chatAttemptNum"], 1)
        self.assertEqual(result["hintsReceived"], 1)
        self.assertEqual(len(backend.calls), 1)
        sent = backend.calls[0]
        self.assertEqual([m["role"] for m in sent], ["system", "user"])

        user_prompt = sent[1]["content"]
        self.assertTrue(user_prompt.startswith("<turn_context>\n"))
        self.assertIn("Turn number: 1", user_prompt)
        self.assertIn("Hints given: 0 of 3", user_prompt)
        self.assertIn("Answer status: unanswered", user_prompt)
        self.assertIn("Problem statement: Solve for x: 2 * x + 3 = 11", user_prompt)
        self.assertIn("Equation: 2 * x + 3 = 11", user_prompt)
        self.assertTrue(user_prompt.endswith("</turn_context>\n\nHow do I start?"))
        self.assertNotIn('"user_input"', user_prompt)
        self.assertNotIn('"context"', user_prompt)

        stored = controller.get_conversation("c1", "u1")
        assert stored is not None
        self.assertEqual(
            stored["messages"],
            [
                {"role": "user", "content": "How do I start?"},
                {
                    "role": "assistant",
                    "content": "Subtract 3 from both sides first.",
                    "misconception": "",
                },
            ],
        )

    def test_multi_turn_sends_prior_messages_as_chat_turns(self) -> None:
        controller = _FakeController(_sample_question())
        controller.add_conversation("c1", "u1")
        backend = _FakeBackend(
            [
                TutorTurn(
                    misconception="",
                    answer_attempted=False,
                    correct=False,
                    ready_to_move_on=False,
                    response_text="What do you get when you subtract 3 from 11?",
                    response_is_hint=True,
                ),
                TutorTurn(
                    misconception="",
                    answer_attempted=True,
                    correct=False,
                    ready_to_move_on=False,
                    response_text="Check your division step.",
                    response_is_hint=False,
                ),
            ]
        )
        srv = _build_server(controller, backend)

        first_result = asyncio.run(
            srv.send_message(
                "u1",
                SendMessageRequest(conversationId="c1", message="Help please."),
            )
        )
        second_result = asyncio.run(
            srv.send_message(
                "u1",
                SendMessageRequest(conversationId="c1", message="Is x = 5?"),
            )
        )

        self.assertEqual(first_result["answerAttemptNum"], 0)
        self.assertEqual(second_result["answerAttemptNum"], 1)
        self.assertEqual(second_result["chatAttemptNum"], 2)
        self.assertEqual(second_result["answerStatus"], "incorrect")

        sent = backend.calls[1]
        self.assertEqual(
            [m["role"] for m in sent],
            ["system", "user", "assistant", "user"],
        )
        self.assertEqual(sent[1]["content"], "Help please.")
        self.assertEqual(
            sent[2]["content"],
            "What do you get when you subtract 3 from 11?",
        )
        self.assertNotIn("<turn_context>", sent[1]["content"])
        self.assertIn("Turn number: 2", sent[3]["content"])
        self.assertIn("Hints given: 1 of 3", sent[3]["content"])
        self.assertTrue(sent[3]["content"].endswith("</turn_context>\n\nIs x = 5?"))

    def test_images_stay_on_their_own_user_turns(self) -> None:
        controller = _FakeController(_sample_question())
        controller.add_conversation("c1", "u1")
        backend = _FakeBackend(
            [
                TutorTurn(
                    misconception="",
                    answer_attempted=False,
                    correct=False,
                    ready_to_move_on=False,
                    response_text="Good first step.",
                    response_is_hint=False,
                ),
                TutorTurn(
                    misconception="",
                    answer_attempted=False,
                    correct=False,
                    ready_to_move_on=False,
                    response_text="Keep going.",
                    response_is_hint=False,
                ),
                TutorTurn(
                    misconception="",
                    answer_attempted=True,
                    correct=True,
                    ready_to_move_on=True,
                    response_text="Nice work, x = 4 is correct.",
                    response_is_hint=False,
                ),
            ]
        )
        srv = _build_server(controller, backend)

        img1 = "data:image/png;base64," + base64.b64encode(b"img-one").decode("ascii")
        img3 = "data:image/png;base64," + base64.b64encode(b"img-three").decode("ascii")

        asyncio.run(
            srv.send_message(
                "u1",
                SendMessageRequest(
                    conversationId="c1",
                    message="My first step",
                    image=img1,
                ),
            )
        )
        asyncio.run(
            srv.send_message(
                "u1",
                SendMessageRequest(
                    conversationId="c1",
                    message="What next?",
                ),
            )
        )
        asyncio.run(
            srv.send_message(
                "u1",
                SendMessageRequest(
                    conversationId="c1",
                    message="Finished work",
                    image=img3,
                ),
            )
        )

        # Turn 2 had no image, so its latest user turn is plain text while turn 1 keeps img1.
        second_call = backend.calls[1]
        self.assertIsInstance(second_call[1]["content"], list)
        self.assertEqual(second_call[1]["content"][1]["image_url"]["url"], img1)
        self.assertIsInstance(second_call[3]["content"], str)

        # Turn 3 attaches img3 only to the third user turn, while turn 1 keeps only img1.
        third_call = backend.calls[2]
        self.assertEqual(len(third_call[1]["content"]), 2)
        self.assertEqual(third_call[1]["content"][1]["image_url"]["url"], img1)
        self.assertIsInstance(third_call[3]["content"], str)
        self.assertEqual(len(third_call[5]["content"]), 2)
        self.assertEqual(third_call[5]["content"][1]["image_url"]["url"], img3)

        fetched = srv.fetch_conversation("u1", "c1")
        self.assertEqual(fetched["answerStatus"], "completed")
        self.assertEqual(fetched["answerAttemptNum"], 1)
        self.assertEqual(fetched["chatAttemptNum"], 3)
        self.assertEqual(len(fetched["messages"]), 6)
        self.assertEqual(len(fetched["messages"][0]["images"]), 1)
        self.assertEqual(fetched["messages"][0]["images"][0]["dataUrl"], img1)
        self.assertEqual(fetched["messages"][2]["images"], [])
        self.assertEqual(len(fetched["messages"][4]["images"]), 1)
        self.assertEqual(fetched["messages"][4]["images"][0]["dataUrl"], img3)
        # The stored text is the student's own text. The server adds no marker.
        stored = controller.get_conversation("c1", "u1")
        assert stored is not None
        self.assertEqual(stored["messages"][0]["content"], "My first step")
        self.assertEqual(stored["messages"][4]["content"], "Finished work")

    def test_get_stats_counts_only_conversations_with_messages(self) -> None:
        controller = _FakeController(_sample_question())
        controller.add_conversation("c1", "u1")
        # This conversation gets no message, so it is not counted.
        controller.add_conversation("c2", "u1")
        backend = _FakeBackend(
            [
                TutorTurn(
                    misconception="",
                    answer_attempted=True,
                    correct=True,
                    ready_to_move_on=False,
                    response_text="Your answer is correct. How did you get it?",
                    response_is_hint=False,
                )
            ]
        )
        srv = _build_server(controller, backend)

        asyncio.run(
            srv.send_message(
                "u1",
                SendMessageRequest(conversationId="c1", message="Is x = 4?"),
            )
        )

        self.assertEqual(
            srv.get_stats("u1"),
            {
                "streak": {"current": 0, "longest": 0},
                "performance": {"problemsTried": 1, "solvedCorrectly": 1},
                "areasForImprovement": "",
            },
        )
        # The counts are for one user only.
        self.assertEqual(
            srv.get_stats("u2")["performance"],
            {"problemsTried": 0, "solvedCorrectly": 0},
        )

    def test_later_incorrect_turn_does_not_clear_solved_flag(self) -> None:
        controller = _FakeController(_sample_question())
        controller.add_conversation("c1", "u1")
        backend = _FakeBackend(
            [
                TutorTurn(
                    misconception="",
                    answer_attempted=True,
                    correct=True,
                    ready_to_move_on=False,
                    response_text="Your answer is correct. How did you get it?",
                    response_is_hint=False,
                ),
                TutorTurn(
                    misconception="Added 3 instead of subtracting 3.",
                    answer_attempted=True,
                    correct=False,
                    ready_to_move_on=False,
                    response_text="Check that step.",
                    response_is_hint=False,
                ),
            ]
        )
        srv = _build_server(controller, backend)

        asyncio.run(
            srv.send_message(
                "u1",
                SendMessageRequest(conversationId="c1", message="Is x = 4?"),
            )
        )
        asyncio.run(
            srv.send_message(
                "u1",
                SendMessageRequest(conversationId="c1", message="I added 3."),
            )
        )

        stored = controller.get_conversation("c1", "u1")
        assert stored is not None
        # The status is "incorrect", but the correct answer stays counted.
        self.assertEqual(stored["answer_status"], "incorrect")
        self.assertTrue(stored["solved_correctly"])
        self.assertEqual(
            stored["messages"][3]["misconception"],
            "Added 3 instead of subtracting 3.",
        )
        self.assertEqual(
            srv.get_stats("u1")["performance"],
            {"problemsTried": 1, "solvedCorrectly": 1},
        )

    def test_turn_limit_rejects_a_turn_and_calls_no_model(self) -> None:
        controller = _FakeController(_sample_question())
        controller.add_conversation("c1", "u1", chat_attempt_num=MAX_TURNS)
        backend = _FakeBackend([])
        srv = _build_server(controller, backend)

        with self.assertRaises(ConversationClosed) as caught:
            asyncio.run(
                srv.send_message(
                    "u1",
                    SendMessageRequest(conversationId="c1", message="Again?"),
                )
            )

        self.assertEqual(caught.exception.reason, "turn_limit_reached")
        self.assertEqual(backend.calls, [])
        stored = controller.get_conversation("c1", "u1")
        assert stored is not None
        self.assertEqual(stored["messages"], [])
        self.assertEqual(stored["chat_attempt_num"], MAX_TURNS)

    def test_last_allowed_turn_reports_the_limit(self) -> None:
        controller = _FakeController(_sample_question())
        controller.add_conversation(
            "c1", "u1", chat_attempt_num=MAX_TURNS - 1
        )
        backend = _FakeBackend([_turn()])
        srv = _build_server(controller, backend)

        result = asyncio.run(
            srv.send_message(
                "u1", SendMessageRequest(conversationId="c1", message="Step?")
            )
        )

        self.assertEqual(result["chatAttemptNum"], MAX_TURNS)
        # The tutor did not conclude, so the limit closes the conversation.
        self.assertEqual(result["answerStatus"], "unanswered")
        self.assertEqual(result["closedReason"], "turn_limit_reached")
        fetched = srv.fetch_conversation("u1", "c1")
        self.assertEqual(fetched["closedReason"], "turn_limit_reached")

    def test_completed_conversation_rejects_further_turns(self) -> None:
        controller = _FakeController(_sample_question())
        controller.add_conversation("c1", "u1")
        backend = _FakeBackend(
            [_turn(answer_attempted=True, correct=True, ready_to_move_on=True)]
        )
        srv = _build_server(controller, backend)

        first = asyncio.run(
            srv.send_message(
                "u1", SendMessageRequest(conversationId="c1", message="Is x = 4?")
            )
        )
        self.assertEqual(first["answerStatus"], "completed")
        self.assertEqual(first["closedReason"], "completed")

        with self.assertRaises(ConversationClosed) as caught:
            asyncio.run(
                srv.send_message(
                    "u1",
                    SendMessageRequest(conversationId="c1", message="I added 3."),
                )
            )

        self.assertEqual(caught.exception.reason, "completed")
        self.assertEqual(len(backend.calls), 1)
        stored = controller.get_conversation("c1", "u1")
        assert stored is not None
        self.assertEqual(len(stored["messages"]), 2)
        self.assertEqual(stored["answer_status"], "completed")
        fetched = srv.fetch_conversation("u1", "c1")
        self.assertEqual(fetched["answerStatus"], "completed")
        self.assertEqual(fetched["closedReason"], "completed")

    def test_next_answer_status_never_leaves_completed(self) -> None:
        turns = [
            _turn(),
            _turn(response_is_hint=True),
            _turn(answer_attempted=True),
            _turn(correct=True),
            _turn(ready_to_move_on=True),
        ]
        for turn in turns:
            self.assertEqual(_next_answer_status("completed", turn), "completed")

        # Transitions out of the other states are unchanged.
        self.assertEqual(_next_answer_status("unanswered", _turn()), "unanswered")
        self.assertEqual(
            _next_answer_status("unanswered", _turn(correct=True)),
            "correct_unverified",
        )
        self.assertEqual(
            _next_answer_status("correct_unverified", _turn(answer_attempted=True)),
            "incorrect",
        )
        self.assertEqual(
            _next_answer_status("incorrect", _turn(ready_to_move_on=True)),
            "completed",
        )

    def test_fetch_conversation_returns_every_message_and_image(self) -> None:
        controller = _FakeController(_sample_question())
        controller.add_conversation(
            "c1",
            "u1",
            chat_attempt_num=3,
            messages=[
                {"role": "user", "content": "My first step"},
                {"role": "assistant", "content": "Good first step."},
                {"role": "user", "content": ""},
                {"role": "assistant", "content": "Keep going."},
                {"role": "user", "content": "Is x = 4?"},
                {"role": "assistant", "content": "Nice work."},
            ],
        )
        # Each image is linked to its message by the message index only.
        # The second student message is an image without text.
        controller.images[("c1", "u1")] = [
            {"mimeType": "image/png", "data": b"img-one", "messageIndex": 0},
            {"mimeType": "image/jpeg", "data": b"img-two", "messageIndex": 2},
        ]
        srv = _build_server(controller, _FakeBackend([]))

        fetched = srv.fetch_conversation("u1", "c1")

        self.assertEqual(len(fetched["messages"]), 6)
        self.assertEqual(
            [message["sender"] for message in fetched["messages"]],
            ["student", "tutor"] * 3,
        )
        students = fetched["messages"][0::2]
        tutors = fetched["messages"][1::2]
        # Every student message carries a text and an image list. Tutor
        # messages carry a text only.
        for message in students:
            self.assertIn("images", message)
        for message in tutors:
            self.assertNotIn("images", message)
        self.assertEqual(students[1]["text"], "")
        self.assertEqual(students[2]["text"], "Is x = 4?")
        self.assertEqual(students[2]["images"], [])
        returned = [
            image for message in students for image in message["images"]
        ]
        self.assertEqual(
            returned,
            [
                {
                    "mimeType": "image/png",
                    "dataUrl": "data:image/png;base64,"
                    + base64.b64encode(b"img-one").decode("ascii"),
                },
                {
                    "mimeType": "image/jpeg",
                    "dataUrl": "data:image/jpeg;base64,"
                    + base64.b64encode(b"img-two").decode("ascii"),
                },
            ],
        )
        self.assertIsNone(fetched["closedReason"])
        self.assertEqual(fetched["chatAttemptNum"], 3)

    def test_image_only_message_sends_no_text_part(self) -> None:
        controller = _FakeController(_sample_question())
        controller.add_conversation("c1", "u1")
        backend = _FakeBackend([_turn(), _turn()])
        srv = _build_server(controller, backend)

        asyncio.run(
            srv.send_message(
                "u1",
                SendMessageRequest(
                    conversationId="c1", message="", image=_png(b"work")
                ),
            )
        )
        asyncio.run(
            srv.send_message(
                "u1", SendMessageRequest(conversationId="c1", message="What next?")
            )
        )

        # The stored message has no text. The server adds no marker.
        stored = controller.get_conversation("c1", "u1")
        assert stored is not None
        self.assertEqual(stored["messages"][0]["content"], "")
        # The current turn always has the context block before the image.
        self.assertEqual(backend.calls[0][1]["content"][0]["type"], "text")
        # In the history, the image-only message is one image part.
        first_user_message = backend.calls[1][1]["content"]
        self.assertEqual(len(first_user_message), 1)
        self.assertEqual(first_user_message[0]["type"], "image_url")

    def test_image_must_have_a_supported_type(self) -> None:
        for mime_type in ("image/png", "image/jpeg", "image/webp", "image/gif"):
            SendMessageRequest(
                conversationId="c1",
                message="look",
                image=f"data:{mime_type};base64,AAAA",
            )
        for mime_type in ("image/svg+xml", "text/html", "application/pdf"):
            with self.assertRaises(ValueError):
                SendMessageRequest(
                    conversationId="c1",
                    message="look",
                    image=f"data:{mime_type};base64,AAAA",
                )

    def test_list_conversations_returns_summaries(self) -> None:
        controller = _FakeController(_sample_question())
        controller.add_conversation("used", "u1")
        controller.add_conversation("empty", "u1")  # no message, so not listed
        controller.add_conversation("other", "u2")
        srv = _build_server(controller, _FakeBackend([_turn()]))
        asyncio.run(
            srv.send_message(
                "u1", SendMessageRequest(conversationId="used", message="Help.")
            )
        )

        self.assertEqual(
            srv.list_conversations("u1"),
            [
                {
                    "conversationId": "used",
                    "statement": "Solve for x: 2 * x + 3 = 11",
                    "grade": "7",
                    "standardCode": "7.EE.B.4",
                    "answerStatus": "unanswered",
                    "chatAttemptNum": 1,
                    "updatedAt": None,
                    "closedReason": None,
                }
            ],
        )
        self.assertEqual(srv.list_conversations("u2"), [])


def _random_standard(cc_data: list[dict]) -> dict:
    """Pick one random standard from the common_core_info grade documents.

    Returns the same keys that data/datagen.py sends to the model.
    """
    choices = [
        (grade_doc, domain, cluster, standard)
        for grade_doc in cc_data
        for domain in grade_doc.get("domains", [])
        for cluster in domain.get("clusters", [])
        for standard in cluster.get("standards", [])
    ]
    grade_doc, domain, cluster, standard = random.choice(choices)
    grade = str(grade_doc["gradeLevel"])
    # common_core_info stores codes as "CCSS.Math.Content.6.NS.C.7".
    # Questions use the short form "6.NS.C.7".
    standard_num = standard["standardCode"].split(".")[-1]
    return {
        "grade": grade,
        "domain": domain["domainId"],
        "domainName": domain.get("domainName"),
        "cluster": cluster["clusterId"],
        "clusterName": cluster.get("clusterName"),
        "standard_num": standard_num,
        "standardLearningObjectiveText": standard.get(
            "standardLearningObjectiveText"
        ),
        "standard": (
            f"{grade}.{domain['domainId']}.{cluster['clusterId']}.{standard_num}"
        ),
    }


def _print_json(title: str, value: dict) -> None:
    print(f"\n===== {title} =====")
    print(json.dumps(value, indent=2, default=str))


@unittest.skipUnless(
    os.getenv("RUN_LIVE_QUESTION_TEST"),
    "Calls the real question model and MongoDB. "
    "Set RUN_LIVE_QUESTION_TEST=1 to run it.",
)
class LiveQuestionGenerationTest(unittest.TestCase):
    def test_generate_new_question_is_stored_in_db(self) -> None:
        srv = Server()
        try:
            srv.controller.client.admin.command("ping")
        except Exception as error:
            self.skipTest(f"MongoDB is not reachable: {error}")

        standard = _random_standard(srv.get_common_core())
        _print_json("Selected standard", standard)

        # Keep the model output so it can be compared with the stored copy.
        captured = {}
        original_gen = srv._gen_new_question

        async def capture_gen(std: dict):
            captured["generated"] = await original_gen(std)
            return captured["generated"]

        with patch.object(srv, "_gen_new_question", capture_gen):
            inserted = asyncio.run(srv.generate_new_question(standard))

        # Remove the test question afterwards. Delete this line to keep it.
        self.addCleanup(
            srv.controller.cc_db["common_core_questions"].delete_one,
            {"id": inserted["id"]},
        )

        generated = captured["generated"].model_dump()
        _print_json("Generated question", generated)

        stored = srv.controller.get_question_by_id(inserted["_id"])
        self.assertIsNotNone(stored, "The question was not found in the db.")
        _print_json("Question found in db", stored)

        # The model output must be stored without changes.
        for key in ("statement", "answer", "new_symbolic_struct"):
            self.assertEqual(stored[key], generated[key], key)
        for answer_type in generated["accepted_answer_types"]:
            self.assertIn(answer_type, stored["accepted_answer_types"])

        # The standard information must match the selected standard.
        for key in ("grade", "domain", "cluster", "standard_num"):
            self.assertEqual(stored[key], standard[key], key)
        self.assertEqual(stored["standardCode"], standard["standard"])

        # Fields that the insert sets.
        self.assertEqual(stored["question_order"], 0)
        self.assertIsInstance(stored["question_sub_num_id"], int)
        self.assertEqual(stored["tag"], QUESTION_GENERATION_MODEL)
        self.assertIn(
            stored["answerVerificationStatus"], ("pass", "fail", "unchecked")
        )
        self.assertEqual(
            stored["id"],
            f"{stored['standardCode']}-{stored['answer_type']}-"
            f"{stored['question_sub_num_id']}-0",
        )
        print(
            f"\nVerification: {stored['answerVerificationStatus']} "
            f"({stored.get('answerVerificationDetail')})"
        )


if __name__ == "__main__":
    unittest.main()
