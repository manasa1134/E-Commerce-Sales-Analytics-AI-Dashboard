from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import chatbot
from analytics import dashboard_payload, load_data

try:  # optional: lets a local .env file hold GEMINI_API_KEY
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="E-Commerce Sales Analytics API", version="2.0.0")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


def get_data():
    """Load the dataset or turn data problems into a readable 503."""
    try:
        return load_data()
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/", response_class=HTMLResponse)
def home():
    return (BASE_DIR / "static" / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health():
    return {"status": "ok", "gemini_enabled": chatbot.ai_enabled()}


@app.get("/api/dashboard")
def dashboard():
    return dashboard_payload(get_data())


class ChatTurn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=2000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)


@app.post("/api/chat")
def chat(body: ChatRequest):
    """Chatbot: Gemini when GEMINI_API_KEY is set, otherwise the built-in analyst."""
    question = body.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Please type a question.")
    history = [turn.model_dump() for turn in body.history]
    return chatbot.answer(get_data(), question, history)


class InsightRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


@app.post("/api/insights")
def insights(body: InsightRequest):
    """Kept for backward compatibility with the first version of the dashboard."""
    return chatbot.answer(get_data(), body.question.strip())
