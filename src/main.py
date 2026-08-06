import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from src.core.config import settings
from src.core.exceptions import register_exception_handlers
from src.core.logging import setup_logging
from src.core.middleware import RequestCorrelationMiddleware, RequestLoggingMiddleware
from src.infrastructure.database import db
from src.infrastructure.qdrant import qdrant_repo
from src.infrastructure.neo4j_client import neo4j_client
from src.presentation.api.router import router as api_router
from src.presentation.api.v1.endpoints.auth import router as auth_router
from src.presentation.api.v1.endpoints.documents import router as documents_router
from src.presentation.api.v1.endpoints.health import router as health_router
from src.presentation.api.v1.endpoints.retrieval import router as retrieval_router
from src.presentation.api.v1.endpoints.chat import router as chat_router
from src.presentation.api.v1.endpoints.assistant import router as assistant_router
from src.presentation.api.v1.endpoints.graph import router as graph_router
from src.presentation.api.v1.endpoints.observability import router as observability_router

logger = logging.getLogger("chronos.main")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application startup / shutdown lifecycle.

    Phase 2: SQLAlchemy async engine creates database tables.
    Phase 3: Qdrant repository connects and validates the vector collection.
    Phase 6: Neo4j Knowledge Graph connection initialized with graceful degradation.
    """
    setup_logging(debug_mode=settings.DEBUG)
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}...")

    # Phase 2 — relational database
    await db.initialize()
    logger.info("SQLite database initialized.")

    # Phase 3 — vector store
    try:
        await qdrant_repo.initialize()
        logger.info("Qdrant vector store initialized.")
    except Exception as e:
        logger.warning(
            f"Qdrant initialization failed (service may not be running): {e}. "
            "Search endpoints will be degraded until Qdrant is reachable."
        )

    # Phase 6 — Neo4j Knowledge Graph
    try:
        await neo4j_client.initialize()
        logger.info("Neo4j Knowledge Graph client initialized.")
    except Exception as e:
        logger.warning(
            f"Neo4j initialization failed (service may not be running): {e}. "
            "Graph endpoints will be degraded until Neo4j is reachable."
        )

    yield  # Application accepts requests

    logger.info("Shutting down — releasing resources...")
    await db.close()
    await qdrant_repo.close()
    try:
        await neo4j_client.close()
    except Exception:
        pass
    logger.info(f"{settings.APP_NAME} shut down cleanly.")


def create_app() -> FastAPI:
    """
    Application Factory — builds and configures the FastAPI instance.
    """
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Chronos AI — Enterprise Knowledge Operating System.\n\n"
            "**Phase 1**: JWT Authentication, Health monitoring.\n"
            "**Phase 2**: Document ingestion pipeline (PDF, DOCX, TXT, Markdown).\n"
            "**Phase 3**: Hybrid retrieval engine (BGE dense + BM25 + cross-encoder reranking).\n"
            "**Phase 4**: RAG pipeline with Llama 3.1 via vLLM.\n"
            "**Phase 5**: LangGraph agentic reasoning workflow.\n"
            "**Phase 6**: Neo4j Knowledge Graph with entity extraction and graph-augmented retrieval.\n"
            "**Phase 7**: Prometheus metrics, Grafana dashboards, RAGAS/DeepEval evaluation, MLflow experiment tracking."
        ),
        debug=settings.DEBUG,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # ── Middleware ────────────────────────────────────────────────────────────
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(RequestCorrelationMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Exception Handlers ────────────────────────────────────────────────────
    register_exception_handlers(app)

    # ── Routers ───────────────────────────────────────────────────────────────
    app.include_router(api_router, prefix="/api")
    app.include_router(health_router, prefix="")
    app.include_router(auth_router, prefix="")
    app.include_router(documents_router, prefix="")
    app.include_router(retrieval_router, prefix="")
    app.include_router(chat_router, prefix="")
    app.include_router(assistant_router, prefix="")
    app.include_router(graph_router, prefix="")
    app.include_router(observability_router, prefix="")

    # ── Root redirect → Swagger UI ────────────────────────────────────────────
    @app.get("/", include_in_schema=False)
    async def root_redirect() -> RedirectResponse:
        return RedirectResponse(url="/docs")

    return app


app = create_app()
