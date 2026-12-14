import re
from pathlib import Path
from typing import List, Tuple, Dict, Any
import docx
from docx.oxml.text.paragraph import CT_P
from docx.oxml.table import CT_Tbl
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

from src.schemas import DocumentAccessPolicy, DocumentChunk


class StructureAwareChunker:
    """
    Parses Markdown, TXT, DOCX, and PDF documents while preserving structural hierarchy
    (heading paths) and keeping tables intact as atomic units.
    """

    def __init__(self, max_chunk_chars: int = 1200, min_chunk_chars: int = 80):
        self.max_chunk_chars = max_chunk_chars
        self.min_chunk_chars = min_chunk_chars

    def process_file(self, file_path: Path, policy: DocumentAccessPolicy) -> List[DocumentChunk]:
        """Entry point to parse a file and return structured DocumentChunk objects."""
        if not file_path.exists():
            raise FileNotFoundError(f"Document file not found: {file_path}")

        ext = file_path.suffix.lower()
        if ext in {".md", ".txt"}:
            blocks = self._parse_markdown_or_text(file_path.read_text(encoding="utf-8", errors="replace"))
        elif ext == ".docx":
            blocks = self._parse_docx(file_path)
        elif ext == ".pdf":
            blocks = self._parse_pdf(file_path)
        else:
            raise ValueError(f"Unsupported file format '{ext}' for file {file_path.name}")

        return self._build_chunks_from_blocks(blocks, policy)

    def _parse_markdown_or_text(self, text: str) -> List[Dict[str, Any]]:
        """
        Extracts ordered structural blocks: headings, paragraphs, and intact markdown tables.
        """
        lines = text.splitlines()
        blocks: List[Dict[str, Any]] = []
        paragraph_buffer: List[str] = []
        table_buffer: List[str] = []

        def flush_paragraph():
            if paragraph_buffer:
                content = "\n".join(paragraph_buffer).strip()
                if content:
                    blocks.append({"type": "paragraph", "text": content})
                paragraph_buffer.clear()

        def flush_table():
            if table_buffer:
                content = "\n".join(table_buffer).strip()
                if content:
                    blocks.append({"type": "table", "text": content})
                table_buffer.clear()

        heading_pattern = re.compile(r"^(#{1,6})\s+(.+)$")
        numbered_heading_pattern = re.compile(r"^(\d+(?:\.\d+)*)\s+([A-Z][A-Za-z0-9\s,&/-]{2,60})$")

        for line in lines:
            stripped = line.strip()

            # Detect Markdown pipe tables
            if stripped.startswith("|") and stripped.endswith("|"):
                flush_paragraph()
                table_buffer.append(stripped)
                continue
            else:
                flush_table()

            # Detect ATX Markdown headings (# Heading)
            md_match = heading_pattern.match(stripped)
            if md_match:
                flush_paragraph()
                level = len(md_match.group(1))
                title = md_match.group(2).strip()
                blocks.append({"type": "heading", "level": level, "text": title})
                continue

            # Detect numbered section headings in plain text (e.g., "1.2 Meal Allowance")
            num_match = numbered_heading_pattern.match(stripped)
            if num_match and not stripped.endswith("."):
                flush_paragraph()
                depth = num_match.group(1).count(".") + 1
                blocks.append({"type": "heading", "level": min(depth, 6), "text": stripped})
                continue

            if not stripped:
                flush_paragraph()
            else:
                paragraph_buffer.append(stripped)

        flush_table()
        flush_paragraph()
        return blocks

    def _parse_docx(self, file_path: Path) -> List[Dict[str, Any]]:
        """
        Iterates over DOCX body elements in exact document order so tables stay
        under their respective headings.
        """
        doc = docx.Document(str(file_path))
        blocks: List[Dict[str, Any]] = []

        for child in doc.element.body.iterchildren():
            if isinstance(child, CT_P):
                para = Paragraph(child, doc)
                text = para.text.strip()
                if not text:
                    continue

                style_name = (para.style.name or "").lower()
                if style_name.startswith("heading"):
                    # Extract heading level (e.g., "Heading 2" -> 2)
                    level_digits = re.findall(r"\d+", style_name)
                    level = int(level_digits[0]) if level_digits else 1
                    blocks.append({"type": "heading", "level": level, "text": text})
                elif style_name == "title":
                    blocks.append({"type": "heading", "level": 1, "text": text})
                else:
                    blocks.append({"type": "paragraph", "text": text})

            elif isinstance(child, CT_Tbl):
                table = Table(child, doc)
                md_table = self._docx_table_to_markdown(table)
                if md_table:
                    blocks.append({"type": "table", "text": md_table})

        return blocks

    @staticmethod
    def _docx_table_to_markdown(table: Table) -> str:
        """Converts a python-docx Table into a clean Markdown table string."""
        rows_text: List[str] = []
        for idx, row in enumerate(table.rows):
            cells = [re.sub(r"\s+", " ", cell.text.strip()) for cell in row.cells]
            if not any(cells):
                continue
            rows_text.append("| " + " | ".join(cells) + " |")
            if idx == 0:
                rows_text.append("| " + " | ".join(["---"] * len(cells)) + " |")
        return "\n".join(rows_text)

    def _parse_pdf(self, file_path: Path) -> List[Dict[str, Any]]:
        """
        Extracts text from PDF pages and applies structural heading detection.
        Handles empty/scanned pages gracefully.
        """
        reader = PdfReader(str(file_path))
        full_text_parts: List[str] = []

        for page in reader.pages:
            extracted = page.extract_text() or ""
            if extracted.strip():
                full_text_parts.append(extracted)

        if not full_text_parts:
            return []

        combined_text = "\n\n".join(full_text_parts)
        return self._parse_markdown_or_text(combined_text)

    def _build_chunks_from_blocks(
        self, blocks: List[Dict[str, Any]], policy: DocumentAccessPolicy
    ) -> List[DocumentChunk]:
        """
        Groups blocks under active heading paths while keeping tables intact
        and respecting max_chunk_chars for long prose sections.
        """
        heading_stack: List[Tuple[int, str]] = [(1, policy.title)]
        grouped_sections: List[Tuple[str, str]] = []  # (heading_path, content)

        current_text_parts: List[str] = []
        current_length = 0

        def current_path() -> str:
            return " > ".join(h[1] for h in heading_stack)

        def flush_current_section():
            nonlocal current_length
            if current_text_parts:
                combined = "\n\n".join(current_text_parts).strip()
                if combined:
                    grouped_sections.append((current_path(), combined))
                current_text_parts.clear()
                current_length = 0

        for block in blocks:
            b_type = block["type"]
            b_text = block["text"]

            if b_type == "heading":
                flush_current_section()
                level = block["level"]
                # Pop headings of equal or deeper level, keeping root title at index 0
                while len(heading_stack) > 1 and heading_stack[-1][0] >= level:
                    heading_stack.pop()
                # Avoid duplicating document title if level 1 matches policy.title
                if not (level == 1 and b_text.lower() == policy.title.lower()):
                    heading_stack.append((level, b_text))

            elif b_type == "table":
                # Keep tables completely intact; flush preceding prose first if needed
                if current_length + len(b_text) > self.max_chunk_chars and current_text_parts:
                    flush_current_section()
                current_text_parts.append(b_text)
                current_length += len(b_text)
                # Flush right after a table so subsequent paragraphs don't bloat it
                flush_current_section()

            elif b_type == "paragraph":
                if len(b_text) > self.max_chunk_chars:
                    # Split oversized paragraph on sentence boundaries while keeping heading path
                    flush_current_section()
                    for sub_part in self._split_long_paragraph(b_text):
                        grouped_sections.append((current_path(), sub_part))
                elif current_length + len(b_text) > self.max_chunk_chars and current_text_parts:
                    flush_current_section()
                    current_text_parts.append(b_text)
                    current_length = len(b_text)
                else:
                    current_text_parts.append(b_text)
                    current_length += len(b_text)

        flush_current_section()

        # Merge tiny trailing sections with the previous section under the same path if possible
        merged_sections: List[Tuple[str, str]] = []
        for path, text in grouped_sections:
            if (
                merged_sections
                and len(text) < self.min_chunk_chars
                and merged_sections[-1][0] == path
                and len(merged_sections[-1][1]) + len(text) <= self.max_chunk_chars
            ):
                prev_path, prev_text = merged_sections[-1]
                merged_sections[-1] = (prev_path, f"{prev_text}\n\n{text}")
            else:
                merged_sections.append((path, text))

        # Construct final DocumentChunk instances with deterministic sequential IDs
        allowed_role_strings = [role.value for role in policy.allowed_roles]
        chunks: List[DocumentChunk] = []

        for idx, (path, text) in enumerate(merged_sections, start=1):
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{policy.doc_id}:{idx}",
                    doc_id=policy.doc_id,
                    title=policy.title,
                    department=policy.department,
                    heading_path=path,
                    content=text,
                    allowed_roles=allowed_role_strings,
                    sensitivity=policy.sensitivity.value,
                )
            )

        return chunks

    def _split_long_paragraph(self, text: str) -> List[str]:
        """Splits an oversized prose block along sentence boundaries."""
        sentences = re.split(r"(?<=[.!?])\s+", text)
        parts: List[str] = []
        buf: List[str] = []
        buf_len = 0

        for sentence in sentences:
            if buf_len + len(sentence) > self.max_chunk_chars and buf:
                parts.append(" ".join(buf))
                buf = [sentence]
                buf_len = len(sentence)
            else:
                buf.append(sentence)
                buf_len += len(sentence)

        if buf:
            parts.append(" ".join(buf))
        return parts


def fixed_size_chunk_text(
    text: str, policy: DocumentAccessPolicy, chunk_size: int = 500, overlap: int = 50
) -> List[DocumentChunk]:
    """
    Baseline fixed-size sliding window chunker used in experiments.ipynb
    to benchmark against StructureAwareChunker.
    """
    allowed_role_strings = [role.value for role in policy.allowed_roles]
    chunks: List[DocumentChunk] = []
    start = 0
    idx = 1

    while start < len(text):
        end = min(start + chunk_size, len(text))
        slice_text = text[start:end].strip()
        if slice_text:
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{policy.doc_id}:fixed:{idx}",
                    doc_id=policy.doc_id,
                    title=policy.title,
                    department=policy.department,
                    heading_path=policy.title,
                    content=slice_text,
                    allowed_roles=allowed_role_strings,
                    sensitivity=policy.sensitivity.value,
                )
            )
            idx += 1
        start += max(1, chunk_size - overlap)

    return chunks