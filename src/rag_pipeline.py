import json
import pickle
import re
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

import chromadb
from chromadb.config import Settings
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer, CrossEncoder

from src.schemas import (
    DocumentAccessPolicy,
    DocumentChunk,
    UserRole,
    RetrievedChunkTrace,
    validate_query_inputs,
)
from src.chunker import StructureAwareChunker


def tokenize_for_bm25(text: str) -> List[str]:
    """
    Lightweight, deterministic tokenizer for BM25 keyword indexing.
    Preserves alphanumeric codes (e.g., 'hr-402b', 'q3', '80c') while lowercasing.
    """
    return re.findall(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", text.lower())


class HybridRAGPipeline:
    """
    End-to-end ingestion and permission-aware hybrid retrieval engine.
    Combines ChromaDB dense vector search with BM25 sparse keyword search via Reciprocal Rank Fusion.
    """

    def __init__(
        self,
        persist_dir: str = "./chroma_store",
        collection_name: str = "company_docs",
        embedding_model_name: str = "all-MiniLM-L6-v2",
        use_reranker: bool = False,
        reranker_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
    ):
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name

        # Load dense embedding model
        self.embedder = SentenceTransformer(embedding_model_name)

        # Optional Cross-Encoder reranker for experimental comparison
        self.use_reranker = use_reranker
        self.reranker = CrossEncoder(reranker_model_name) if use_reranker else None

        # Initialize persistent ChromaDB client with cosine similarity space
        self.chroma_client = chromadb.PersistentClient(
            path=str(self.persist_dir),
            settings=Settings(anonymized_telemetry=False),
        )
        self.collection = self.chroma_client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

        # In-memory chunk store persisted alongside ChromaDB for fast pre-filtered BM25
        self.chunks_cache_path = self.persist_dir / f"{self.collection_name}_chunks.pkl"
        self.chunks: List[DocumentChunk] = []
        self._load_chunks_cache()

    def _load_chunks_cache(self) -> None:
        """Loads persisted DocumentChunk objects from disk if available."""
        if self.chunks_cache_path.exists():
            with open(self.chunks_cache_path, "rb") as f:
                self.chunks = pickle.load(f)

    def _save_chunks_cache(self) -> None:
        """Persists DocumentChunk objects to disk so BM25 works across restarts."""
        with open(self.chunks_cache_path, "wb") as f:
            pickle.dump(self.chunks, f)

    def ingest_directory(
        self,
        docs_dir: str = "./data/docs",
        metadata_path: str = "./data/metadata.json",
        reset_index: bool = True,
    ) -> int:
        """
        Reads documents and their access policies, chunks them structurally,
        and indexes them into both ChromaDB and the BM25 chunk store.
        """
        docs_folder = Path(docs_dir)
        meta_file = Path(metadata_path)

        if not docs_folder.exists():
            raise FileNotFoundError(f"Documents directory not found: {docs_folder}")

        # Load metadata mapping: filename -> policy dict
        raw_metadata: Dict[str, Dict[str, Any]] = {}
        if meta_file.exists():
            raw_metadata = json.loads(meta_file.read_text(encoding="utf-8"))

        if reset_index:
            self.chroma_client.delete_collection(name=self.collection_name)
            self.collection = self.chroma_client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
            self.chunks = []

        chunker = StructureAwareChunker(max_chunk_chars=1200, min_chunk_chars=80)
        all_chunks: List[DocumentChunk] = []

        supported_exts = {".pdf", ".docx", ".md", ".txt"}
        files = sorted(
            [p for p in docs_folder.iterdir() if p.is_file() and p.suffix.lower() in supported_exts]
        )

        if not files:
            raise ValueError(f"No supported documents found in {docs_folder}")

        for file_path in files:
            file_meta = raw_metadata.get(file_path.name, {})
            # Fail-safe default: if no policy exists in metadata.json, defaults to ['executive']
            policy = DocumentAccessPolicy(
                doc_id=file_meta.get("doc_id", file_path.stem),
                title=file_meta.get("title", file_path.stem.replace("_", " ").title()),
                department=file_meta.get("department", "general"),
                sensitivity=file_meta.get("sensitivity", "restricted"),
                allowed_roles=file_meta.get("allowed_roles", [UserRole.EXECUTIVE]),
            )

            file_chunks = chunker.process_file(file_path, policy)
            all_chunks.extend(file_chunks)

        if not all_chunks:
            raise ValueError("Ingestion produced zero chunks across all documents.")

        self.index_chunks(all_chunks)
        return len(all_chunks)

    def index_chunks(self, chunks: List[DocumentChunk]) -> None:
        """Embeds and stores pre-built DocumentChunk objects into ChromaDB and local cache."""
        self.chunks = chunks
        self._save_chunks_cache()

        texts_to_embed = [c.formatted_text_for_embedding for c in chunks]
        embeddings = self.embedder.encode(texts_to_embed, show_progress_bar=False).tolist()

        ids = [c.chunk_id for c in chunks]
        documents = [c.content for c in chunks]
        metadatas = [self._build_chroma_metadata(c) for c in chunks]

        # Batch upsert into ChromaDB to handle large corpora safely
        batch_size = 100
        for i in range(0, len(chunks), batch_size):
            self.collection.upsert(
                ids=ids[i : i + batch_size],
                embeddings=embeddings[i : i + batch_size],
                documents=documents[i : i + batch_size],
                metadatas=metadatas[i : i + batch_size],
            )

    @staticmethod
    def _build_chroma_metadata(chunk: DocumentChunk) -> Dict[str, Any]:
        """
        Builds flat ChromaDB metadata with explicit boolean flags per UserRole
        for deterministic pre-retrieval filtering.
        """
        meta: Dict[str, Any] = {
            "doc_id": chunk.doc_id,
            "title": chunk.title,
            "department": chunk.department,
            "heading_path": chunk.heading_path,
            "sensitivity": chunk.sensitivity,
        }
        for role in UserRole:
            meta[f"role_{role.value}"] = role.value in chunk.allowed_roles
        return meta

    def retrieve(
        self,
        question: str,
        user_role: str,
        top_k: int = 5,
        mode: str = "hybrid",
        rrf_k: int = 60,
    ) -> Tuple[List[RetrievedChunkTrace], Dict[str, Any]]:
        """
        Executes permission-aware retrieval before any text reaches the LLM.
        Supports 'hybrid' (default), 'semantic', and 'keyword' modes for ablation testing.
        Returns (top_k_chunk_traces, applied_filter_dict).
        """
        cleaned_question, validated_role = validate_query_inputs(question, user_role)
        role_key = f"role_{validated_role.value}"
        applied_filter = {role_key: True}

        # 1. Pre-filter authorized chunks in memory for BM25
        authorized_chunks = [
            c for c in self.chunks if validated_role.value in c.allowed_roles
        ]

        # Edge case: Role has zero permitted chunks in the entire knowledge base
        if not authorized_chunks:
            return [], applied_filter

        chunk_lookup: Dict[str, DocumentChunk] = {c.chunk_id: c for c in authorized_chunks}
        candidate_pool_size = min(len(authorized_chunks), max(top_k * 3, 15))

        # 2. Dense Semantic Retrieval with ChromaDB pre-retrieval metadata filter
        semantic_scores: Dict[str, float] = {}
        semantic_ranks: Dict[str, int] = {}

        if mode in {"hybrid", "semantic"}:
            query_embedding = self.embedder.encode([cleaned_question], show_progress_bar=False).tolist()
            chroma_res = self.collection.query(
                query_embeddings=query_embedding,
                n_results=candidate_pool_size,
                where=applied_filter,
                include=["distances"],
            )

            returned_ids = chroma_res.get("ids", [[]])[0]
            returned_distances = chroma_res.get("distances", [[]])[0]

            for rank, (cid, dist) in enumerate(zip(returned_ids, returned_distances), start=1):
                if cid in chunk_lookup:
                    # Convert cosine distance (0..2) into bounded similarity (0..1)
                    sim = max(0.0, min(1.0, 1.0 - float(dist)))
                    semantic_scores[cid] = round(sim, 4)
                    semantic_ranks[cid] = rank

        # 3. Sparse Keyword Retrieval (BM25) strictly over pre-filtered authorized chunks
        bm25_scores: Dict[str, float] = {}
        bm25_ranks: Dict[str, int] = {}

        if mode in {"hybrid", "keyword"}:
            tokenized_corpus = [
                tokenize_for_bm25(c.formatted_text_for_embedding) for c in authorized_chunks
            ]
            tokenized_query = tokenize_for_bm25(cleaned_question)

            if tokenized_query and any(tokenized_corpus):
                bm25 = BM25Okapi(tokenized_corpus)
                raw_scores = bm25.get_scores(tokenized_query)

                scored_pairs = [
                    (authorized_chunks[i].chunk_id, float(score))
                    for i, score in enumerate(raw_scores)
                    if score > 0.0
                ]
                scored_pairs.sort(key=lambda x: x[1], reverse=True)

                for rank, (cid, score) in enumerate(scored_pairs[:candidate_pool_size], start=1):
                    bm25_scores[cid] = round(score, 4)
                    bm25_ranks[cid] = rank

        # 4. Combine rankings via Reciprocal Rank Fusion (RRF)
        candidate_ids = set(semantic_ranks.keys()) | set(bm25_ranks.keys())
        rrf_results: List[Tuple[str, float]] = []

        for cid in candidate_ids:
            score = 0.0
            if cid in semantic_ranks:
                score += 1.0 / (rrf_k + semantic_ranks[cid])
            if cid in bm25_ranks:
                score += 1.0 / (rrf_k + bm25_ranks[cid])
            rrf_results.append((cid, score))

        rrf_results.sort(key=lambda x: x[1], reverse=True)

        # 5. Optional Cross-Encoder Reranking over top candidates
        if self.use_reranker and self.reranker is not None and rrf_results:
            rerank_candidates = rrf_results[: max(top_k * 2, 10)]
            pairs = [
                (cleaned_question, chunk_lookup[cid].formatted_text_for_embedding)
                for cid, _ in rerank_candidates
            ]
            ce_scores = self.reranker.predict(pairs)
            reranked = sorted(
                zip([cid for cid, _ in rerank_candidates], ce_scores),
                key=lambda x: float(x[1]),
                reverse=True,
            )
            final_selected = [(cid, float(score)) for cid, score in reranked[:top_k]]
        else:
            final_selected = rrf_results[:top_k]

        # 6. Build structured RetrievedChunkTrace objects
        traces: List[RetrievedChunkTrace] = []
        for cid, combined_score in final_selected:
            chunk_obj = chunk_lookup[cid]
            traces.append(
                RetrievedChunkTrace(
                    chunk_id=chunk_obj.chunk_id,
                    doc_id=chunk_obj.doc_id,
                    heading_path=chunk_obj.heading_path,
                    semantic_score=semantic_scores.get(cid, 0.0),
                    bm25_score=bm25_scores.get(cid, 0.0),
                    rrf_score=round(combined_score, 6),
                    excerpt=chunk_obj.content,
                )
            )

        return traces, applied_filter

    def get_chunk_metadata(self, chunk_id: str) -> Optional[DocumentChunk]:
        """Helper to fetch full DocumentChunk details by chunk_id."""
        for c in self.chunks:
            if c.chunk_id == chunk_id:
                return c
        return None