from __future__ import annotations

from collections.abc import Awaitable
from typing import Any, TypeAlias

from openai import AsyncOpenAI, OpenAIError
from openai.types.chat import ChatCompletion
from openai.types.chat.completion_create_params import (
    CompletionCreateParamsNonStreaming,
)
from openai.types.completion_usage import CompletionUsage
from pydantic import ValidationError

Backend: TypeAlias = AsyncOpenAI
BackendError: TypeAlias = OpenAIError | ValidationError
BackendRequest: TypeAlias = CompletionCreateParamsNonStreaming
TokenUsage: TypeAlias = CompletionUsage

# SDK request body and request options stay separate.
BackendRequestOptions: TypeAlias = dict[str, Any]
BackendFuture: TypeAlias = Awaitable[ChatCompletion]
