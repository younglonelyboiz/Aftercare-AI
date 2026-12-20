"""Guard tất định + tiền lọc + Whitelist margin gate cho L2 cache (ADR-001, A16).

Port NGUYÊN VĂN từ `benchmarks/cache/rules.py` (VERSION `benchmark-rules-v4`) và logic
`Engine._check_whitelist` trong `benchmarks/cache/engine.py`. Không thay đổi hành vi.
Cấu hình (ví dụ whitelist, thực thể, mẫu cá nhân) nằm trong `whitelist.json`, sao chép từ
`benchmarks/cache/config.json`. Không phụ thuộc torch/numpy khi import.
"""
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

VERSION = 'benchmark-rules-v4'  # nguồn: benchmarks/cache/rules.py

_WORD_NUMBERS = {
    'mot': '1', 'hai': '2', 'ba': '3', 'bon': '4', 'nam': '5',
    'sau': '6', 'bay': '7', 'tam': '8', 'chin': '9', 'muoi': '10',
}
_TEENCODE_MAP = {
    'ko': 'khong',
    'khg': 'khong',
    'k': 'khong',
    'dc': 'duoc',
    'hok': 'khong',
}
_QUANTITY_UNITS = (
    r'mcg|mg|ml|nhat|vien|ong|lan|lieu|gio|phut|ngay|tuan|thang|nam|tuoi|do'
)
_DEFAULT_NON_NEGATED = (
    'tac dung khong mong muon',
    'phong tranh',
    'khong dang ke',
)
_DEFAULT_PASSIVE_DUOC_VERBS = (
    'kiem soat',
    'dieu tri',
    'cai thien',
    'bao quan',
    'chi dinh',
    'ke don',
    'duyet',
)


def normalize(text: str) -> str:
    """Chuẩn hóa chữ thường, bỏ dấu tiếng Việt và thay thế một số từ viết tắt/teencode phổ biến."""
    decomposed = unicodedata.normalize('NFD', text.lower()).replace('đ', 'd')
    stripped = ''.join(ch for ch in decomposed if not unicodedata.combining(ch))
    for word, replacement in _TEENCODE_MAP.items():
        stripped = re.sub(r'\b' + word + r'\b', replacement, stripped)
    return ' '.join(stripped.split())


def contains(text: str, phrase: str) -> bool:
    """Kiểm tra cụm từ xuất hiện theo ranh giới từ nguyên vẹn (không dính vào giữa từ khác)."""
    return re.search(r'(?<!\w)' + re.escape(normalize(phrase)) + r'(?!\w)', text) is not None


