import logging
import uuid
from datetime import datetime, UTC
from typing import List, Dict, Any, Optional

from src.core.config import settings
from src.domain.entities import DocumentChunk, KGEntity, KGRelationship
from src.domain.repositories.document_repository import DocumentRepository
from src.domain.repositories.graph_repository import GraphRepository
from src.application.services.generation_service import GenerationService
from src.application.services.extraction_models import ExtractionResult

logger = logging.getLogger("chronos.application.graph_index_service")


class GraphIndexService:
    """
    Application Service orchestrating Knowledge Graph construction.
    Extracts entities and relationships from document chunks using structured LLM outputs,
    and populates them into the Neo4j Graph Database.
    """

    def __init__(
        self,
        document_repository: DocumentRepository,
        graph_repository: GraphRepository,
        generation_service: GenerationService,
    ) -> None:
        self._doc_repo = document_repository
        self._graph_repo = graph_repo = graph_repository
        self._generation_service = generation_service

    async def index_document(
        self, document_id: str, chunks: List[DocumentChunk], version: int = 1
    ) -> None:
        """
        Runs the entity-relationship extraction pipeline over a set of document chunks,
        saves results to the Neo4j graph repository, and updates graph metadata on the document.
        """
        logger.info(
            f"Starting graph indexing for document {document_id} with {len(chunks)} chunks. Version={version}"
        )

        extracted_entities: List[KGEntity] = []
        extracted_relationships: List[KGRelationship] = []

        # Local cache to match entity names to generated IDs
        entity_name_to_id: Dict[str, str] = {}

        # Pre-flight: make sure Neo4j schema is initialized
        try:
            await self._graph_repo.initialize()
        except Exception as e:
            logger.error(f"Neo4j initialize during document indexing failed: {e}")
            raise

        # Iterate through chunks and perform extraction
        for chunk in chunks:
            prompt = (
                "You are an expert Knowledge Graph Engineer building a corporate knowledge graph.\n"
                "Extract key entities and their relationships from the text below.\n\n"
                "Extraction Guidelines:\n"
                "1. Keep entity names concise and standardized (e.g. use 'Chronos AI' instead of 'the Chronos artificial intelligence platform').\n"
                f"2. Suggest descriptive but extensible types (e.g. 'TECHNOLOGY', 'CONCEPT', 'PERSON', 'ORGANIZATION', 'PROCESS').\n"
                "3. Extract at most 25 entities.\n"
                "4. Populate properties dict for additional context (e.g. description, date, status).\n"
                "5. Return valid JSON matching the supplied structured response schema.\n"
                f"Text:\n{chunk.text}"
            )

            messages = [{"role": "user", "content": prompt}]

            try:
                # Use Pydantic structured output mapping
                result: ExtractionResult = await self._generation_service.generate_structured(
                    messages=messages,
                    response_model=ExtractionResult,
                    temperature=0.0,
                )

                # Process entities
                for ent in result.entities[:settings.MAX_ENTITIES_PER_CHUNK]:
                    name_stripped = ent.name.strip()
                    if not name_stripped:
                        continue

                    # Generate deterministic UUID based on name for consistent co-reference mapping
                    entity_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, name_stripped.lower()))
                    entity_name_to_id[name_stripped.lower()] = entity_id

                    extracted_entities.append(
                        KGEntity(
                            id=entity_id,
                            name=name_stripped,
                            type=ent.type.upper(),
                            properties=ent.properties or {},
                            document_id=document_id,
                            chunk_id=chunk.id,
                        )
                    )

                # Process relationships
                for rel in result.relationships:
                    src_name = rel.source.strip()
                    tgt_name = rel.target.strip()
                    src_lower = src_name.lower()
                    tgt_lower = tgt_name.lower()

                    if not src_lower or not tgt_lower:
                        continue

                    # Get or generate deterministic IDs for related entities in case they weren't in the same chunk's entity list
                    src_id = entity_name_to_id.get(
                        src_lower, str(uuid.uuid5(uuid.NAMESPACE_DNS, src_lower))
                    )
                    tgt_id = entity_name_to_id.get(
                        tgt_lower, str(uuid.uuid5(uuid.NAMESPACE_DNS, tgt_lower))
                    )

                    # Relationship endpoints must exist as nodes or Neo4j MATCH will
                    # correctly create no edge. Add inferred endpoints when the LLM
                    # omitted them from its explicit entity list.
                    for endpoint_name, endpoint_key, endpoint_id in (
                        (src_name, src_lower, src_id),
                        (tgt_name, tgt_lower, tgt_id),
                    ):
                        if endpoint_key not in entity_name_to_id:
                            entity_name_to_id[endpoint_key] = endpoint_id
                            extracted_entities.append(
                                KGEntity(
                                    id=endpoint_id,
                                    name=endpoint_name,
                                    type="CONCEPT",
                                    properties={},
                                    document_id=document_id,
                                    chunk_id=chunk.id,
                                )
                            )

                    extracted_relationships.append(
                        KGRelationship(
                            id=str(uuid.uuid4()),
                            source_id=src_id,
                            target_id=tgt_id,
                            relation_type=rel.relation_type.strip().upper(),
                            properties=rel.properties or {},
                            document_id=document_id,
                        )
                    )

            except Exception as e:
                # Graceful extraction failure for individual chunks
                logger.error(
                    f"Structured LLM extraction failed for chunk index {chunk.chunk_index} in doc {document_id}: {e}"
                )
                continue

        if chunks and not extracted_entities:
            raise RuntimeError(
                "Graph extraction produced no entities; document was not marked as graph-indexed."
            )

        # Save to Neo4j
        if extracted_entities:
            logger.info(f"Upserting {len(extracted_entities)} entities to Neo4j...")
            try:
                await self._graph_repo.upsert_entities(extracted_entities)
            except Exception as e:
                logger.error(f"Failed to upsert entities to Neo4j: {e}")
                raise

        if extracted_relationships:
            logger.info(f"Upserting {len(extracted_relationships)} relationships to Neo4j...")
            try:
                await self._graph_repo.upsert_relationships(extracted_relationships)
            except Exception as e:
                logger.error(f"Failed to upsert relationships to Neo4j: {e}")
                raise

        # Update metadata in DB
        document = await self._doc_repo.get_by_id(document_id)
        if document:
            document.graph_version = version
            document.graph_indexed_at = datetime.now(UTC)
            await self._doc_repo.update(document)
            logger.info(f"Successfully updated document {document_id} graph indexing metadata.")
        else:
            logger.warning(f"Could not find document {document_id} to update graph metadata.")


