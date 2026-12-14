import json
from pathlib import Path


def make_code_cell(source_lines: list[str]) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": [line + "\n" for line in source_lines[:-1]] + [source_lines[-1]],
    }


def make_md_cell(source_lines: list[str]) -> dict:
    return {
        "cell_type": "markdown",
        "metadata": {},
        "source": [line + "\n" for line in source_lines[:-1]] + [source_lines[-1]],
    }


cells = [
    make_md_cell([
        "# Enterprise RAG Architecture: Experiments & Ablation Analysis",
        "",
        "This notebook evaluates three core architectural decisions in our permission-aware RAG pipeline:",
        "1. **Structure-Aware Chunking vs. Fixed-Size Sliding Window Chunking** (table integrity & hierarchical context).",
        "2. **Retrieval Ablation Study**: Semantic-Only vs. Keyword-Only (BM25) vs. Hybrid Search (Reciprocal Rank Fusion) measured on `Recall@5` and `MRR`.",
        "3. **Failure Mode Analysis & Fix**: Identifying a real retrieval/ranking failure on alphanumeric policy identifiers and verifying the fix.",
    ]),
    make_code_cell([
        "import json",
        "import sys",
        "from pathlib import Path",
        "import numpy as np",
        "",
        "PROJECT_ROOT = Path.cwd()",
        "if str(PROJECT_ROOT) not in sys.path:",
        "    sys.path.insert(0, str(PROJECT_ROOT))",
        "",
        "from src.schemas import DocumentAccessPolicy, UserRole",
        "from src.chunker import StructureAwareChunker, fixed_size_chunk_text",
        "from src.rag_pipeline import HybridRAGPipeline",
        "",
        "# Ensure dataset exists",
        "if not Path('data/docs').exists():",
        "    from scripts.generate_dataset import generate_all",
        "    generate_all()",
        "",
        "print('Environment initialized successfully.')",
    ]),
    make_md_cell([
        "## Experiment 1: Structure-Aware Chunking vs. Fixed-Size Chunking",
        "",
        "Fixed-size character windows often split Markdown/DOCX tables mid-row and strip away parent section headings. ",
        "Below, we compare both strategies on `hr_travel_policy.md` and `fin_q3_revenue_report.md`.",
    ]),
    make_code_cell([
        "struct_chunker = StructureAwareChunker(max_chunk_chars=1200, min_chunk_chars=80)",
        "policy = DocumentAccessPolicy(",
        "    doc_id='hr_travel_policy',",
        "    title='Travel and Expense Policy',",
        "    department='hr',",
        "    sensitivity='internal',",
        "    allowed_roles=[UserRole.INTERN, UserRole.EMPLOYEE],",
        ")",
        "",
        "file_path = Path('data/docs/hr_travel_policy.md')",
        "raw_text = file_path.read_text(encoding='utf-8')",
        "",
        "struct_chunks = struct_chunker.process_file(file_path, policy)",
        "fixed_chunks = fixed_size_chunk_text(raw_text, policy, chunk_size=220, overlap=20)",
        "",
        "print(f'Structure-Aware Chunks produced: {len(struct_chunks)}')",
        "for c in struct_chunks:",
        "    print(f'  [{c.chunk_id}] Path: {c.heading_path} | Length: {len(c.content)} chars')",
        "",
        "print(f'\\nFixed-Size Chunks (220 chars) produced: {len(fixed_chunks)}')",
        "broken_tables = sum(1 for c in fixed_chunks if '|' in c.content and '| --- |' not in c.content)",
        "print(f'Fixed-Size Chunks containing fragmented table rows without headers: {broken_tables}')",
        "for c in fixed_chunks:",
        "    print(f'  [{c.chunk_id}] Preview: {repr(c.content[:75])}...')",
    ]),
    make_md_cell([
        "### Key Takeaway (Experiment 1)",
        "- **Structure-Aware Chunking** keeps the entire meal reimbursement table inside a single atomic chunk (`hr_travel_policy:2`) tagged with `Travel and Expense Policy > Meals`.",
        "- **Fixed-Size Chunking** fragments the Markdown table across multiple windows, separating column headers (`| Meal Type | Maximum Reimbursement |`) from row values (`| Dinner | $35 |`).",
    ]),
    make_md_cell([
        "## Experiment 2: Retrieval Ablation — Semantic vs. Keyword (BM25) vs. Hybrid (RRF)",
        "",
        "We evaluate all three retrieval modes across the answerable queries in `evals/dataset.json` using **Recall@5** and **Mean Reciprocal Rank (MRR)** under strict role-based pre-filtering.",
    ]),
    make_code_cell([
        "pipeline = HybridRAGPipeline(persist_dir='./chroma_store_exp')",
        "total_indexed = pipeline.ingest_directory(docs_dir='data/docs', metadata_path='data/metadata.json')",
        "print(f'Indexed {total_indexed} structure-aware chunks into ChromaDB + BM25.\\n')",
        "",
        "dataset = json.loads(Path('evals/dataset.json').read_text(encoding='utf-8'))",
        "answerable_queries = [q for q in dataset if q['expected_grounded']]",
        "",
        "def evaluate_retrieval_mode(mode: str, top_k: int = 5):",
        "    recalls = []",
        "    mrrs = []",
        "    for item in answerable_queries:",
        "        traces, _ = pipeline.retrieve(",
        "            question=item['question'],",
        "            user_role=item['user_role'],",
        "            top_k=top_k,",
        "            mode=mode,",
        "        )",
        "        retrieved_docs = [t.doc_id for t in traces]",
        "        expected_docs = item['expected_doc_ids']",
        "",
        "        hit = any(d in retrieved_docs for d in expected_docs)",
        "        recalls.append(1.0 if hit else 0.0)",
        "",
        "        rr = 0.0",
        "        for rank, d in enumerate(retrieved_docs, start=1):",
        "            if d in expected_docs:",
        "                rr = 1.0 / rank",
        "                break",
        "        mrrs.append(rr)",
        "",
        "    return round(float(np.mean(recalls)), 4), round(float(np.mean(mrrs)), 4)",
        "",
        "print(f\"{'Retrieval Mode':<18} | {'Recall@5':<10} | {'MRR':<10}\")",
        "print('-' * 44)",
        "for m in ['semantic', 'keyword', 'hybrid']:",
        "    r5, mrr = evaluate_retrieval_mode(m, top_k=5)",
        "    print(f'{m:<18} | {r5:<10.4f} | {mrr:<10.4f}')",
    ]),
    make_md_cell([
        "## Experiment 3: Failure Case Found in Evals & How We Fixed It",
        "",
        "### The Failure",
        "During initial testing, queries containing exact internal identifiers or SLA codes—such as `\"What is the initial response SLA for a SEV-1 incident?\"` (`q05`) or `\"Active Litigation Hold Notice LH-2026-04\"`—suffered in **semantic-only** retrieval and naive whitespace tokenization:",
        "1. Dense embeddings (`all-MiniLM-L6-v2`) treat `SEV-1` and `SEV-3` similarly in vector space, occasionally ranking general engineering docs above `eng_incident_response`.",
        "2. Naive punctuation-stripping tokenizers (`re.findall(r'\\w+', text)`) split `SEV-1` into `['sev', '1']` and `LH-2026-04` into `['lh', '2026', '04']`, diluting exact identifier matches in BM25.",
        "",
        "### The Fix",
        "1. **Hyphen/Underscore-Preserving Tokenizer (`tokenize_for_bm25`)**: Updated regex to `r\"[a-z0-9]+(?:[-_][a-z0-9]+)*\"` so codes like `sev-1`, `lh-2026-04`, and `rfc-014` remain intact single tokens.",
        "2. **Reciprocal Rank Fusion (RRF, k=60)**: Fusing BM25 exact-token rank with dense cosine similarity rank ensures exact identifier matches boost the target chunk to Rank #1 while preserving conceptual recall.",
    ]),
    make_code_cell([
        "# Verify the fix on exact identifier query 'SEV-1'",
        "query = 'What is the initial response SLA for a SEV-1 incident?'",
        "for mode in ['semantic', 'keyword', 'hybrid']:",
        "    results, _ = pipeline.retrieve(query, user_role='intern', top_k=3, mode=mode)",
        "    top_docs = [(r.doc_id, r.semantic_score, r.bm25_score, r.rrf_score) for r in results]",
        "    print(f'Mode={mode}: Top-3 -> {top_docs}')",
    ]),
]

notebook = {
    "cells": cells,
    "metadata": {
        "kernelspec": {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3",
        },
        "language_info": {
            "name": "python",
            "version": "3.11",
        },
    },
    "nbformat": 4,
    "nbformat_minor": 5,
}

Path("experiments.ipynb").write_text(json.dumps(notebook, indent=2), encoding="utf-8")
print("Successfully generated experiments.ipynb")