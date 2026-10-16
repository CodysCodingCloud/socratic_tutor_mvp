from fastapi import FastAPI
from pydantic import BaseModel, EmailStr

app = FastAPI(title="Backend API Skeleton")


# --- Request / Response Models ---

class SendMessageRequest(BaseModel):
    message: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RegisterRequest(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    password: str
    grade_level: str | int


# --- Routes ---

@app.post("/send_message")
async def send_message(payload: SendMessageRequest):
    # TODO: Implement message handling logic
    return {"status": "success", "received_message": payload.message}


@app.get("/fetch_response")
async def fetch_response():
    # TODO: Implement response fetching logic
    return {"status": "success", "response": "Placeholder response"}


@app.post("/login")
async def login(payload: LoginRequest):
    # TODO: Implement authentication logic
    return {"status": "success", "email": payload.email, "token": "placeholder_token"}


@app.post("/register")
async def register(payload: RegisterRequest):
    # TODO: Implement user registration logic
    return {
        "status": "success",
        "user": {
            "first_name": payload.first_name,
            "last_name": payload.last_name,
            "email": payload.email,
            "grade_level": payload.grade_level,
        },
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
