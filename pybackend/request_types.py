import base64
import binascii
import re
from typing import Annotated, List, Union, Optional, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)


PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_BYTES = 72  # bcrypt limit


def _check_password(value: str) -> str:
    if len(value) < PASSWORD_MIN_LENGTH:
        raise ValueError(
            f"Password must be at least {PASSWORD_MIN_LENGTH} characters"
        )
    if len(value.encode("utf-8")) > PASSWORD_MAX_BYTES:
        raise ValueError(
            f"Password must be at most {PASSWORD_MAX_BYTES} bytes"
        )
    return value


Password = Annotated[str, AfterValidator(_check_password)]

IMAGE_MAX_BYTES = 5 * 1024 * 1024
IMAGE_MAX_LENGTH = 8_000_000
# The image types that a request can carry.
IMAGE_MIME_TYPES = ("image/png", "image/jpeg", "image/webp", "image/gif")

_IMAGE_DATA_URL = re.compile(
    r"^data:([A-Za-z0-9.+-]+/[A-Za-z0-9.+-]+);base64,([A-Za-z0-9+/]+={0,2})$"
)


def decode_image_data_url(value: str) -> tuple[str, bytes]:
    """Return the MIME type and bytes of a base64 data URL."""
    match = _IMAGE_DATA_URL.fullmatch(value)
    if match is None:
        raise ValueError("Image must be a base64 data URL")

    mime_type = match.group(1)
    if mime_type not in IMAGE_MIME_TYPES:
        raise ValueError("Image must be a PNG, JPEG, WebP, or GIF file")
    try:
        data = base64.b64decode(match.group(2), validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError("Image data is not valid base64") from error

    if len(data) > IMAGE_MAX_BYTES:
        raise ValueError(
            f"Image must be at most {IMAGE_MAX_BYTES // (1024 * 1024)} MB"
        )

    return mime_type, data


class CreateConversationRequest(BaseModel):
    questionId: str


class SendMessageRequest(BaseModel):
    message: str = Field(default="", max_length=8192)
    conversationId: str = Field(min_length=1, max_length=64)
    image: Optional[str] = Field(default=None, max_length=IMAGE_MAX_LENGTH)

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        return value.strip()

    @field_validator("image")
    @classmethod
    def check_image(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            decode_image_data_url(value)
        return value

    @model_validator(mode="after")
    def require_text_or_image(self):
        if not self.message and self.image is None:
            raise ValueError("Provide a message or an image")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: Password

    @field_validator("email")
    @classmethod
    def lower_email(cls, value: str) -> str:
        return value.lower()


class RegisterRequest(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: Password
    grade_level: int = Field(ge=0, le=12)

    @field_validator("email")
    @classmethod
    def lower_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("first_name", "last_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name cannot be blank")
        return value


class QuestionPayload(BaseModel):
    # Grade is required (no default value provided)
    grade: Union[str, List[str]]

    # Optional fields that default to None
    domain: Optional[Union[str, List[str]]] = None
    cluster: Optional[Union[str, List[str]]] = None
    standard_num: Optional[Union[str, List[str]]] = None
    question_sub_num_id: Optional[Union[int, List[int]]] = None
    question_order: Optional[Union[int, List[int]]] = None
    answer_type: Optional[Union[str, List[str]]] = None
    standardCode: Optional[Union[str, List[str]]] = None

    # Boolean flag defaulting to False
    get_follow_up: bool = False


class UserQuestionRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8192)

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message cannot be blank")
        return value
