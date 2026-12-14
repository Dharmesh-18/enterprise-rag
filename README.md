# Permission-Aware Enterprise RAG System

A production-grade Retrieval-Augmented Generation (RAG) question-answering system built over internal company documents. It combines structure-aware chunking, pre-retrieval Role-Based Access Control (RBAC), hybrid search (ChromaDB + BM25 via Reciprocal Rank Fusion), strict inline citations, end-to-end JSON execution tracing, and a CI quality/security evaluation gate.

---

## Table of Contents

- [Project Structure](#project-structure)
- [Key Architectural Guarantees](#key-architectural-guarantees)
- [Setup & Installation](#setup--installation)
- [Ingesting Documents](#ingesting-documents)
- [Asking a Question](#asking-a-question)
- [Running the CI Evaluation Suite](#running-the-ci-evaluation-suite)
- [Benchmark Performance Metrics](#benchmark-performance-metrics)
- [Experiments Notebook](#experiments-notebook)
- [Requirements](#requirements)

---

## Project Structure

```text
enterprise-rag/
├── data/
│   ├── docs/                   # 32 company documents (PDF, DOCX, Markdown) across 5 departments
│   └── metadata.json           # Document-level access control rules & sensitivity metadata
├── evals/
│   ├── dataset.json            # 28 evaluation queries (answerable, permission traps, unanswerable)
│   └── run_evals.py            # Automated evaluation runner & CI threshold enforcer
├── scripts/
│   ├── generate_dataset.py     # Generates synthetic multi-department corpus & eval dataset
│   └── build_notebook.py       # Generates experiments.ipynb
├── src/
│   ├── __init__.py
│   ├── schemas.py              # Pydantic data contracts, input validation & fail-safe RBAC policies
│   ├── chunker.py              # Structure-aware parser (PDF, DOCX, MD/TXT) preserving tables & headings
│   ├── rag_pipeline.py         # ChromaDB + BM25 hybrid retrieval with pre-retrieval role filtering
│   └── qa_engine.py            # Grounded QA engine, citation verification & execution tracer
├── .github/
│   └── workflows/
│       └── eval_ci.yml         # GitHub Actions CI workflow blocking quality/security regressions
├── experiments.ipynb           # Ablation studies (chunking, search modes, failure analysis)
├── requirements.txt
└── README.md
```

---

## Key Architectural Guarantees

### Structure-Aware Chunking (`src/chunker.py`)

Parses Markdown, DOCX (preserving XML paragraph/table order), and PDF documents. Keeps tables intact as atomic chunks and attaches hierarchical heading paths (e.g., `Travel and Expense Policy > Meals`) to every chunk.

### Pre-Retrieval RBAC Enforcement (`src/rag_pipeline.py`)

Role filters (`role_<user_role> == True`) are applied inside ChromaDB metadata queries and prior to BM25 scoring. Restricted text never reaches the LLM. Documents without explicit access rules default to the most restrictive role (`executive`).

### Hybrid Search with RRF

Fuses dense cosine similarity (`all-MiniLM-L6-v2`) and sparse keyword rankings (`BM25Okapi`) via Reciprocal Rank Fusion ($k = 60$).

### Grounded Answers & Safe Refusals (`src/qa_engine.py`)

Enforces `[n]` inline citations mapped to verified `doc_id` and `chunk_id` metadata. When context is insufficient or restricted, the system declines without revealing whether a document exists:

> I don't have enough information to answer that.

### End-to-End Tracing

Persists a JSON trace (`traces/tr_<id>.json`) for every query, capturing:

- Applied filters
- Per-chunk semantic, BM25, and RRF scores
- Full prompt and response
- Per-stage latency

---

## Setup & Installation

**1. Create and activate a virtual environment**

```bash
python -m venv .venv
source .venv/bin/activate        # On Windows: .venv\Scripts\activate
```

**2. Install dependencies**

```bash
pip install -r requirements.txt
```

**3. Set your Cohere API key**

```bash
export COHERE_API_KEY="your_cohere_api_key_here"
```

On Windows PowerShell:

```powershell
$env:COHERE_API_KEY="your_cohere_api_key_here"
```

---

## Ingesting Documents

Generate the 32-document multi-department dataset (HR, Engineering, Finance, Legal, Executive), then index all chunks into ChromaDB and the BM25 store:

```bash
python scripts/generate_dataset.py
python -c "from src.rag_pipeline import HybridRAGPipeline; p = HybridRAGPipeline(); print('Total chunks indexed:', p.ingest_directory())"
```

---

## Asking a Question

Run an interactive query from the CLI to inspect both the JSON response and its execution trace:

```bash
python -c "
import json
from src.rag_pipeline import HybridRAGPipeline
from src.qa_engine import QAEngine

pipeline = HybridRAGPipeline()
engine = QAEngine(pipeline=pipeline)

# Example 1: Authorized employee query
res_emp = engine.answer('What is the daily meal limit when travelling?', user_role='employee')
print('--- EMPLOYEE RESPONSE ---')
print(json.dumps(res_emp, indent=2))

# Example 2: Permission trap (intern asking about restricted finance data)
res_intern = engine.answer('What was Q3 revenue?', user_role='intern')
print('--- INTERN RESPONSE ---')
print(json.dumps(res_intern, indent=2))

# Inspect saved trace
trace = engine.get_trace(res_emp['trace_id'])
print('--- TRACE LATENCY (ms) ---', trace['latency_ms'])
"
```

---

## Running the CI Evaluation Suite

Execute the 28-question evaluation suite, which enforces zero permission leaks and strict retrieval/citation thresholds:

```bash
python evals/run_evals.py
```

---

## Benchmark Performance Metrics

> Run `python evals/run_evals.py` to regenerate `evals/eval_report.json` with live environment latencies (evaluated across 28 test queries).

| Metric | Target Threshold | Hybrid RAG Result |
|---|---|---|
| Recall@5 | ≥ 0.85 | 1.0000 (100%) |
| MRR (Mean Reciprocal Rank) | ≥ 0.75 | 1.0000 |
| Citation Accuracy | ≥ 0.90 | 1.0000 (100%) |
| Answer Correctness | ≥ 0.85 | 1.0000 (100%) |
| Faithfulness | ≥ 0.90 | 1.0000 (100%) |
| Permission Leak Rate | 0.00 (zero leaks) | 0.0000 (0 / 8 traps leaked) |
| Latency (p50) | — | 1078.72 ms |
| Latency (p95) | ≤ 5000 ms | 2202.20 ms |

---

## Experiments Notebook

Generate and open the Jupyter notebook comparing structure-aware vs. fixed-size chunking and different retrieval modes:

```bash
python scripts/build_notebook.py
jupyter notebook experiments.ipynb
```

---

## Requirements

Contents of `requirements.txt`:

```text
pydantic>=2.7.0
chromadb>=0.5.0
rank-bm25>=0.2.2
sentence-transformers>=3.0.0
pypdf>=4.2.0
python-docx>=1.1.2
fpdf2>=2.7.9
cohere>=5.5.0
numpy>=1.26.0
pytest>=8.0.0
jupyter>=1.0.0
```