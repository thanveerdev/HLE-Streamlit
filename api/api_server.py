#!/usr/bin/env python3
"""
FastAPI server for serving HLE questions from persistent SQLite DB.
"""

from fastapi import FastAPI, HTTPException, Query, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List, Dict
import uvicorn
from core.database_manager import DatabaseManager
import random
import os
import time

try:
    import redis
except Exception:
    redis = None

app = FastAPI(title="HLE Quiz API", version="1.0")

# CORS for local Streamlit
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

db = DatabaseManager()

# Optional Redis client for rate limit and served-id tracking
REDIS_URL = os.environ.get("REDIS_URL")
redis_client = None
if REDIS_URL and redis is not None:
    try:
        redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=True)
        # quick ping
        redis_client.ping()
    except Exception:
        redis_client = None

class Question(BaseModel):
    id: str
    question: str
    answer: str
    subject: str
    raw_subject: Optional[str] = None
    difficulty: Optional[str] = None
    explanation: Optional[str] = None
    question_type: Optional[str] = None
    image: Optional[str] = None

class Stats(BaseModel):
    total_questions: int
    subjects: List[str]
    difficulties: List[str]
    question_types: List[str]

class AdaptiveRequest(BaseModel):
    session_id: str
    subject: Optional[str] = None
    difficulty: Optional[str] = None
    question_type: Optional[str] = None
    # Difficulty steering for next question
    difficulty_bin: Optional[str] = None  # one of: easy, medium, hard
    # server can ignore this and compute from score; included for flexibility
    answered_correctly: Optional[bool] = None

class AdaptiveQuestion(BaseModel):
    question: Question
    served_count: int

def _require_api_key(x_api_key: Optional[str]):
    required = os.environ.get("HLE_API_KEY")
    if not required:
        return True  # auth disabled
    if not x_api_key or x_api_key != required:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return True

def _rate_limit_ok(identifier: str, max_per_minute: int = 120) -> bool:
    if not redis_client:
        return True
    now_minute = int(time.time() // 60)
    key = f"rate:{identifier}:{now_minute}"
    try:
        new_count = redis_client.incr(key)
        if new_count == 1:
            redis_client.expire(key, 120)
        return new_count <= max_per_minute
    except Exception:
        return True

@app.get("/health")
def health(request: Request, x_api_key: Optional[str] = Header(default=None)):
    # health is open
    return {"status": "ok", "redis": bool(redis_client)}

@app.get("/stats", response_model=Stats)
def get_stats(x_api_key: Optional[str] = Header(default=None)):
    _require_api_key(x_api_key)
    s = db.get_stats()
    return {
        "total_questions": s.get("total_questions", 0),
        "subjects": s.get("subjects", []),
        "difficulties": s.get("difficulties", []),
        "question_types": s.get("question_types", []),
    }

@app.get("/subjects", response_model=List[str])
def get_subjects(x_api_key: Optional[str] = Header(default=None)):
    _require_api_key(x_api_key)
    return db.get_subjects()

@app.get("/difficulties", response_model=List[str])
def get_difficulties(x_api_key: Optional[str] = Header(default=None)):
    _require_api_key(x_api_key)
    return db.get_difficulties()

@app.get("/question_types", response_model=List[str])
def get_question_types(x_api_key: Optional[str] = Header(default=None)):
    _require_api_key(x_api_key)
    return db.get_question_types()

@app.get("/question", response_model=Question)
def get_question(subject: Optional[str] = Query(None),
                 difficulty: Optional[str] = Query(None),
                 question_type: Optional[str] = Query(None),
                 x_api_key: Optional[str] = Header(default=None)):
    _require_api_key(x_api_key)
    # Request a single random question from DB
    questions = db.get_random_questions(
        num_questions=1,
        subject=subject,
        difficulty=difficulty,
        question_type=question_type,
    )
    if not questions:
        raise HTTPException(status_code=404, detail="No question found with given filters")
    q = questions[0]
    return Question(**q)

@app.post("/adaptive/next", response_model=AdaptiveQuestion)
def get_adaptive_next(req: AdaptiveRequest, x_api_key: Optional[str] = Header(default=None)):
    _require_api_key(x_api_key)
    # Simple per-minute rate limit per session
    identifier = f"session:{req.session_id}"
    if not _rate_limit_ok(identifier):
        raise HTTPException(status_code=429, detail="Rate limit exceeded")

    exclude_ids: List[str] = []
    served_key = None
    served_count = 0

    # Track served IDs in Redis if available; fallback to none
    if redis_client:
        served_key = f"served:{req.session_id}"
        try:
            exclude_ids = list(redis_client.smembers(served_key))
            served_count = len(exclude_ids)
        except Exception:
            exclude_ids = []

    # Map answered correctness into difficulty steering if provided
    target_bin = req.difficulty_bin
    if target_bin is None and req.answered_correctly is not None:
        target_bin = "hard" if req.answered_correctly else "easy"

    q = db.get_adaptive_question(
        exclude_ids=exclude_ids or None,
        subject=req.subject,
        difficulty=req.difficulty,
        question_type=req.question_type,
        difficulty_bin=target_bin,
    )
    if not q:
        # Fallback: ignore difficulty bin
        q = db.get_adaptive_question(
            exclude_ids=exclude_ids or None,
            subject=req.subject,
            difficulty=req.difficulty,
            question_type=req.question_type,
            difficulty_bin=None,
        )

    if not q:
        raise HTTPException(status_code=404, detail="No question available")

    # Update served set
    if redis_client and served_key:
        try:
            redis_client.sadd(served_key, q["id"])
            # expire session after a day
            redis_client.expire(served_key, 86400)
            served_count = redis_client.scard(served_key)
        except Exception:
            pass

    return AdaptiveQuestion(question=Question(**q), served_count=served_count)

if __name__ == "__main__":
    uvicorn.run("api_server:app", host="0.0.0.0", port=8000, reload=False)
