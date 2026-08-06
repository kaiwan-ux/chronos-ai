from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from src.domain.entities import KGEntity, KGRelationship, GraphSearchResult


class GraphRepository(ABC):
    """
    Abstract Base Class defining the operations required for the Neo4j-backed
    Knowledge Graph. Supports updating, updating relationships, querying
    and metadata management.
    """

    @abstractmethod
    async def initialize(self) -> None:
        """
        Pre-flight check: establishes connections and ensures the target
        Neo4j constraints and indices exist.
        """
        pass

    @abstractmethod
    async def upsert_entities(self, entities: List[KGEntity]) -> None:
        """
        Bulk upsert entities as nodes in the graph.
        """
        pass

    @abstractmethod
    async def upsert_relationships(self, relationships: List[KGRelationship]) -> None:
        """
        Bulk upsert relationships as edges connecting entities.
        """
        pass

    @abstractmethod
    async def search(self, query: str, limit: int = 10) -> List[GraphSearchResult]:
        """
        Query the graph to search for entities matching or related to the query term.
        """
        pass

    @abstractmethod
    async def get_entity_context(self, entity_name: str, depth: int = 2) -> List[GraphSearchResult]:
        """
        Retrieve sub-graph context around a given entity name.
        """
        pass

    @abstractmethod
    async def delete_document_graph(self, document_id: str) -> None:
        """
        Purge all nodes and edges associated with a given document ID.
        """
        pass

    @abstractmethod
    async def get_statistics(self) -> Dict[str, Any]:
        """
        Get node counts, edge counts, and entity type breakdown.
        """
        pass

    @abstractmethod
    async def close(self) -> None:
        """
        Close the Neo4j connection pool.
        """
        pass
