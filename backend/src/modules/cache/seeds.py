"""Seed cache (docs/SO_DO_AGENT_FAQ_CACHE.md): L1 khớp nguyên văn + L2 ngữ nghĩa, chỉ chứa câu seed đã duyệt.

- ANSWER: câu kiến thức chung kèm câu trả lời đã duyệt (0 LLM).
- TEMPLATE / PLAN / ACTION: chỉ lưu mã `task_type` / `action_type`; dữ liệu luôn lấy mới từ tool ở mỗi lượt.
- L1 (`exact`): khóa = câu chuẩn hóa (cache.service.normalize). ACTION KHÔNG nạp vào L1 (câu thao tác luôn qua
  classify, vì dễ dính triệu chứng: "uống thuốc rồi mà vẫn khó thở").
- L2 (`semantic`): cosine bge-m3 >= CACHE_L2_THRESHOLD (0.82), chỉ so với entry thuộc loại mà intent cho phép:
  kiến thức chung -> ANSWER; cá nhân -> TEMPLATE / PLAN / ACTION. Với ANSWER còn qua Guard v3 (giống L2 cũ, cấu
  hình B1 của benchmark) để không trả câu lệch thực thể / cực tính.
- Không ghi: cache chỉ chứa nội dung seed, finalize không ghi câu trả lời mới. Không dùng bảng DB.
Mọi lỗi (embed, đọc file) -> MISS, không raise ra orchestrator.
"""
from __future__ import annotations

import json
import logging
import math
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Literal, Sequence

from src.modules.cache.service import normalize

log = logging.getLogger(__name__)

SEED_PATH = Path(__file__).resolve().parent / "seeds.json"
DEFAULT_THRESHOLD = 0.82  # CACHE_L2_THRESHOLD, đã chỉnh trên tập dev của cache benchmark

Kind = Literal["ANSWER", "TEMPLATE", "PLAN", "ACTION"]
PERSONAL_KINDS: tuple[Kind, ...] = ("TEMPLATE", "PLAN", "ACTION")
ANSWER_KINDS: tuple[Kind, ...] = ("ANSWER",)


@dataclass(frozen=True)
class SeedEntry:
    kind: Kind
    code: str  # seed_id (ANSWER) hoặc task_type / action_type
    question: str  # câu chuẩn hoặc một biến thể
    label: str = ""  # nhãn nút gợi ý
    answer: str = ""  # chỉ ANSWER
    citations: tuple[dict[str, Any], ...] = field(default_factory=tuple)


def load_seeds(path: Path = SEED_PATH) -> tuple[list[SeedEntry], list[str]]:
    """Đọc seeds.json -> (entry, danh sách mã cho menu gợi ý)."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    entries = [SeedEntry("ANSWER", a["code"], a["question"], label=a["question"], answer=a["answer"],
                         citations=tuple({"ref_id": c, "kind": "tai_lieu", "snippet": ""} for c in a.get("chunk_ids", ())))
               for a in raw.get("answers", [])]
    for p in raw.get("personal", []):
        entries += [SeedEntry(p["kind"], p["code"], q, label=p.get("label") or p["questions"][0])
                    for q in p["questions"]]
    return entries, list(raw.get("menu", []))


def _key(text: str) -> str:
    return normalize(text, "seed").text


def _unit(v: Sequence[float]) -> tuple[float, ...]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return tuple(x / n for x in v)


def _default_embed(text: str) -> list[float]:
    from src.modules.knowledge.service import embed

    return embed(text)


def _default_guard() -> Callable[[str, str], bool]:
    from src.modules.cache.guard import Guard, load_rules

    g = Guard(load_rules()["guard"])

    def check(q: str, seed: str) -> bool:
        ok, reasons = g.compare(q, seed)
        if not ok:
            # Không log câu người dùng (dữ liệu sức khỏe); chỉ log seed + trường lệch.
            log.info("seed cache L2: guard chặn seed=%r lệch=%s", seed, reasons)
        return ok

    return check


class SeedCache:
    def __init__(
        self,
        entries: Iterable[SeedEntry] | None = None,
        menu: Sequence[str] | None = None,
        *,
        enabled: bool = True,
        embed: Callable[[str], Sequence[float]] | None = None,
        threshold: float = DEFAULT_THRESHOLD,
        answer_guard: Callable[[str, str], bool] | None = None,
    ) -> None:
        if entries is None:
            entries, file_menu = load_seeds()
            menu = file_menu if menu is None else menu
        self._entries = list(entries)
        self._menu = list(menu or [])
        self._enabled = enabled
        self._embed = embed or _default_embed
        self._threshold = threshold
        self._answer_guard = answer_guard
        # L1: ACTION không nạp. Trùng khóa thì giữ entry đầu (thứ tự file).
        self._exact: dict[str, SeedEntry] = {}
        for e in self._entries:
            if e.kind != "ACTION":
                self._exact.setdefault(_key(e.question), e)
        self._vectors: list[tuple[float, ...]] | None = None
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return self._enabled

    # ------------------------------------------------------------------ L1
    def exact(self, text: str) -> SeedEntry | None:
        if not self._enabled:
            return None
        return self._exact.get(_key(text))

    # ------------------------------------------------------------------ L2
    def _seed_vectors(self) -> list[tuple[float, ...]]:
        """Nhúng câu seed một lần (lười), giữ trong bộ nhớ tiến trình."""
        with self._lock:
            if self._vectors is None:
                self._vectors = [_unit(self._embed(e.question)) for e in self._entries]
            return self._vectors

    def semantic(self, text: str, kinds: Sequence[Kind]) -> tuple[SeedEntry, float] | None:
        """Seed gần nhất trong các loại `kinds`; HIT nếu cosine >= ngưỡng, ngược lại None (MISS)."""
        if not self._enabled:
            return None
        try:
            q = _unit(self._embed(text))
            vectors = self._seed_vectors()
            ranked = sorted(((sum(a * b for a, b in zip(q, v)), e) for e, v in zip(self._entries, vectors)
                             if e.kind in kinds), key=lambda x: -x[0])
            for score, e in ranked:
                if score < self._threshold:
                    return None
                if e.kind == "ANSWER":
                    guard = self._answer_guard or _default_guard()
                    self._answer_guard = guard
                    if not guard(text, e.question):
                        continue  # lệch thực thể / cực tính: thử seed kế tiếp còn trên ngưỡng
                return e, float(score)
        except Exception as exc:
            log.warning("seed cache L2 lỗi, coi như MISS: %s", exc)
        return None

    # ------------------------------------------------------------- nút bấm
    def find(self, code: str, kind: Kind | None = None) -> SeedEntry | None:
        """Entry đầu tiên (câu chuẩn) của một mã."""
        return next((e for e in self._entries if e.code == code and (kind is None or e.kind == kind)), None)

    def faq(self) -> list[dict[str, str]]:
        """Bảng "Câu hỏi thường gặp": mỗi chip gửi đúng câu seed ANSWER (trúng L1)."""
        return [{"label": e.question, "text": e.question} for e in self._entries if e.kind == "ANSWER"]

    def menu(self) -> list[dict[str, str]]:
        """Menu thao tác khi câu cá nhân MISS. TEMPLATE / PLAN gửi câu seed (trúng L1); ACTION gửi action_type."""
        out = []
        for code in self._menu:
            e = self.find(code)
            if e is None:
                continue
            out.append({"label": e.label, "action_type": code} if e.kind == "ACTION"
                       else {"label": e.label, "text": e.question})
        return out
