from pydantic import BaseModel
from typing import Annotated, List, Union, Optional, Any

from pydantic import AfterValidator, BaseModel, EmailStr, Field, field_validator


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


class CreateConversationRequest(BaseModel):
    questionId: str


class SendMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8192)
    conversationId: str = Field(min_length=1, max_length=64)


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
    grade_level: str = Field(min_length=1, max_length=1)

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