class Guard:
    """Bộ đối chiếu chữ ký tất định giữa câu hỏi mới và câu seed theo thực thể, hành động, lượng và cực tính."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def _match_taxonomy(self, text: str, taxonomy: Dict[str, List[str]]) -> List[str]:
        return sorted(
            name for name, aliases in taxonomy.items()
            if any(contains(text, alias) for alias in aliases)
        )

    def _extract_quantities_and_units(self, t: str, original: str) -> Tuple[List[str], List[str]]:
        """Chỉ trích xuất đơn vị/số lượng gắn với đơn vị y khoa hoặc thời gian để tránh bắt nhầm từ thường."""
        # Quy đổi số bằng chữ (vd "một liều", "ba ngày") trước khi khớp số-đơn vị.
        t_num = re.sub(
            rf'\b({"|".join(_WORD_NUMBERS)})\s+(lieu|lan|nhat|vien|ong|ngay|tuan|thang|nam|gio|phut)\b',
            lambda m: _WORD_NUMBERS[m.group(1)] + ' ' + m.group(2),
            t,
        )
        pattern = (
            rf'\b(\d+(?:[.,]\d+)?(?:\s*/\s*\d+(?:[.,]\d+)?)?)\s*({_QUANTITY_UNITS})\b'
            r'|(\d+(?:[.,]\d+)?)\s*(%)'
        )
        quantities: List[str] = []
        units = set()
        for num, unit, pct_num, pct_sym in re.findall(pattern, t_num):
            if pct_sym:
                quantities.append(pct_num.replace(',', '.') + '%')
                units.add('%')
                continue
            # Xem "1 lần" (dùng thuốc) và "1 liều" là tương đương khi không kèm chu kỳ /ngày, /tuần.
            unit_norm = 'dose' if unit in ('lan', 'lieu') else unit
            quantities.append(re.sub(r'\s+', '', num).replace(',', '.') + unit_norm)
            # Không biến "nhất" (so sánh hơn nhất) thành đơn vị liều "nhát".
            if unit == 'nhat' and re.search(r'\b\d+\s*nhất\b', original):
                continue
            units.add(unit_norm)

        for strict_unit in re.findall(r'\b(mcg|mg|ml)\b', t_num):
            units.add(strict_unit)
        return sorted(quantities), sorted(units)

    def _classify_question(self, t: str) -> str:
        """Phân loại mục đích câu hỏi (cách làm, lý do, liều lượng, cho phép...) theo thứ tự ưu tiên."""
        passive_verbs = self.config.get('passive_duoc_verbs', _DEFAULT_PASSIVE_DUOC_VERBS)
        if passive_verbs:
            passive_pat = '|'.join(re.escape(normalize(v)) for v in passive_verbs)
            # Tránh nhầm thể bị động ("được kiểm soát", "được điều trị") thành câu xin phép ("có được...").
            t = re.sub(rf'\bduoc\s+(?:{passive_pat})\b', 'passive_verb', t)

        regex_classes = self.config.get('question_class_patterns')
        if regex_classes:
            for name, patterns in regex_classes.items():
                if any(re.search(pat, t) for pat in patterns):
                    return name
            return 'unknown'

        return next(
            (name for name, phrases in self.config['question_classes'].items()
             if any(contains(t, phrase) for phrase in phrases)),
            'unknown',
        )

    def _is_negated(self, t: str, original: str) -> bool:
        """Nhận diện cực tính phủ định ngữ nghĩa, bỏ qua từ nghi vấn cuối câu và cụm cố định."""
        non_negated = self.config.get('non_negated_phrases', _DEFAULT_NON_NEGATED)
        pol_t = t
        for phrase in non_negated:
            pol_t = re.sub(r'\b' + re.escape(normalize(phrase)) + r'\b', ' ', pol_t)

        # Từ "không?" đứng cuối câu là dấu hỏi Yes/No, không phải câu phủ định.
        pol_t = re.sub(r'\bkhong\s*[?!.]*$', '', pol_t)
        pol_orig = re.sub(
            r'\btác dụng không mong muốn\b|\bphòng tránh\b|\bkhông đáng kể\b',
            ' ',
            original,
        )
        # Giữ dạng có dấu cho "chưa/đừng/chẳng/chả" để tránh va chạm "chứa/chưa", "dùng/đừng".
        return (
            any(contains(pol_t, p) for p in ('khong', 'tranh'))
            or bool(re.search(r'\b(?:chưa|chua|đừng|dung|chẳng|chang|chả|cha)\b', pol_orig))
        )

    def signature(self, text: str) -> Dict[str, Any]:
        """Trích xuất chữ ký cấu trúc gồm thực thể, hành động, định lượng, lớp câu hỏi và cực tính."""
        original = text.lower()
        t = normalize(text).replace('µg', 'mcg').replace('μg', 'mcg')
        quantities, units = self._extract_quantities_and_units(t, original)
        return {
            'entities': self._match_taxonomy(t, self.config['entities']),
            'actions': self._match_taxonomy(t, self.config.get('actions', {})),
            'populations': self._match_taxonomy(t, self.config.get('populations', {})),
            'conditions': self._match_taxonomy(t, self.config.get('conditions', {})),
            'quantities': quantities,
            'units': units,
            'question_class': self._classify_question(t),
            'negated': self._is_negated(t, original),
        }

    def compare(self, new: str, cached: str) -> Tuple[bool, List[str]]:
        """Trả về `(True, [])` nếu hai câu khớp mọi trường chữ ký; ngược lại trả về danh sách trường lệch."""
        sig_new = self.signature(new)
        sig_cached = self.signature(cached)
        reasons = [key for key in sig_new if sig_new[key] != sig_cached[key]]
        return not reasons, reasons


def prefilter(query: str, config: Dict[str, Any], token_count: int) -> Optional[str]:
    """Tiền lọc tất định trước khi tính embedding: chặn câu quá dài hoặc chứa dấu hiệu cá nhân."""
    if token_count > config['max_tokens']:
        return 'token_limit'

    # Che các từ có dấu không phải đại từ ("tối đa", "tới") trước khi bỏ dấu để không nhầm thành "tôi".
    masked = re.sub(r'(?i)\btối\s+(?:đa|thiểu|ưu)\b', 'toi_non_pronoun', query)
    masked = re.sub(r'(?i)\btới\b', 'toi_preposition', masked)
    normalized = normalize(masked)

    if any(re.search(pattern, normalized) for pattern in config['personal_patterns']):
        return 'personal_pattern'
    return None


# ---------------------------------------------------------------------------
# Whitelist margin gate — port từ Engine._check_whitelist (benchmarks/cache/engine.py)
# ---------------------------------------------------------------------------
import json  # noqa: E402
import math  # noqa: E402
from functools import lru_cache  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Callable, Sequence  # noqa: E402

_RULES_PATH = Path(__file__).with_name('whitelist.json')


@lru_cache
def load_rules() -> Dict[str, Any]:
    """Đọc `whitelist.json` (các mục `whitelist` và `guard`)."""
    return json.loads(_RULES_PATH.read_text(encoding='utf-8'))


def unit(vector: Sequence[float]) -> List[float]:
    """Chuẩn hóa L2 (benchmarks/cache/models.py::unit)."""
    values = [float(x) for x in vector]
    norm = math.sqrt(sum(x * x for x in values))
    if not values or not math.isfinite(norm) or norm == 0:
        raise ValueError('Invalid embedding')
    return [x / norm for x in values]


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine của hai vector đơn vị (benchmarks/cache/models.py::cosine)."""
    if len(a) != len(b):
        raise ValueError('Embedding dimension mismatch')
    return sum(x * y for x, y in zip(a, b))


class WhitelistGate:
    """Cổng margin: max cosine tới mẫu dương - max cosine tới mẫu âm >= `margin`.

    Vector của các mẫu được tính lười một lần (qua `embed`) rồi giữ trong RAM.
    """

    def __init__(self, embed: Callable[[str], Sequence[float]], config: Dict[str, Any] | None = None):
        self._embed = embed
        self.config = config if config is not None else load_rules()['whitelist']
        self._positive: List[List[float]] | None = None
        self._negative: List[List[float]] | None = None

    def _ensure(self) -> None:
        if self._positive is None:
            self._positive = [unit(self._embed(t)) for t in self.config['positive_examples']]
            self._negative = [unit(self._embed(t)) for t in self.config['negative_examples']]

    def margin(self, vector: Sequence[float]) -> float:
        self._ensure()
        v = unit(vector)
        pos = max(cosine(v, p) for p in self._positive)  # type: ignore[union-attr]
        neg = max(cosine(v, n) for n in self._negative)  # type: ignore[union-attr]
        return pos - neg

    def passes(self, vector: Sequence[float]) -> bool:
        return not self.margin(vector) < self.config['margin']
