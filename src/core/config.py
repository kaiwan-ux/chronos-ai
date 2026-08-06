from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application Settings validated using Pydantic Settings.
    Loads variables from Environment or local .env file.
    Extended in Phase 2 with database and ingestion configuration.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # ── Application ────────────────────────────────────────
    APP_NAME: str = "Chronos AI"
    APP_ENV: str = "development"
    APP_VERSION: str = "0.2.0"
    DEBUG: bool = True

    # ── Server ─────────────────────────────────────────────
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # ── CORS ───────────────────────────────────────────────
    CORS_ORIGINS: str | list[str] = "http://localhost:3000,http://localhost:8000"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            if v.startswith("[") and v.endswith("]"):
                import json

                return json.loads(v)
            return [item.strip() for item in v.split(",") if item.strip()]
        if isinstance(v, list):
            return [str(item) for item in v]
        raise ValueError("CORS_ORIGINS must be a comma-separated string or list")

    # ── Security & JWT ─────────────────────────────────────
    JWT_SECRET_KEY: str = (
        "development_secret_key_must_be_changed_in_production_1029384756"
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # ── Bootstrap Admin ────────────────────────────────────
    INITIAL_ADMIN_EMAIL: str = "admin@chronos.ai"
    INITIAL_ADMIN_PASSWORD: str = "supersecureadminpassword123"

    # ── Database (Phase 2) ─────────────────────────────────
    DATABASE_URL: str = "sqlite+aiosqlite:///./chronos_dev.db"

    # ── Document Ingestion (Phase 2) ───────────────────────
    UPLOAD_DIR: str = "./uploads"
    MAX_FILE_SIZE_MB: int = 50
    CHUNK_SIZE: int = 700
    CHUNK_OVERLAP: int = 120

    # ── Qdrant Vector Store (Phase 3) ──────────────────────
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_COLLECTION: str = "chronos_chunks"

    # ── Neural Retrieval Models (Phase 3) ──────────────────
    EMBEDDING_MODEL: str = "BAAI/bge-base-en-v1.5"
    RERANKER_MODEL: str = "BAAI/bge-reranker-base"

    # ── LLM Configuration (Phase 4) ────────────────────────
    LLM_API_URL: str = "http://localhost:8001/v1"
    LLM_API_KEY: str = "mock-key"
    LLM_MODEL: str = "meta-llama/Meta-Llama-3.1-8B-Instruct"
    LLM_TEMPERATURE: float = 0.0
    LLM_MAX_TOKENS: int = 1024

    # ── Neo4j Knowledge Graph (Phase 6) ───────────────────
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "chronos_secret"
    NEO4J_DATABASE: str = "neo4j"
    MAX_ENTITIES_PER_CHUNK: int = 25
    GRAPH_SEARCH_DEPTH: int = 2
    GRAPH_FALLBACK_THRESHOLD: int = 2

    # ── Prometheus Metrics (Phase 7) ───────────────────────
    PROMETHEUS_ENABLED: bool = True
    PROMETHEUS_METRICS_PATH: str = "/metrics"

    # ── MLflow Experiment Tracking (Phase 7) ──────────────
    MLFLOW_TRACKING_URI: str = "http://localhost:5001"
    MLFLOW_ENABLED: bool = True

    # ── Evaluation (Phase 7) ──────────────────────────────
    EVAL_ENABLED: bool = True
    EVAL_MIN_SAMPLES: int = 5  # minimum samples to trigger evaluation

    @property
    def max_file_size_bytes(self) -> int:
        return self.MAX_FILE_SIZE_MB * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"


# Globally available settings singleton
settings = Settings()
