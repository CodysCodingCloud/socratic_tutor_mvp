from __future__ import annotations

from typing import Literal, TypeAlias

from openai.types.chat import (
    ChatCompletionAssistantMessageParam,
    ChatCompletionMessageParam,
    ChatCompletionMessageToolCallUnionParam,
    ChatCompletionToolMessageParam,
    ChatCompletionToolParam,
)

AssistantMessage: TypeAlias = ChatCompletionAssistantMessageParam
Message: TypeAlias = ChatCompletionMessageParam
ToolCall: TypeAlias = ChatCompletionMessageToolCallUnionParam
ToolDefinition: TypeAlias = ChatCompletionToolParam
ToolResult: TypeAlias = ChatCompletionToolMessageParam

ToolCallKind: TypeAlias = Literal["function", "custom"]
