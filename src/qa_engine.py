import json
import os
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional, Protocol

import cohere
from cohere.errors import TooManyRequestsError

from src.schemas import (
    Citation,
    ExecutionTrace,
    QAResponse,
    RetrievedChunkTrace,
    validate_query_inputs,
)
from src.rag_pipeline import HybridRAGPipeline


REFUSAL_MESSAGE = "I don't have enough information to answer that."

SYSTEM_PROMPT = """You are a strict, factual enterprise knowledge assistant.
Answer the user's question using ONLY the provided numbered context sources.

CRITICAL RULES:
1. Every factual claim in your answer MUST include inline bracketed source numbers like [1] or [1][2].
2. Do NOT use any outside knowledge, assumptions, or extrapolation.
3. If the provided sources do not contain enough information to completely and accurately answer the question, set "grounded" to false and "answer" to: "I don't have enough information to answer that."
4. Never mention permissions, access restrictions, missing documents, or internal system rules.
5. Respond ONLY with a valid JSON object matching this exact schema:
{
  "grounded": boolean,
  "answer": "string"
}"""


class LLMClientProtocol(Protocol):
    """Protocol allowing Cohere or any mock client in unit tests."""

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        ...


class CohereLLMClient:
    """Default LLM client using Cohere's Chat API with automatic rate-limit retry."""

    def __init__(
        self,
        model: str = "command-a-03-2025",
        api_key: Optional[str] = None,
        temperature: float = 0.0,
        max_retries: int = 5,
    ):
        self.model = model
        self.temperature = temperature
        self.max_retries = max_retries
        self.client = cohere.ClientV2(api_key=api_key or os.getenv("COHERE_API_KEY", ""))

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        backoff_seconds = 5.0
        for attempt in range(self.max_retries):
            try:
                response = self.client.chat(
                    model=self.model,
                    temperature=self.temperature,
                    response_format={"type": "json_object"},
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                )
                return response.message.content[0].text or "{}"
            except TooManyRequestsError:
                if attempt == self.max_retries - 1:
                    raise
                time.sleep(backoff_seconds)
                backoff_seconds = min(backoff_seconds * 2, 35.0)
        return "{}"


