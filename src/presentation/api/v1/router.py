from fastapi import APIRouter

from src.presentation.api.v1.endpoints import auth, assistant, chat, documents, health, retrieval
from src.presentation.api.v1.endpoints.evaluation import router as evaluation_router
from src.presentation.api.v1.endpoints.observability import router as observability_router

router = APIRouter()

# Phase 1 routes
router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
router.include_router(health.router, prefix="", tags=["System Diagnostics"])

# Phase 2 routes
router.include_router(documents.router, prefix="", tags=["Document Ingestion"])

# Phase 3 routes
router.include_router(retrieval.router, prefix="", tags=["Retrieval Engine"])

# Phase 4 routes
router.include_router(chat.router, prefix="", tags=["Conversation & RAG"])

# Phase 5 routes
router.include_router(assistant.router, prefix="", tags=["Reasoning Agent"])

# Phase 7 routes
router.include_router(evaluation_router, prefix="", tags=["Evaluation & Observability"])
router.include_router(observability_router, prefix="", tags=["Evaluation & Observability"])
