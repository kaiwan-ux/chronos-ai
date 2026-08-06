"""
Database — Infrastructure Layer

Replaces the Phase 1 skeleton with a real SQLAlchemy 2.0 Async engine.
Provides session factory, dependency injection helper, and table management.
"""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.core.config import settings
from src.infrastructure.models import Base

logger = logging.getLogger("chronos.infrastructure.database")


class Database:
    """
    Async database engine and session lifecycle manager.

    Uses SQLAlchemy 2.0 async engine backed by aiosqlite (local dev)
    or asyncpg (production PostgreSQL). The engine is created once at
    startup and disposed cleanly on shutdown — no connection leaks.
    """

    def __init__(self) -> None:
        self._engine = None
        self._session_factory = None

    async def initialize(self) -> None:
        """
        Create the async engine, session factory, and all database tables.
        Called once during application startup via the FastAPI lifespan hook.
        """
        logger.info(
            "Initializing database engine",
            extra={"database_url": settings.DATABASE_URL},
        )

        self._engine = create_async_engine(
            settings.DATABASE_URL,
            echo=settings.DEBUG,  # Log SQL in debug mode only
            future=True,  # Use SQLAlchemy 2.0 style
            pool_pre_ping=True,  # Verify connections before use
            connect_args=(
                {"timeout": 30}
                if settings.DATABASE_URL.startswith("sqlite")
                else {}
            ),
        )

        self._session_factory = async_sessionmaker(
            self._engine,
            class_=AsyncSession,
            expire_on_commit=False,  # Keep ORM objects usable after commit
            autoflush=False,
            autocommit=False,
        )

        # Create all tables that don't yet exist (idempotent)
        async with self._engine.begin() as conn:
            if settings.DATABASE_URL.startswith("sqlite"):
                await conn.exec_driver_sql("PRAGMA journal_mode=WAL")
                await conn.exec_driver_sql("PRAGMA busy_timeout=30000")
            await conn.run_sync(Base.metadata.create_all)

        logger.info("Database tables created/verified successfully")

    async def close(self) -> None:
        """Dispose the connection pool on shutdown."""
        if self._engine:
            await self._engine.dispose()
            logger.info("Database connection pool closed")

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[AsyncSession, None]:
        """
        Async context manager yielding a transactional database session.
        Commits on success, rolls back on any exception.
        Always closes the session in the finally block.
        """
        if self._session_factory is None:
            raise RuntimeError(
                "Database not initialized. Call db.initialize() before using sessions."
            )

        async with self._session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception as err:
                await session.rollback()
                logger.error(
                    f"Database session rolled back due to: {type(err).__name__}: {err}"
                )
                raise
            finally:
                await session.close()


# Application-wide singleton — initialized once during lifespan startup
db = Database()


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that yields a database session per request.
    Integrates with the global db singleton's session factory.
    """
    async with db.session() as session:
        yield session