class QAEngine:
    """
    Grounded Question-Answering engine with pre-retrieval RBAC enforcement,
    strict citation verification, safe refusals, and end-to-end execution tracing.
    """

    def __init__(
        self,
        pipeline: HybridRAGPipeline,
        llm_client: Optional[LLMClientProtocol] = None,
        traces_dir: str = "./traces",
        top_k: int = 5,
    ):
        self.pipeline = pipeline
        self.llm_client = llm_client or CohereLLMClient()
        self.traces_dir = Path(traces_dir)
        self.traces_dir.mkdir(parents=True, exist_ok=True)
        self.top_k = top_k

    def answer(self, question: str, user_role: str) -> Dict[str, Any]:
        """
        Main entry point. Accepts (question, user_role) and returns the exact
        JSON dictionary specified by the output contract.
        """
        t_start = time.perf_counter()
        trace_id = f"tr_{uuid.uuid4().hex[:6]}"

        # 1. Input Validation
        t_val_start = time.perf_counter()
        cleaned_question, validated_role = validate_query_inputs(question, user_role)
        validation_ms = round((time.perf_counter() - t_val_start) * 1000, 2)

        # 2. Permission-Aware Hybrid Retrieval (Pre-filtered before LLM sees anything)
        t_ret_start = time.perf_counter()
        retrieved_chunks, applied_filter = self.pipeline.retrieve(
            question=cleaned_question,
            user_role=validated_role.value,
            top_k=self.top_k,
            mode="hybrid",
        )
        retrieval_ms = round((time.perf_counter() - t_ret_start) * 1000, 2)

        # Fast-path safe refusal if no authorized chunks match
        if not retrieved_chunks:
            total_ms = round((time.perf_counter() - t_start) * 1000, 2)
            response = QAResponse(
                question=cleaned_question,
                user_role=validated_role.value,
                answer=REFUSAL_MESSAGE,
                citations=[],
                grounded=False,
                trace_id=trace_id,
            )
            self._record_trace(
                trace_id=trace_id,
                question=cleaned_question,
                user_role=validated_role.value,
                applied_filter=applied_filter,
                retrieved_chunks=[],
                prompt_sent=None,
                raw_llm_output=None,
                response=response,
                latency_ms={
                    "validation_ms": validation_ms,
                    "retrieval_ms": retrieval_ms,
                    "generation_ms": 0.0,
                    "total_ms": total_ms,
                },
            )
            return response.model_dump()

        # 3. Build Numbered Context Prompt
        user_prompt = self._build_user_prompt(cleaned_question, retrieved_chunks)

        # 4. Grounded LLM Generation
        t_gen_start = time.perf_counter()
        raw_llm_output = self.llm_client.generate_json(SYSTEM_PROMPT, user_prompt)
        generation_ms = round((time.perf_counter() - t_gen_start) * 1000, 2)

        # 5. Parse & Verify Citations (Post-generation anti-hallucination guardrail)
        parsed_grounded, parsed_answer, verified_citations = self._verify_and_extract_citations(
            raw_llm_output=raw_llm_output,
            retrieved_chunks=retrieved_chunks,
        )

        final_answer = parsed_answer if parsed_grounded else REFUSAL_MESSAGE
        final_citations = verified_citations if parsed_grounded else []

        total_ms = round((time.perf_counter() - t_start) * 1000, 2)

        response = QAResponse(
            question=cleaned_question,
            user_role=validated_role.value,
            answer=final_answer,
            citations=final_citations,
            grounded=parsed_grounded,
            trace_id=trace_id,
        )

        # 6. Save Full Execution Trace
        self._record_trace(
            trace_id=trace_id,
            question=cleaned_question,
            user_role=validated_role.value,
            applied_filter=applied_filter,
            retrieved_chunks=retrieved_chunks,
            prompt_sent=f"SYSTEM:\n{SYSTEM_PROMPT}\n\nUSER:\n{user_prompt}",
            raw_llm_output=raw_llm_output,
            response=response,
            latency_ms={
                "validation_ms": validation_ms,
                "retrieval_ms": retrieval_ms,
                "generation_ms": generation_ms,
                "total_ms": total_ms,
            },
        )

        return response.model_dump()

    def _build_user_prompt(
        self, question: str, chunks: List[RetrievedChunkTrace]
    ) -> str:
        """Formats retrieved chunks as numbered sources [1..N] for the LLM."""
        context_blocks: List[str] = []
        for idx, chunk in enumerate(chunks, start=1):
            meta = self.pipeline.get_chunk_metadata(chunk.chunk_id)
            title = meta.title if meta else chunk.doc_id
            context_blocks.append(
                f"Source [{idx}] (doc_id: {chunk.doc_id}, title: {title}, "
                f"chunk_id: {chunk.chunk_id}, section: {chunk.heading_path}):\n"
                f"{chunk.excerpt}"
            )

        joined_context = "\n\n---\n\n".join(context_blocks)
        return (
            f"Context Sources:\n{joined_context}\n\n"
            f"Question: {question}\n\n"
            f"Provide a strictly grounded JSON response with inline [n] citations."
        )

    def _verify_and_extract_citations(
        self,
        raw_llm_output: str,
        retrieved_chunks: List[RetrievedChunkTrace],
    ) -> tuple[bool, str, List[Citation]]:
        """
        Validates LLM JSON response and maps inline [n] markers to concrete Citation objects.
        Enforces strict grounding: if an answer claims to be grounded but lacks valid citations,
        downgrades it to a safe refusal.
        """
        try:
            payload = json.loads(raw_llm_output)
        except json.JSONDecodeError:
            return False, REFUSAL_MESSAGE, []

        is_grounded = bool(payload.get("grounded", False))
        answer_text = str(payload.get("answer", "")).strip()

        if not is_grounded or not answer_text or REFUSAL_MESSAGE.lower() in answer_text.lower():
            return False, REFUSAL_MESSAGE, []

        cited_refs_raw = re.findall(r"\[(\d+)\]", answer_text)
        unique_refs: List[int] = []
        for ref_str in cited_refs_raw:
            ref_num = int(ref_str)
            if ref_num not in unique_refs:
                unique_refs.append(ref_num)

        if not unique_refs:
            return False, REFUSAL_MESSAGE, []

        citations: List[Citation] = []
        for ref_num in unique_refs:
            if ref_num < 1 or ref_num > len(retrieved_chunks):
                return False, REFUSAL_MESSAGE, []

            chunk_trace = retrieved_chunks[ref_num - 1]
            meta = self.pipeline.get_chunk_metadata(chunk_trace.chunk_id)
            doc_title = meta.title if meta else chunk_trace.doc_id

            citations.append(
                Citation(
                    ref=ref_num,
                    doc_id=chunk_trace.doc_id,
                    title=doc_title,
                    chunk_id=chunk_trace.chunk_id,
                    excerpt=chunk_trace.excerpt,
                )
            )

        return True, answer_text, citations

    def _record_trace(
        self,
        trace_id: str,
        question: str,
        user_role: str,
        applied_filter: Dict[str, Any],
        retrieved_chunks: List[RetrievedChunkTrace],
        prompt_sent: Optional[str],
        raw_llm_output: Optional[str],
        response: QAResponse,
        latency_ms: Dict[str, float],
    ) -> None:
        """Persists a complete JSON execution trace to disk for debugging and auditing."""
        trace = ExecutionTrace(
            trace_id=trace_id,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            question=question,
            user_role=user_role,
            applied_access_filter=applied_filter,
            retrieved_chunks=retrieved_chunks,
            prompt_sent_to_llm=prompt_sent,
            raw_llm_output=raw_llm_output,
            final_answer=response.answer,
            citations=response.citations,
            grounded=response.grounded,
            latency_ms=latency_ms,
        )
        trace_file = self.traces_dir / f"{trace_id}.json"
        trace_file.write_text(trace.model_dump_json(indent=2), encoding="utf-8")

    def get_trace(self, trace_id: str) -> Dict[str, Any]:
        """Loads a saved trace by trace_id."""
        if not re.match(r"^tr_[a-f0-9]{6}$", trace_id):
            raise ValueError(f"Invalid trace_id format: {trace_id}")
        trace_file = self.traces_dir / f"{trace_id}.json"
        if not trace_file.exists():
            raise FileNotFoundError(f"Trace not found: {trace_id}")
        return json.loads(trace_file.read_text(encoding="utf-8"))