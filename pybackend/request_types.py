from pydantic import BaseModel, EmailStr

class SendMessageRequest(BaseModel):
    message: str
    conversationId: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RegisterRequest(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    password: str
    grade_level: int

