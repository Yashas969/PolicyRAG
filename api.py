"""
FastAPI backend for PolicyRAG – Enterprise Policy Intelligence & Compliance Assistant.
Exposes REST API endpoints for the React web frontend while preserving the existing
RAG pipeline, RBAC enforcement, version resolution, and LLM integration.
"""

import logging
import os
from typing import Any, Dict, List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.llm_utils import call_llm_api_with_fallback, is_llm_available
from src.retriever_improved import (
    ACCESS_RULES,
    DEFAULT_USER_ROLE,
    get_vector_store,
    retrieve_and_answer,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Exactly 10 predefined suggested questions (no duplicates)
SUGGESTED_QUESTIONS: List[str] = [
    "What is the company's remote work policy?",
    "How many paid annual leave days are employees entitled to?",
    "What are the company's travel reimbursement limits?",
    "What are the password security requirements?",
    "What should an employee do in case of a security incident?",
    "What are the rules for accessing production systems?",
    "What is the company's data protection policy?",
    "What are the employee code of conduct requirements?",
    "What is the company's working hours policy?",
    "What are the latest changes in the company's policies?",
]


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, description="User policy question")
    user_role: str = Field(
        default=DEFAULT_USER_ROLE,
        description="RBAC role (public, employee, manager, engineering, security, admin)",
    )
    top_k: int = Field(default=3, ge=1, le=10, description="Number of policy chunks to retrieve")


class SourceItem(BaseModel):
    policy_id: str
    title: str
    department: str
    version: str
    status: str
    access_level: str
    similarity_score: float
    text_preview: str


class ChatResponse(BaseModel):
    answer: str
    sources: List[SourceItem]
    generation_method: str
    provider_info: Dict[str, Any]


app = FastAPI(
    title="PolicyRAG API",
    description="Enterprise Policy Intelligence & Compliance Assistant API",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _sanitize_provider_info(provider_info: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Return only safe, non-sensitive provider metadata for frontend display."""
    if not provider_info:
        return {}
    allowed_keys = {
        "used_provider",
        "used_model",
        "fallback_used",
        "latency_ms",
        "error",
        "reason",
    }
    return {k: v for k, v in provider_info.items() if k in allowed_keys}


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    """Check backend availability, vector index status, and LLM configuration."""
    try:
        vs = get_vector_store()
        index_vectors = int(vs.index.ntotal) if vs and vs.index is not None else 0
    except Exception as exc:
        logger.error(f"Health check vector store error: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Vector store unavailable.")

    return {
        "status": "ok",
        "index_vectors": index_vectors,
        "llm_configured": is_llm_available(),
        "available_roles": list(ACCESS_RULES.keys()),
    }


@app.get("/api/examples")
def get_examples() -> Dict[str, List[str]]:
    """Return the exact 10 predefined suggested questions."""
    return {"examples": SUGGESTED_QUESTIONS}


@app.post("/api/llm-verify")
def verify_llm() -> Dict[str, Any]:
    """Verify live LLM connectivity using the configured primary/fallback provider."""
    if not is_llm_available():
        return {
            "verified": False,
            "status": "not_configured",
            "message": "No LLM API key configured in environment.",
        }

    try:
        response, provider_info = call_llm_api_with_fallback(
            "Reply with OK.", max_tokens=16, temperature=0.0
        )
        safe_info = _sanitize_provider_info(provider_info)
        if response and response.strip():
            return {
                "verified": True,
                "status": "verified",
                "provider": safe_info.get("used_provider"),
                "model": safe_info.get("used_model"),
                "latency_ms": safe_info.get("latency_ms"),
                "fallback_used": safe_info.get("fallback_used", False),
            }
        return {
            "verified": False,
            "status": "failed",
            "message": safe_info.get("error") or "LLM returned an empty response.",
        }
    except Exception as exc:
        logger.error(f"LLM verification error: {exc}", exc_info=True)
        return {
            "verified": False,
            "status": "failed",
            "message": str(exc),
        }


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    """Execute the PolicyRAG retrieval and generation pipeline for a user question."""
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question must not be empty.")

    role = (request.user_role or DEFAULT_USER_ROLE).strip().lower()
    if role not in ACCESS_RULES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid user_role '{request.user_role}'. Valid roles: {', '.join(ACCESS_RULES.keys())}",
        )

    try:
        result = retrieve_and_answer(question, top_k=request.top_k, user_role=role)
        answer = (result.get("answer") or "").strip()
        if not answer:
            answer = "I don't have sufficient evidence in the company policies to answer that question."

        return ChatResponse(
            answer=answer,
            sources=[SourceItem(**src) for src in result.get("sources", [])],
            generation_method=result.get("generation_method", "unknown"),
            provider_info=_sanitize_provider_info(result.get("provider_info")),
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Error processing /api/chat request: {exc}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Failed to process policy query. Please check backend logs and try again.",
        )


# Serve built React frontend if available (must be mounted after /api routes)
FRONTEND_DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend", "dist")
if os.path.isdir(FRONTEND_DIST):
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("api:app", host="0.0.0.0", port=port, reload=False)
