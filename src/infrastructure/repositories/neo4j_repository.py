import json
import logging
import re
import time
from typing import Any, Dict, List, Optional
from datetime import datetime

from src.core.metrics import NEO4J_OPERATIONS_TOTAL, NEO4J_QUERY_LATENCY_SECONDS
from src.domain.entities import KGEntity, KGRelationship, GraphSearchResult
from src.domain.repositories.graph_repository import GraphRepository
from src.infrastructure.neo4j_client import Neo4jClient, neo4j_client

logger = logging.getLogger("chronos.infrastructure.repositories.neo4j")


class Neo4jGraphRepository(GraphRepository):
    """
    Concrete Neo4j implementation of the GraphRepository interface.
    All Cypher queries are encapsulated here.
    """

    def __init__(self, client: Neo4jClient = neo4j_client) -> None:
        self._client = client

    async def initialize(self) -> None:
        """
        Create constraints and full-text index on Entity.name and Entity.type.
        """
        logger.info("Initializing Neo4j database schema, constraints and indexes...")
        try:
            # unique constraint on entity name (acts as co-reference key)
            await self._client.execute_write(
                "CREATE CONSTRAINT entity_name_unique IF NOT EXISTS "
                "FOR (e:Entity) REQUIRE e.name IS UNIQUE"
            )
            # index on entity type
            await self._client.execute_write(
                "CREATE INDEX entity_type_index IF NOT EXISTS "
                "FOR (e:Entity) ON (e.type)"
            )
            # full-text search index
            # In Neo4j 5.x, full-text indexes are created using:
            await self._client.execute_write(
                "CREATE FULLTEXT INDEX entity_names IF NOT EXISTS "
                "FOR (e:Entity) ON EACH [e.name, e.type]"
            )
            logger.info("Neo4j constraints and indices verified.")
        except Exception as e:
            logger.warning(f"Could not initialize Neo4j schema constraint/index: {e}. Graph operations might be degraded.")
            raise

    async def upsert_entities(self, entities: List[KGEntity]) -> None:
        """
        Merge entities by their unique name, keeping track of source document_id, chunk_id and properties.
        """
        if not entities:
            return

        cypher = """
        UNWIND $batch AS row
        MERGE (e:Entity {name: row.name})
        ON CREATE SET
            e.id = row.id,
            e.type = row.type,
            e.properties = row.properties,
            e.document_ids = [row.document_id],
            e.chunk_ids = [row.chunk_id],
            e.created_at = row.created_at
        ON MATCH SET
            e.document_ids = CASE WHEN row.document_id IN e.document_ids THEN e.document_ids ELSE e.document_ids + row.document_id END,
            e.chunk_ids = CASE WHEN row.chunk_id IN e.chunk_ids THEN e.chunk_ids ELSE e.chunk_ids + row.chunk_id END,
            e.properties = apoc.map.merge(e.properties, row.properties)
        """
        # apoc.map.merge fallback if not available:
        # e.properties = row.properties (or we can just overwrite/merge manually in standard cypher using map properties projection, but since properties are simple dict[str, str], we can do a loop or simple key/value projection, or just overwrite e.properties = row.properties)
        # Let's use simple properties update: e.properties = row.properties
        cypher_fallback = """
        UNWIND $batch AS row
        MERGE (e:Entity {name: row.name})
        ON CREATE SET
            e.id = row.id,
            e.type = row.type,
            e.properties = row.properties,
            e.document_ids = [row.document_id],
            e.chunk_ids = [row.chunk_id],
            e.created_at = row.created_at
        ON MATCH SET
            e.document_ids = CASE WHEN row.document_id IN e.document_ids THEN e.document_ids ELSE e.document_ids + row.document_id END,
            e.chunk_ids = CASE WHEN row.chunk_id IN e.chunk_ids THEN e.chunk_ids ELSE e.chunk_ids + row.chunk_id END,
            e.properties = row.properties
        """

        batch = []
        for e in entities:
            batch.append({
                "id": e.id,
                "name": e.name,
                "type": e.type,
                "properties": json.dumps(e.properties or {}),
                "document_id": e.document_id or "",
                "chunk_id": e.chunk_id or "",
                "created_at": e.created_at.isoformat() if isinstance(e.created_at, datetime) else str(e.created_at)
            })

        try:
            _t0 = time.perf_counter()
            await self._client.execute_write(cypher_fallback, {"batch": batch})
            NEO4J_QUERY_LATENCY_SECONDS.labels(operation="upsert_entities").observe(time.perf_counter() - _t0)
            NEO4J_OPERATIONS_TOTAL.labels(operation="upsert_entities", status="success").inc()
        except Exception as err:
            NEO4J_OPERATIONS_TOTAL.labels(operation="upsert_entities", status="error").inc()
            logger.error(f"Error during bulk upsert of entities: {err}")
            raise

    async def upsert_relationships(self, relationships: List[KGRelationship]) -> None:
        """
        Merge edges between source and target entities. Uses sanitized dynamic relationship types.
        """
        if not relationships:
            return

        # Group relationships by type to use parameterized batch queries
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for r in relationships:
            sanitized_type = re.sub(r"[^a-zA-Z0-9_]", "_", r.relation_type.upper())
            if not sanitized_type:
                sanitized_type = "RELATED_TO"
            if sanitized_type not in grouped:
                grouped[sanitized_type] = []
            grouped[sanitized_type].append({
                "id": r.id,
                "source_id": r.source_id,
                "target_id": r.target_id,
                "document_id": r.document_id or "",
                "properties": json.dumps(r.properties or {}),
                "created_at": r.created_at.isoformat() if isinstance(r.created_at, datetime) else str(r.created_at)
            })

        for rel_type, batch in grouped.items():
            # Since relationship types cannot be fully parameterized directly in MERGE type,
            # we safely construct the query per relationship type (which is sanitized above).
            cypher = f"""
            UNWIND $batch AS row
            MATCH (src:Entity {{id: row.source_id}})
            MATCH (tgt:Entity {{id: row.target_id}})
            MERGE (src)-[r:{rel_type}]->(tgt)
            SET r.id = row.id,
                r.document_id = row.document_id,
                r.properties = row.properties,
                r.created_at = row.created_at
            """
            try:
                cypher_robust = f"""
                UNWIND $batch AS row
                MATCH (src:Entity) WHERE src.id = row.source_id OR src.name = row.source_id
                MATCH (tgt:Entity) WHERE tgt.id = row.target_id OR tgt.name = row.target_id
                MERGE (src)-[r:{rel_type}]->(tgt)
                SET r.id = row.id,
                    r.document_id = row.document_id,
                    r.properties = row.properties,
                    r.created_at = row.created_at
                """
                _t1 = time.perf_counter()
                await self._client.execute_write(cypher_robust, {"batch": batch})
                NEO4J_QUERY_LATENCY_SECONDS.labels(operation="upsert_relationships").observe(time.perf_counter() - _t1)
                NEO4J_OPERATIONS_TOTAL.labels(operation="upsert_relationships", status="success").inc()
            except Exception as err:
                NEO4J_OPERATIONS_TOTAL.labels(operation="upsert_relationships", status="error").inc()
                logger.error(f"Error during bulk relationship upsert for type {rel_type}: {err}")
                raise

    async def search(self, query: str, limit: int = 10) -> List[GraphSearchResult]:
        """
        Find matching entities using full-text search and collect 1-hop relationships.
        """
        is_overview = query.strip().lower() in {"", "all", "overview", "organization"}
        if is_overview:
            cypher = """
            MATCH (node:Entity)
            OPTIONAL MATCH (node)-[r]-(related:Entity)
            WITH node, collect(distinct {
                name: related.name, relationship: type(r)
            }) AS connections, count(distinct r) AS degree
            RETURN node.name AS name, node.type AS type,
                   node.chunk_ids AS chunk_ids, connections,
                   toFloat(degree + 1) AS score
            ORDER BY degree DESC, node.name
            LIMIT $limit
            """
            parameters = {"limit": limit}
        else:
            cypher = """
            CALL db.index.fulltext.queryNodes("entity_names", $query) YIELD node, score
            OPTIONAL MATCH (node)-[r]-(related:Entity)
            RETURN node.name AS name, node.type AS type,
                   node.chunk_ids AS chunk_ids,
                   collect(distinct {
                       name: related.name, relationship: type(r)
                   }) AS connections,
                   score
            ORDER BY score DESC
            LIMIT $limit
            """
            safe_query = re.sub(r'[+\-&|!(){}\[\]^"~*?:\\/]', " ", query).strip()
            parameters = {"query": f"{safe_query}~ OR {safe_query}*", "limit": limit}
        try:
            _t0 = time.perf_counter()
            records = await self._client.execute_query(cypher, parameters)
            NEO4J_QUERY_LATENCY_SECONDS.labels(operation="search").observe(time.perf_counter() - _t0)
            NEO4J_OPERATIONS_TOTAL.labels(operation="search", status="success").inc()
            results = []
            for r in records:
                connections = [
                    item for item in (r["connections"] or [])
                    if item and item.get("name")
                ]
                results.append(
                    GraphSearchResult(
                        entity_name=r["name"],
                        entity_type=r["type"],
                        related_entities=[item["name"] for item in connections],
                        relationships=[item.get("relationship") or "RELATED_TO" for item in connections],
                        source_chunk_ids=r["chunk_ids"] or [],
                        score=float(r["score"] or 0.0)
                    )
                )
            return results
        except Exception as e:
            NEO4J_OPERATIONS_TOTAL.labels(operation="search", status="error").inc()
            logger.error(f"Graph search query failed: {e}")
            return []

    async def get_entity_context(self, entity_name: str, depth: int = 2) -> List[GraphSearchResult]:
        """
        Return the neighborhood (up to N-depth paths) around a specific entity.
        """
        # Let's write a Cypher query that gets the entity and its paths up to depth hops
        cypher = f"""
        MATCH (node:Entity) WHERE toLower(node.name) = toLower($entity_name)
        MATCH path = (node)-[r*..{depth}]-(related:Entity)
        UNWIND nodes(path) AS n
        OPTIONAL MATCH (n)-[rel]-(other:Entity)
        RETURN n.name AS name,
               n.type AS type,
               n.chunk_ids AS chunk_ids,
               collect(distinct other.name) AS related,
               collect(distinct type(rel)) AS relations,
               1.0 AS score
        LIMIT 50
        """
        try:
            records = await self._client.execute_query(cypher, {"entity_name": entity_name})
            results = []
            seen = set()
            for r in records:
                name = r["name"]
                if name in seen:
                    continue
                seen.add(name)
                results.append(
                    GraphSearchResult(
                        entity_name=name,
                        entity_type=r["type"],
                        related_entities=r["related"] or [],
                        relationships=r["relations"] or [],
                        source_chunk_ids=r["chunk_ids"] or [],
                        score=float(r["score"] or 1.0)
                    )
                )
            return results
        except Exception as e:
            logger.error(f"Graph context query failed: {e}")
            return []

    async def delete_document_graph(self, document_id: str) -> None:
        """
        Delete all edges associated with the document_id, and update/delete nodes.
        """
        try:
            # Delete relationships matching the document_id
            await self._client.execute_write(
                "MATCH ()-[r]->() WHERE r.document_id = $doc_id DELETE r",
                {"doc_id": document_id}
            )
            # Update entity node list properties and delete nodes if no documents remain
            await self._client.execute_write(
                "MATCH (e:Entity) WHERE $doc_id IN e.document_ids "
                "SET e.document_ids = [x IN e.document_ids WHERE x <> $doc_id] "
                "WITH e "
                "WHERE size(e.document_ids) = 0 "
                "DETACH DELETE e",
                {"doc_id": document_id}
            )
            logger.info(f"Graph elements deleted for document {document_id}")
        except Exception as e:
            logger.error(f"Failed to delete graph data for document {document_id}: {e}")
            raise

    async def get_statistics(self) -> Dict[str, Any]:
        """
        Return node and relationship counts, and entity type counts.
        """
        try:
            nodes_count = await self._client.execute_query("MATCH (n:Entity) RETURN count(n) AS c")
            edges_count = await self._client.execute_query("MATCH ()-[r]->() RETURN count(r) AS c")
            types_count = await self._client.execute_query(
                "MATCH (n:Entity) RETURN n.type AS type, count(n) AS count ORDER BY count DESC"
            )

            node_val = nodes_count[0]["c"] if nodes_count else 0
            edge_val = edges_count[0]["c"] if edges_count else 0
            type_distribution = {t["type"]: t["count"] for t in types_count if t["type"]}

            return {
                "node_count": node_val,
                "edge_count": edge_val,
                "entity_type_distribution": type_distribution
            }
        except Exception as e:
            logger.error(f"Failed to get graph stats: {e}")
            return {
                "node_count": 0,
                "edge_count": 0,
                "entity_type_distribution": {}
            }

    async def close(self) -> None:
        await self._client.close()


