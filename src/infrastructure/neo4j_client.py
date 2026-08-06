import logging
from typing import Any, Dict, List, Optional
from neo4j import AsyncGraphDatabase, AsyncDriver

from src.core.config import settings

logger = logging.getLogger("chronos.infrastructure.neo4j_client")


class Neo4jClient:
    """
    Singleton-ready client interface wrapping the Neo4j AsyncDriver.
    Manages connection lifecycle, session creation, and query execution.
    """

    def __init__(self) -> None:
        self._driver: Optional[AsyncDriver] = None
        self._database: str = settings.NEO4J_DATABASE

    async def initialize(self) -> None:
        """
        Initialize the AsyncDriver connection pool.
        """
        if self._driver is not None:
            return

        logger.info(
            "Initializing Neo4j connection pool",
            extra={"uri": settings.NEO4J_URI, "user": settings.NEO4J_USER},
        )
        try:
            self._driver = AsyncGraphDatabase.driver(
                settings.NEO4J_URI,
                auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
                connection_timeout=5.0,
            )
            await self._driver.verify_connectivity()
            logger.info("Neo4j connection verified successfully.")
        except Exception as e:
            logger.error(f"Failed to connect to Neo4j at {settings.NEO4J_URI}: {e}")
            if self._driver is not None:
                await self._driver.close()
            self._driver = None
            raise

    async def close(self) -> None:
        """
        Shut down connection channels to the Neo4j database.
        """
        if self._driver:
            await self._driver.close()
            self._driver = None
            logger.info("Neo4j connection pool closed.")

    @property
    def driver(self) -> AsyncDriver:
        if self._driver is None:
            raise RuntimeError("Neo4j client not initialized. Call initialize() first.")
        return self._driver

    @property
    def is_available(self) -> bool:
        return self._driver is not None

    async def execute_query(
        self, cypher: str, parameters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Execute a Cypher query inside an autocommit transaction and return result list.
        Degrades gracefully if Neo4j is down or uninitialized.
        """
        if self._driver is None:
            logger.warning("Neo4j driver is not initialized. Skipping query execution.")
            return []

        parameters = parameters or {}
        results = []
        try:
            async with self._driver.session(database=self._database) as session:
                result = await session.run(cypher, parameters)
                async for record in result:
                    results.append(record.data())
        except Exception as e:
            logger.error(f"Neo4j query execution failed: {e}")
            return []
        return results

    async def execute_write(
        self, cypher: str, parameters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Execute a write and propagate failures instead of reporting false success."""
        if self._driver is None:
            raise RuntimeError("Neo4j is unavailable; write operation was not executed.")

        async def run_write(tx):
            result = await tx.run(cypher, parameters or {})
            return [record.data() async for record in result]

        async with self._driver.session(database=self._database) as session:
            return await session.execute_write(run_write)


# Global singleton instance
neo4j_client = Neo4jClient()
