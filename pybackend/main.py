from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from agent import Agent
from request_types import LoginRequest, RegisterRequest, SendMessageRequest
from server import Server

app = FastAPI(title="Socratic Tutor Server")
app.add_middleware(
    CORSMiddleware,
    # So the browser won't reject requests by the vite dev server
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

server = Server()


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
    user = server.login(payload)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    return {"user": user, "token": "placeholder_token"}


@app.post("/register", status_code=201)
async def register(payload: RegisterRequest):
    user_id = server.register(payload)
    if user_id is None:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists",
        )

    return {"user": user_id}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
