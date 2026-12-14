# RFC-014: Vector Search and RAG Infrastructure

## Storage Layer
Internal knowledge indexing uses ChromaDB with cosine similarity paired with in-memory BM25 lexical scoring fused via Reciprocal Rank Fusion (k=60).

## Latency Budget
End-to-end retrieval latency must remain under 100 milliseconds at p95 for corpora up to 50,000 chunks.
