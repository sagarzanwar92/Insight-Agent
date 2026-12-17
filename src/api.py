from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from src.agent.agent import run_agent


app = FastAPI(title="InsightAgent API", version="0.1.0")


class ChatRequest(BaseModel):
    conversation_id: str
    message: str


class ChatResponse(BaseModel):
    conversation_id: str
    answer: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    try:
        answer = run_agent(request.conversation_id, request.message)
        return ChatResponse(conversation_id=request.conversation_id, answer=answer)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
