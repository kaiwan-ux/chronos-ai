"""
Application Use Cases — Application Layer

Thin command objects that encapsulate a single executable action.
Each use case wraps one service method to provide a named, testable unit.
"""

from src.application.services.auth_service import AuthService
from src.application.services.document_service import DocumentService
from src.application.services.ingestion_service import IngestionService
from src.domain.entities import Document


class LoginUseCase:
    """Encapsulates the user credential authentication action."""

    def __init__(self, auth_service: AuthService) -> None:
        self.auth_service = auth_service

    async def execute(self, email: str, plain_password: str) -> str:
        """Validates credentials and returns a signed JWT access token."""
        return await self.auth_service.authenticate_user(email, plain_password)


class IngestDocumentUseCase:
    """
    Encapsulates the document upload and ingestion pipeline action.
    Delegates the full pipeline to IngestionService.
    """

    def __init__(self, ingestion_service: IngestionService) -> None:
        self._ingestion_service = ingestion_service

    async def execute(
        self,
        filename: str,
        file_bytes: bytes,
        content_type: str,
    ) -> Document:
        """Run the full ingestion pipeline for a single file."""
        return await self._ingestion_service.ingest(
            filename=filename,
            file_bytes=file_bytes,
            content_type=content_type,
        )


class DeleteDocumentUseCase:
    """Encapsulates the document deletion action."""

    def __init__(self, document_service: DocumentService) -> None:
        self._document_service = document_service

    async def execute(self, document_id: str) -> None:
        """Delete a document and all its chunks."""
        await self._document_service.delete_document(document_id)
