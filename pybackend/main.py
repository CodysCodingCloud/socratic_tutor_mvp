import math
import logging
import os

logger = logging.getLogger(__name__)

from fastapi import Depends, FastAPI, Header, HTTPException, Path
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pymongo.errors import PyMongoError
from request_types import (
    CreateConversationRequest,
    LoginRequest,
    RegisterRequest,
    SendMessageRequest,
    QuestionPayload,
    UserQuestionRequest,
)
from server import (
    AccountIncomplete,
    AgentFailure,
    ConversationBusy,
    ConversationClosed,
    ConversationNotFound,
    MessageSaveFailed,
    NotAcademicQuestion,
    QuestionNotFound,
    QuestionValidationFailed,
    RateLimitExceeded,
    RegistrationFailed,
    Server,
)

app = FastAPI(title="Socratic Tutor Server")

# Frontend origins that the browser can send requests from.
# Set ALLOWED_ORIGINS as a comma-separated list in production,
# e.g. "https://yourdomain.com,https://www.yourdomain.com".
# The default allows the local Vite dev server.
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

server = Server()


def get_user_id(authorization: str | None = Header(default=None)) -> str:
    """Resolve the bearer token to a user id."""
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing bearer token")

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="Invalid bearer token")

    user_id = server.resolve_session(token)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    return user_id


@app.post("/conversations", status_code=201)
def create_conversation(
    payload: CreateConversationRequest,
    user_id: str = Depends(get_user_id),
):
    try:
        conversation_id = server.create_conversation(
            user_id, payload.questionId)
    except QuestionNotFound:
        raise HTTPException(status_code=404, detail="Question not found")
    return {"conversationId": conversation_id}


@app.get("/conversations")
def list_conversations(user_id: str = Depends(get_user_id)):
    try:
        return {"conversations": server.list_conversations(user_id)}
    except PyMongoError:
        raise HTTPException(status_code=500, detail="Database operation failed")


@app.get("/fetch_conversation/{conversation_id}")
def fetch_conversation(
    conversation_id: str = Path(min_length=1, max_length=64),
    user_id: str = Depends(get_user_id),
):
    try:
        return server.fetch_conversation(user_id, conversation_id)
    except ConversationNotFound:
        raise HTTPException(status_code=404, detail="Conversation not found")
    except QuestionNotFound:
        raise HTTPException(status_code=404, detail="Question not found")
    except PyMongoError:
        raise HTTPException(status_code=500, detail="Database operation failed")


@app.post("/send_message")
async def send_message(
    payload: SendMessageRequest,
    user_id: str = Depends(get_user_id),
):
    try:
        return await server.send_message(user_id, payload)
    except ConversationNotFound:
        raise HTTPException(status_code=404, detail="Conversation not found")
    except QuestionNotFound:
        raise HTTPException(status_code=404, detail="Question not found")
    except ConversationBusy:
        raise HTTPException(
            status_code=409,
            detail="A turn for this conversation is already in progress",
        )
    except ConversationClosed:
        raise HTTPException(
            status_code=409,
            detail="This conversation accepts no more turns",
        )
    except RateLimitExceeded as error:
        retry_after = max(1, math.ceil(error.retry_after))
        raise HTTPException(
            status_code=429,
            detail="The backend is busy. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )
    except AgentFailure as error:
        logger.exception("Tutor backend failed: %s", error)
        raise HTTPException(status_code=502, detail="The backend could not respond")
    except MessageSaveFailed:
        raise HTTPException(status_code=500, detail="Could not save the conversation")
    except PyMongoError:
        raise HTTPException(status_code=500, detail="Database operation failed")


@app.post("/login")
def login(payload: LoginRequest):
    try:
        user = server.login(payload)
    except AccountIncomplete:
        raise HTTPException(
            status_code=500, detail="Account data is incomplete")

    if user is None:
        raise HTTPException(
            status_code=401, detail="Invalid email or password")

    return user


@app.post("/register", status_code=201)
def register(payload: RegisterRequest):
    try:
        user = server.register(payload)
    except RegistrationFailed:
        logger.exception("Registration failed")
        raise HTTPException(
            status_code=500, detail="Could not create the account")

    if user is None:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists",
        )

    return user


@app.get("/stats")
def get_stats(user_id: str = Depends(get_user_id)):
    try:
        return server.get_stats(user_id)
    except PyMongoError:
        raise HTTPException(status_code=500, detail="Database operation failed")


@app.get("/common_core", status_code=201)
async def get_common_core():
    try:
        data = await run_in_threadpool(server.get_common_core)
    except Exception:
        logger.exception("Could not read the common core data")
        raise HTTPException(
            status_code=500, detail="common core data could not be retrieved")
    return data


@app.post("/get_question_data", status_code=201)
async def get_question(payload:QuestionPayload):
    try:
        data = await run_in_threadpool(server.get_question, payload)
    except Exception:
        logger.exception("Could not read question data for %s", payload)
        raise HTTPException(
            status_code=500, detail="common core data could not be retrieved")
    return data


@app.post("/user_question", status_code=201)
async def user_question(
    payload: UserQuestionRequest,
    user_id: str = Depends(get_user_id),
):
    """Store a math question from the user. The answer is not returned."""
    try:
        return await server.user_posed_academic_question(
            user_id, payload.message
        )
    except NotAcademicQuestion:
        raise HTTPException(
            status_code=422,
            detail="The message is not a math question",
        )
    except QuestionValidationFailed as error:
        logger.warning("User question failed validation: %s", error)
        raise HTTPException(
            status_code=422,
            detail="The question could not be validated",
        )
    except RateLimitExceeded as error:
        retry_after = max(1, math.ceil(error.retry_after))
        raise HTTPException(
            status_code=429,
            detail="The backend is busy. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )
    except AgentFailure as error:
        logger.exception("Question backend failed: %s", error)
        raise HTTPException(status_code=502, detail="The backend could not respond")
    except (PyMongoError, RuntimeError):
        logger.exception("Could not store the user question")
        raise HTTPException(status_code=500, detail="Could not store the question")


# @app.post("/get_random_question_for_user", status_code=201)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
