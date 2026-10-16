"""A simple non-streaming agent using OpenAI SDK messages."""

from __future__ import annotations

import asyncio
import copy
from collections.abc import Coroutine, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Generic, Literal, TypeAlias, TypeVar, cast

from openai.types.chat import ChatCompletion
from openai.types.chat.chat_completion import Choice

from .backend import (
    Backend,
    BackendError,
    BackendFuture,
    BackendRequest,
    BackendRequestOptions,
    TokenUsage,
)
from .message import (
    AssistantMessage,
    Message,
    ToolCall,
    ToolCallKind,
    ToolDefinition,
    ToolResult,
)

__all__ = [
    "Agent",
    "AgentOptions",
    "AssistantMessage",
    "Backend",
    "BackendError",
    "BackendFuture",
    "BackendRequest",
    "BackendRequestOptions",
    "Message",
    "StepEvent",
    "StepEventError",
    "StepEventFinished",
    "StepEventToolCalls",
    "TokenUsage",
    "ToolCall",
    "ToolCallKind",
    "ToolDefinition",
    "ToolResult",
]

# SDK request options; the agent supplies its transcript and tools.
AgentOptions: TypeAlias = dict[str, Any]


@dataclass(frozen=True)
class StepEventFinished:
    kind: Literal["finished"] = "finished"


@dataclass(frozen=True)
class StepEventToolCalls:
    kind: Literal["toolCalls"] = "toolCalls"


@dataclass(frozen=True)
class StepEventError:
    error: BackendError
    kind: Literal["error"] = "error"


StepEvent: TypeAlias = StepEventFinished | StepEventToolCalls | StepEventError


@dataclass
class _WaitingResponseState:
    response: BackendFuture
    task: asyncio.Task[ChatCompletion] | None = None
    kind: Literal["waiting"] = "waiting"


ResponseState: TypeAlias = _WaitingResponseState

B = TypeVar("B", bound=Backend)


class Agent(Generic[B]):
    """
    Owns the transcript and one pending backend response.
    Messages are stored in order, with tool results following their assistant calls.
    """

    def __init__(self, backend: B, options: AgentOptions) -> None:
        self._backend: B = backend
        self._options: AgentOptions = options

        self._messages: list[Message] = []
        self._pending_response: ResponseState | None = None

        self._token_usage: TokenUsage = TokenUsage(
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
        )

        self._version: int = 0

    @classmethod
    def with_messages(
        cls,
        backend: B,
        options: AgentOptions,
        messages: Iterable[Message],
    ) -> Agent[B]:
        agent: Agent[B] = cls(backend, options)
        agent._messages = list(messages)

        return agent

    def messages(self) -> list[Message]:
        return list(self._messages)

    def version(self) -> int:
        return self._version

    def has_active_request(self) -> bool:
        return self._pending_response is not None

    def usage(self) -> TokenUsage:
        return copy.deepcopy(self._token_usage)

    def _uncommitted_tool_calls(self) -> tuple[list[ToolCall], int] | None:
        """Return the pending assistant's calls and the number already resolved."""
        completed = 0

        for message in reversed(self._messages):
            if message["role"] == "tool":
                completed += 1
                continue

            if message["role"] == "assistant":
                calls: list[ToolCall] = list(message.get("tool_calls") or [])

                if completed < len(calls):
                    return calls, completed

            return None

        return None

    def cancel_response(self) -> bool:
        """Cancel the response; return whether an active request was cancelled."""
        response: ResponseState | None = self._pending_response
        if response is None:
            return False

        self._pending_response = None

        if response.task is not None:
            response.task.cancel()

        return True

    def start_turn(self, user_content: str) -> None:
        """Append a user message while no request is active."""
        if self.has_active_request():
            raise RuntimeError("Cannot append a user message during an active request.")

        self._messages.append({"role": "user", "content": user_content})
        self._version += 1

    # Not needed yet
    def append_tool_result(self, _result: ToolResult) -> None:
        """Append the next call's result in call order."""
        # TODO: Get calls and completed count from _uncommitted_tool_calls, require
        # a pending call, check tool_call_id, append the result, and update version.
        raise NotImplementedError("Agent.append_tool_result is not implemented.")

    # Not needed yet
    def resolve_remaining_tool_calls(self, _result: str) -> None:
        """Supply the same result text for every remaining call, in order."""
        # TODO: Require _uncommitted_tool_calls, collect IDs from calls[completed:],
        # and resolve each through append_tool_result.
        raise NotImplementedError(
            "Agent.resolve_remaining_tool_calls is not implemented."
        )

    def submit_assistant_msg(self, assistant_msg: AssistantMessage) -> StepEvent:
        """Submit a finalized assistant response while idle."""
        if self.has_active_request():
            raise RuntimeError(
                "Cannot append an assistant message during an active request."
            )

        self._messages.append(assistant_msg)
        self._version += 1

        return StepEventFinished()

    async def step(self, tools: Sequence[ToolDefinition]) -> StepEvent:
        """Run a backend step to its terminal event."""
        self.start_step(tools)
        event: StepEvent | None = await self.poll_step()

        assert event is not None

        return event

    def start_step(self, tools: Sequence[ToolDefinition]) -> None:
        """Start one response while idle."""
        if self.has_active_request():
            raise RuntimeError("A request is already active.")

        loop: asyncio.AbstractEventLoop = asyncio.get_running_loop()
        options: AgentOptions = dict(self._options)

        if tools:
            options["tools"] = list(tools)

        response: Coroutine[Any, Any, ChatCompletion] = (
            self._backend.chat.completions.create(
                messages=self.messages(), stream=False, **options
            )
        )
        self._pending_response = _WaitingResponseState(
            response=response, task=loop.create_task(response)
        )

    async def poll_step(self) -> StepEvent | None:
        """Await the complete response; return None when no request is active."""
        pending: ResponseState | None = self._pending_response
        if pending is None:
            return None

        assert pending.task is not None

        try:
            response: ChatCompletion = await pending.task
        except BackendError as error:
            return StepEventError(error)
        finally:
            if self._pending_response is pending:
                self._pending_response = None

        if response.usage is not None:
            self._token_usage = response.usage

        if not response.choices:
            return StepEventError(BackendError("Response contained no choices."))

        choice: Choice = response.choices[0]

        if choice.finish_reason not in ("stop", "tool_calls"):
            return StepEventError(
                BackendError(
                    f"Response did not finish successfully: {choice.finish_reason}."
                )
            )

        assistant: AssistantMessage = cast(
            AssistantMessage,
            choice.message.model_dump(
                exclude_none=True,
                include={"role", "content", "refusal", "tool_calls"},
            ),
        )

        return self.submit_assistant_msg(assistant)
