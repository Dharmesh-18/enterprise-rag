from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, field_validator
import re


class UserRole(str, Enum):
    """Valid organizational roles. Any unknown role is rejected during validation."""
    INTERN = "intern"
    EMPLOYEE = "employee"
    MANAGER = "manager"
    FINANCE = "finance"
    HR = "hr"
    LEGAL = "legal"
    EXECUTIVE = "executive"


class SensitivityLevel(str, Enum):
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"


class DocumentAccessPolicy(BaseModel):
    """
    Access control metadata for each document.
    Fail-safe rule: If no access rules are declared, default to the most restrictive setting ('executive').
    """
    doc_id: str = Field(..., min_length=1, description="Unique document identifier, e.g., hr_travel_policy")
    title: str = Field(..., min_length=1, description="Human-readable document title")
    department: str = Field(default="general", description="Department: finance, hr, engineering, legal")
    sensitivity: SensitivityLevel = Field(default=SensitivityLevel.RESTRICTED)
    allowed_roles: List[UserRole] = Field(
        default_factory=lambda: [UserRole.EXECUTIVE],
        description="Defaults to the most restrictive role ('executive') if omitted."
    )

    @field_validator("allowed_roles", mode="before")
    @classmethod
    def ensure_non_empty_roles(cls, v):
        # Edge case: If an empty list [] is passed, enforce the most restrictive default
        if not v:
            return [UserRole.EXECUTIVE]
        return v


class DocumentChunk(BaseModel):
    """Data model representing a single structure-aware chunk."""
    chunk_id: str                 # e.g., "hr_travel_policy:4"
    doc_id: str                   # e.g., "hr_travel_policy"
    title: str                    # e.g., "Travel and Expense Policy"
    department: str
    heading_path: str             # e.g., "Travel Policy > Meals > Daily Limits"
    content: str                  # Actual text or serialized table content
    allowed_roles: List[str]      # Stored as string list for ChromaDB metadata filtering
    sensitivity: str

    @property
    def formatted_text_for_embedding(self) -> str:
        """
        Prepends document title and heading path to chunk content so both vector embeddings
        and BM25 keyword search preserve hierarchical context.
        """
        return f"Document: {self.title} | Section: {self.heading_path}\n{self.content}"


class Citation(BaseModel):
    """Verifiable source reference attached to claims in the final answer."""
    ref: int
    doc_id: str
    title: str
    chunk_id: str
    excerpt: str


class QAResponse(BaseModel):
    """Strict output contract matching the required JSON schema."""
    question: str
    user_role: str
    answer: str
    citations: List[Citation] = Field(default_factory=list)
    grounded: bool
    trace_id: str


class RetrievedChunkTrace(BaseModel):
    """Per-chunk retrieval scores recorded for debugging and observability."""
    chunk_id: str
    doc_id: str
    heading_path: str
    semantic_score: float
    bm25_score: float
    rrf_score: float
    excerpt: str


class ExecutionTrace(BaseModel):
    """End-to-end execution trace logged for every query."""
    trace_id: str
    timestamp_utc: str
    question: str
    user_role: str
    applied_access_filter: Dict[str, Any]
    retrieved_chunks: List[RetrievedChunkTrace]
    prompt_sent_to_llm: Optional[str]
    raw_llm_output: Optional[str]
    final_answer: str
    citations: List[Citation]
    grounded: bool
    latency_ms: Dict[str, float]


def validate_query_inputs(question: str, user_role: str) -> tuple[str, UserRole]:
    """
    Sanitizes and validates incoming query parameters.
    Handles empty strings, excessive query length, and invalid or spoofed roles.
    """
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question cannot be empty or whitespace.")

    cleaned_question = re.sub(r"\s+", " ", question.strip())
    if len(cleaned_question) > 1000:
        raise ValueError("Question exceeds maximum allowed length of 1000 characters.")

    if not isinstance(user_role, str) or not user_role.strip():
        raise ValueError("User role must be provided.")

    normalized_role = user_role.strip().lower()
    try:
        validated_role = UserRole(normalized_role)
    except ValueError:
        valid_options = [r.value for r in UserRole]
        raise ValueError(f"Invalid user_role '{user_role}'. Allowed roles: {valid_options}")

    return cleaned_question, validated_role