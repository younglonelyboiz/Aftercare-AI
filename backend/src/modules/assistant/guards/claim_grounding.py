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


_MARKDOWN = re.compile(r"^#+\s*|\*\*|__")  # tiêu đề markdown, chữ đậm: định dạng, không phải nội dung

# Vế trước dấu ":" / ";" chứa các từ này thì không được bỏ đi: nó mang phủ định, chống chỉ định hoặc điều kiện,
# bỏ đi là đổi nghĩa ("Chống chỉ định: dùng X" không được rút thành "dùng X").
_RISKY_PREFIX = re.compile(
    r"\b(?:chống chỉ định|không nên|không được|không dùng|cấm|thận trọng|cảnh báo|ngừng|tránh|nếu|khi|"
    r"trường hợp|trừ|ngoại trừ)\b")
_MIN_CLAUSE_WORDS = 4


def _normalize(sentence: str) -> str:
    value = unicodedata.normalize("NFC", sentence).strip()
    value = value.strip("|").strip()
    value = _LEADING_MARKER.sub("", value)
    value = _MARKDOWN.sub("", value).strip()
    value = re.sub(r"\s+", " ", value)
    return value.rstrip(".!? ").casefold()


def _sentences(text: str) -> List[str]:
    # Ô bảng markdown ("| a | b |") là các ý riêng: tách như xuống dòng.
    return [normalized for line in (text or "").splitlines()
            for cell in line.strip().strip("|").split("|")
            for part in _SENTENCE_BREAK.split(cell.strip())
            if (normalized := _normalize(part))]


def _clauses(sentence: str) -> List[str]:
    """Các đoạn nguyên văn LẤY TRỌN VẾ của một câu nguồn: bắt đầu ngay sau ":" hoặc ";" và kết thúc ở ";"
    hoặc cuối câu. Chỉ nhận khi phần bị bỏ phía trước không mang phủ định/điều kiện (_RISKY_PREFIX)
    và đoạn đủ dài. Không cho cắt giữa vế: cắt tuỳ ý có thể làm mất chữ "không" hay điều kiện đi kèm."""
    cuts = [m.end() for m in re.finditer(r"[:;]", sentence)]
    out = []
    for start in [0, *cuts]:
        if start and _RISKY_PREFIX.search(sentence[:start]):
            break  # các vế sau còn phụ thuộc phần phía trước
        ends = [c - 1 for c in cuts if c > start and sentence[c - 1] == ";"] + [len(sentence)]
        for end in ends:
            clause = sentence[start:end].strip(" :;").rstrip(".!? ")
            if clause and len(clause.split()) >= _MIN_CLAUSE_WORDS:
                out.append(clause)
    return out


def is_extractively_grounded(answer: str, chunks: List[Dict[str, Any]], disclaimer: str = "") -> bool:
    """True only when each answer sentence equals a retrieved source sentence, or a whole clause of one
    (after ":" / ";", see _clauses). Markdown markers (#, **, table pipes) are ignored on both sides.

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
    evidence = {clause for chunk in eligible_chunks
                for sentence in _sentences(str(chunk.get("content") or ""))
                for clause in [sentence, *_clauses(sentence)]}
    claims = [sentence for line in (answer or "").splitlines()
              if not CITATION_LINE.match(line.strip()) and line.strip() != disclaimer
              for sentence in _sentences(line)]
    return bool(evidence and claims) and all(claim in evidence for claim in claims)


# ---------------------------------------------------------------------------
# Mức 1: độ trùng từ. Cho phép diễn đạt lại, nhưng giữ cứng 3 thứ dễ làm đổi nghĩa:
# con số, phủ định, từ chỉ chiều (tăng/giảm, hơn/kém, ...).
# ---------------------------------------------------------------------------
_TOKEN = re.compile(r"\d+(?:[.,/]\d+)*%?|\w+", re.UNICODE)
_NUMBER = re.compile(r"\d+(?:[.,/]\d+)*")
_STOP = frozenset(
    "và hoặc hay là của cho với các những một được bị thì mà để khi này đó ở trong trên dưới từ đến tới "
    "nên cần có the bạn người bệnh nhân hen".split())
_NEGATION = frozenset("không chưa chẳng đừng cấm".split())
_DIRECTION = frozenset("tăng giảm hơn kém dễ khó cao thấp nặng nhẹ nhiều ít ngừng".split())
LEXICAL_MIN_RECALL = 0.7


def _tokens(text: str) -> List[str]:
    return _TOKEN.findall(unicodedata.normalize("NFC", text).casefold())


def _numbers(tokens: List[str]) -> set:
    return {m.group(0).replace(",", ".") for t in tokens for m in _NUMBER.finditer(t)}


def _claim_supported(claim: List[str], source: List[str]) -> bool:
    src = set(source)
    content = [t for t in claim if t not in _STOP]
    if not content:
        return True
    recall = sum(t in src for t in content) / len(content)
    if recall < LEXICAL_MIN_RECALL:
        return False
    if not _numbers(claim) <= _numbers(source):
        return False
    if bool(_NEGATION & set(claim)) != bool(_NEGATION & src):
        return False
    return (_DIRECTION & set(claim)) <= src


def is_lexically_grounded(answer: str, chunks: List[Dict[str, Any]], disclaimer: str = "") -> bool:
    """Mỗi câu trả lời phải có một câu nguồn (hoặc 2 câu liền nhau) phủ ≥ LEXICAL_MIN_RECALL từ nội dung của nó,
    và không thêm số, phủ định hay từ chỉ chiều không có trong nguồn đó."""
    if not chunks:
        return False
    windows: List[List[str]] = []
    for chunk in chunks:
        sents = [_tokens(s) for s in _sentences(str(chunk.get("content") or ""))]
        windows += sents + [a + b for a, b in zip(sents, sents[1:])]
    claims = [sentence for line in (answer or "").splitlines()
              if not CITATION_LINE.match(line.strip()) and line.strip() != disclaimer
              for sentence in _sentences(line)]
    return bool(windows and claims) and all(
        any(_claim_supported(_tokens(c), w) for w in windows) for c in claims)


__all__ = ["CITATION_LINE", "is_extractively_grounded", "is_lexically_grounded"]
