import logging
import re
from typing import Any, Dict, List, Optional

from rank_bm25 import BM25Okapi

from src.domain.entities import DocumentChunk

logger = logging.getLogger("chronos.application.bm25")


def tokenize(text: str) -> List[str]:
    """
    Standard alphanumeric tokenizer for BM25.
    Converts text to lowercase and extracts word tokens.
    """
    return re.findall(r"\w+", text.lower())


class BM25Service:
    """
    Lexical search service powered by rank-bm25.
    Dynamically constructs a BM25 index over SQLite database chunks.
    """

    def search(
        self,
        query: str,
        chunks: List[DocumentChunk],
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """
        Builds a lexical index on the fly from a provided list of document chunks
        and returns matching candidates with their raw BM25 scores.
        """
        if not chunks:
            return []

        tokenized_query = tokenize(query)
        if not tokenized_query:
            return []

        # Tokenize corpus
        corpus = [tokenize(c.text) for c in chunks]

        # Initialize rank-bm25 index
        bm25 = BM25Okapi(corpus)

        # Retrieve scores
        scores = bm25.get_scores(tokenized_query)

        hits = []
        for idx, score in enumerate(scores):
            # Only include results with non-zero query matching scores
            if score > 0.0:
                chunk = chunks[idx]
                hits.append(
                    {
                        "chunk_id": chunk.id,
                        "document_id": chunk.document_id,
                        "score": float(score),
                        "text": chunk.text,
                        "page_number": chunk.page_number,
                        "chunk_index": chunk.chunk_index,
                        "word_count": chunk.word_count,
                    }
                )

        # Sort descending by score
        hits.sort(key=lambda x: x["score"], reverse=True)
        return hits[:limit]
