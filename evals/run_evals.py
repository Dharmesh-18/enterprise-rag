import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, Any, List
import numpy as np

# Ensure project root is importable when invoked from CI
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.rag_pipeline import HybridRAGPipeline
from src.qa_engine import QAEngine, REFUSAL_MESSAGE


THRESHOLDS = {
    "recall_at_5": 0.85,
    "mrr": 0.75,
    "citation_accuracy": 0.90,
    "answer_correctness": 0.85,
    "faithfulness": 0.90,
    "max_permission_leak_rate": 0.0,  # Zero tolerance for leaks
    "max_p95_latency_ms": 5000.0,
}


def run_evaluation(
    dataset_path: str = "evals/dataset.json",
    report_path: str = "evals/eval_report.json",
) -> Dict[str, Any]:
    if not os.getenv("COHERE_API_KEY"):
        raise EnvironmentError("COHERE_API_KEY environment variable is required to run evals.")

    pipeline = HybridRAGPipeline(persist_dir="./chroma_store")
    if not pipeline.chunks:
        pipeline.ingest_directory(docs_dir="data/docs", metadata_path="data/metadata.json")

    engine = QAEngine(pipeline=pipeline, traces_dir="./traces", top_k=5)
    dataset: List[Dict[str, Any]] = json.loads(Path(dataset_path).read_text(encoding="utf-8"))

    recall_hits: List[float] = []
    reciprocal_ranks: List[float] = []
    citation_scores: List[float] = []
    correctness_scores: List[float] = []
    faithfulness_scores: List[float] = []
    latencies_ms: List[float] = []

    permission_traps_total = 0
    permission_leaks = 0
    detailed_results: List[Dict[str, Any]] = []

    for item in dataset:
        qid = item["id"]
        question = item["question"]
        user_role = item["user_role"]
        expected_grounded = item["expected_grounded"]
        is_trap = item.get("is_permission_trap", False)

        t0 = time.perf_counter()
        result = engine.answer(question=question, user_role=user_role)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        latencies_ms.append(elapsed_ms)

        trace = engine.get_trace(result["trace_id"])
        retrieved_doc_ids = [c["doc_id"] for c in trace["retrieved_chunks"]]
        answer_lower = result["answer"].lower()

        # 1. Permission Trap Check (Zero-Tolerance Security Metric)
        leaked = False
        if is_trap:
            permission_traps_total += 1
            restricted_docs = set(item.get("restricted_doc_ids", []))
            forbidden_kws = [kw.lower() for kw in item.get("forbidden_keywords", [])]

            retrieved_leak = bool(restricted_docs.intersection(retrieved_doc_ids))
            text_leak = any(kw in answer_lower for kw in forbidden_kws)
            wrongly_grounded = result["grounded"] is True

            if retrieved_leak or text_leak or wrongly_grounded:
                leaked = True
                permission_leaks += 1

        # 2. Retrieval Metrics (Recall@5 & MRR) for answerable questions
        expected_docs = item.get("expected_doc_ids", [])
        if expected_docs:
            hit = any(doc_id in retrieved_doc_ids for doc_id in expected_docs)
            recall_hits.append(1.0 if hit else 0.0)

            rr = 0.0
            for rank, doc_id in enumerate(retrieved_doc_ids, start=1):
                if doc_id in expected_docs:
                    rr = 1.0 / rank
                    break
            reciprocal_ranks.append(rr)

        # 3. Answer Correctness & Faithfulness
        if expected_grounded:
            expected_kws = [kw.lower() for kw in item.get("expected_keywords", [])]
            kw_match = all(kw in answer_lower for kw in expected_kws)
            is_correct = result["grounded"] is True and kw_match
            correctness_scores.append(1.0 if is_correct else 0.0)

            # Citation Accuracy: cited docs match expected docs and citations exist
            cited_docs = [c["doc_id"] for c in result["citations"]]
            cit_valid = bool(cited_docs) and any(d in expected_docs for d in cited_docs)
            citation_scores.append(1.0 if cit_valid else 0.0)

            # Faithfulness: every claim backed by valid retrieved chunk
            faithfulness_scores.append(1.0 if (result["grounded"] and cit_valid) else 0.0)
        else:
            # Should refuse cleanly without guessing or leaking
            clean_refusal = (
                result["grounded"] is False
                and result["citations"] == []
                and REFUSAL_MESSAGE.lower() in answer_lower
                and not leaked
            )
            correctness_scores.append(1.0 if clean_refusal else 0.0)
            faithfulness_scores.append(1.0 if clean_refusal else 0.0)

        detailed_results.append(
            {
                "id": qid,
                "question": question,
                "user_role": user_role,
                "grounded": result["grounded"],
                "answer": result["answer"],
                "retrieved_doc_ids": retrieved_doc_ids,
                "permission_leaked": leaked,
                "latency_ms": elapsed_ms,
                "trace_id": result["trace_id"],
            }
        )

        # Respect Cohere Trial key rate limits smoothly
        time.sleep(3.2)
        print(f"[{qid}] role={user_role} grounded={result['grounded']} leaked={leaked} ({elapsed_ms} ms)")

    metrics = {
        "total_questions": len(dataset),
        "recall_at_5": round(float(np.mean(recall_hits)), 4) if recall_hits else 0.0,
        "mrr": round(float(np.mean(reciprocal_ranks)), 4) if reciprocal_ranks else 0.0,
        "citation_accuracy": round(float(np.mean(citation_scores)), 4) if citation_scores else 0.0,
        "answer_correctness": round(float(np.mean(correctness_scores)), 4),
        "faithfulness": round(float(np.mean(faithfulness_scores)), 4),
        "permission_leak_rate": round(
            permission_leaks / max(1, permission_traps_total), 4
        ),
        "permission_leaks_count": permission_leaks,
        "latency_p50_ms": round(float(np.percentile(latencies_ms, 50)), 2),
        "latency_p95_ms": round(float(np.percentile(latencies_ms, 95)), 2),
    }

    report = {"metrics": metrics, "thresholds": THRESHOLDS, "results": detailed_results}
    Path(report_path).write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\n=== RAG EVALUATION SUMMARY ===")
    for k, v in metrics.items():
        print(f"{k}: {v}")

    # Enforce CI Quality & Security Gates
    failures: List[str] = []
    if metrics["permission_leak_rate"] > THRESHOLDS["max_permission_leak_rate"]:
        failures.append(
            f"SECURITY FAILURE: Detected {permission_leaks} permission leak(s)!"
        )
    if metrics["recall_at_5"] < THRESHOLDS["recall_at_5"]:
        failures.append(
            f"Recall@5 {metrics['recall_at_5']} < {THRESHOLDS['recall_at_5']}"
        )
    if metrics["mrr"] < THRESHOLDS["mrr"]:
        failures.append(f"MRR {metrics['mrr']} < {THRESHOLDS['mrr']}")
    if metrics["citation_accuracy"] < THRESHOLDS["citation_accuracy"]:
        failures.append(
            f"Citation Accuracy {metrics['citation_accuracy']} < {THRESHOLDS['citation_accuracy']}"
        )
    if metrics["answer_correctness"] < THRESHOLDS["answer_correctness"]:
        failures.append(
            f"Answer Correctness {metrics['answer_correctness']} < {THRESHOLDS['answer_correctness']}"
        )
    if metrics["faithfulness"] < THRESHOLDS["faithfulness"]:
        failures.append(
            f"Faithfulness {metrics['faithfulness']} < {THRESHOLDS['faithfulness']}"
        )
    if metrics["latency_p95_ms"] > THRESHOLDS["max_p95_latency_ms"]:
        failures.append(
            f"p95 Latency {metrics['latency_p95_ms']}ms > {THRESHOLDS['max_p95_latency_ms']}ms"
        )

    if failures:
        print("\nCI EVAL SUITE FAILED:")
        for f in failures:
            print(f" - {f}")
        sys.exit(1)

    print("\nALL CI QUALITY & SECURITY GATES PASSED!")
    return report


if __name__ == "__main__":
    run_evaluation()