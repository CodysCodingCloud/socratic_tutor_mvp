from __future__ import annotations

from collections.abc import Iterable
from typing import Literal, TypeAlias

from openai.types.chat import (
    ChatCompletionAssistantMessageParam,
    ChatCompletionContentPartParam,
    ChatCompletionMessageParam,
    ChatCompletionMessageToolCallUnionParam,
    ChatCompletionToolMessageParam,
    ChatCompletionToolParam,
)

AssistantMessage: TypeAlias = ChatCompletionAssistantMessageParam
Message: TypeAlias = ChatCompletionMessageParam
UserContent: TypeAlias = str | Iterable[ChatCompletionContentPartParam]
ToolCall: TypeAlias = ChatCompletionMessageToolCallUnionParam
ToolDefinition: TypeAlias = ChatCompletionToolParam
ToolResult: TypeAlias = ChatCompletionToolMessageParam

ToolCallKind: TypeAlias = Literal["function", "custom"]
