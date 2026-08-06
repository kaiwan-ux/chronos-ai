"""
Shared Qdrant singleton — Infrastructure singleton.

Provides a single global QdrantVectorRepository instance shared across
the documents and retrieval endpoint modules to avoid duplicate connections.
"""

from src.infrastructure.repositories.qdrant_repository import QdrantVectorRepository

# Single application-wide Qdrant repository instance
qdrant_repo = QdrantVectorRepository()
