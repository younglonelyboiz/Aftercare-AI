"""Conservative extractive grounding check for patient-facing RAG answers.

This is intentionally not a semantic entailment model: unsupported or paraphrased
sentences are rejected instead of being guessed safe.
"""

import re
import unicodedata
from typing import Any, Dict, List


CITATION_LINE = re.compile(
    r"(?im)^[ \t]*(?:[-*•]\s*|\d+[.)]\s*)?"
    r"(?:tài\s+liệu\s+tham\s+khảo|nguồn\s+tham\s+khảo|trích\s+dẫn)\s*:\s*(.+)$"
)
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")
_LEADING_MARKER = re.compile(r"^(?:[-*•]\s*|\d+[.)]\s*)")


def _normalize(sentence: str) -> str:
    value = unicodedata.normalize("NFC", sentence).strip()
    value = _LEADING_MARKER.sub("", value)
    value = re.sub(r"\s+", " ", value)
    return value.rstrip(".!? ").casefold()


def _sentences(text: str) -> List[str]:
    return [normalized for line in (text or "").splitlines()
            for part in _SENTENCE_BREAK.split(line.strip())
            if (normalized := _normalize(part))]


def is_extractively_grounded(answer: str, chunks: List[Dict[str, Any]], disclaimer: str = "") -> bool:
    """True only when each answer sentence equals a retrieved source sentence.

    Profile, user question, memory, citation and disclaimer are never evidence.
    The caller should use a safe fallback on False; this function does not
    determine clinical validity of the source itself.
    """
    if not chunks:
        return False
    citation_lines = [match.group(1) for line in (answer or "").splitlines()
                      if (match := CITATION_LINE.match(line.strip()))]
    cited_items = [item.strip().casefold() for value in citation_lines
                   for item in value.split(";")]
    known = {str(chunk.get("citation") or chunk.get("document_name") or "").strip().casefold()
             for chunk in chunks}
    # A valid citation must support its own claims. An invalid citation will
    # be replaced by the output guard, so all retrieved chunks remain eligible.
    eligible_chunks = (chunks if not cited_items or not all(item in known for item in cited_items)
                       else [chunk for chunk in chunks
                             if str(chunk.get("citation") or chunk.get("document_name") or "").strip().casefold()
                             in cited_items])
    evidence = {sentence for chunk in eligible_chunks
                for sentence in _sentences(str(chunk.get("content") or ""))}
    claims = [sentence for line in (answer or "").splitlines()
              if not CITATION_LINE.match(line.strip()) and line.strip() != disclaimer
              for sentence in _sentences(line)]
    return bool(evidence and claims) and all(claim in evidence for claim in claims)


__all__ = ["CITATION_LINE", "is_extractively_grounded"]
