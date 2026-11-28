"""Conservative extractive grounding check for patient-facing RAG answers.

This is intentionally not a semantic entailment model: unsupported or paraphrased
sentences are rejected instead of being guessed safe.
"""

import re
import unicodedata
from typing import Any, Dict, List


_CITATION = re.compile(r"(?i)^(?:tài liệu tham khảo|nguồn tham khảo|trích dẫn)\s*:")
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
    evidence = {sentence for chunk in chunks
                for sentence in _sentences(str(chunk.get("content") or ""))}
    claims = [sentence for line in (answer or "").splitlines()
              if not _CITATION.match(_LEADING_MARKER.sub("", line.strip())) and line.strip() != disclaimer
              for sentence in _sentences(line)]
    return bool(evidence and claims) and all(claim in evidence for claim in claims)


__all__ = ["is_extractively_grounded"]
