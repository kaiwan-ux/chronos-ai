import logging
from typing import Any, Dict, List

logger = logging.getLogger("chronos.application.hybrid")


class HybridService:
    """
    Combines dense similarity hits and lexical keyword hits.
    Normalizes scores using MinMax scaling and combines them using weighted fusion.
    """

    def fuse_results(
        self,
        dense_results: List[Dict[str, Any]],
        lexical_results: List[Dict[str, Any]],
        dense_weight: float = 0.7,
        keyword_weight: float = 0.3,
    ) -> List[Dict[str, Any]]:
        """
        Merges dense vector and BM25 search lists, normalizes their scores
        between 0.0 and 1.0, and computes:
          fused_score = (dense_weight * norm_dense) + (keyword_weight * norm_keyword)
        """
        # Build unified dictionary of candidates by chunk_id
        candidates: Dict[str, Dict[str, Any]] = {}

        # 1. Capture candidate fields from dense results
        for item in dense_results:
            chunk_id = item["chunk_id"]
            candidates[chunk_id] = {
                "chunk_id": chunk_id,
                "document_id": item["document_id"],
                "text": item["text"],
                "page_number": item["page_number"],
                "chunk_index": item["chunk_index"],
                "word_count": item["word_count"],
                "filename": item.get("filename", ""),
                "file_type": item.get("file_type", ""),
                "dense_score": float(item["score"]),
                "bm25_score": 0.0,
            }

        # 2. Capture candidate fields from lexical results
        for item in lexical_results:
            chunk_id = item["chunk_id"]
            if chunk_id in candidates:
                candidates[chunk_id]["bm25_score"] = float(item["score"])
            else:
                candidates[chunk_id] = {
                    "chunk_id": chunk_id,
                    "document_id": item["document_id"],
                    "text": item["text"],
                    "page_number": item["page_number"],
                    "chunk_index": item["chunk_index"],
                    "word_count": item["word_count"],
                    "filename": item.get("filename", ""),
                    "file_type": item.get("file_type", ""),
                    "dense_score": 0.0,
                    "bm25_score": float(item["score"]),
                }

        if not candidates:
            return []

        # 3. Extract min/max values for normalization
        dense_scores = [c["dense_score"] for c in candidates.values() if c["dense_score"] > 0]
        lexical_scores = [c["bm25_score"] for c in candidates.values() if c["bm25_score"] > 0]

        max_dense = max(dense_scores) if dense_scores else 0.0
        min_dense = min(dense_scores) if dense_scores else 0.0
        range_dense = max_dense - min_dense

        max_lexical = max(lexical_scores) if lexical_scores else 0.0
        min_lexical = min(lexical_scores) if lexical_scores else 0.0
        range_lexical = max_lexical - min_lexical

        # 4. Normalize and calculate weighted fusion score
        fused_results = []
        for candidate in candidates.values():
            # Normalize dense score
            if candidate["dense_score"] > 0.0:
                norm_d = (
                    (candidate["dense_score"] - min_dense) / range_dense
                    if range_dense > 0.0
                    else 1.0
                )
            else:
                norm_d = 0.0

            # Normalize lexical score
            if candidate["bm25_score"] > 0.0:
                norm_l = (
                    (candidate["bm25_score"] - min_lexical) / range_lexical
                    if range_lexical > 0.0
                    else 1.0
                )
            else:
                norm_l = 0.0

            fused_score = (dense_weight * norm_d) + (keyword_weight * norm_l)

            # Store computed metrics
            candidate["norm_dense_score"] = norm_d
            candidate["norm_bm25_score"] = norm_l
            candidate["score"] = fused_score

            fused_results.append(candidate)

        # Sort descending by combined fused score
        fused_results.sort(key=lambda x: x["score"], reverse=True)
        return fused_results
