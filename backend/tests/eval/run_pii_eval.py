"""Đo bộ che định danh (PII) mà LLMGateway áp dụng lên MỌI prompt trước khi gửi ra nhà cung cấp LLM.

Gateway gọi `default_pii_redactor.redact_text(prompt)` KHÔNG kèm hồ sơ, nên chỉ có các mẫu regex
(điện thoại, email, CCCD/CMND, mã BN, địa chỉ có từ khoá). Bộ ca tests/eval/pii/pii_cases.jsonl:
  - kind=pii: chuỗi trong must_remove KHÔNG được còn sau khi che (đo recall theo loại);
  - kind=clinical: chuỗi trong must_keep PHẢI còn (che nhầm số lâm sàng làm LLM trả lời sai).
Không gọi LLM. Chạy: cd backend && ../venv/bin/python -m tests.eval.run_pii_eval
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from src.modules.assistant.llm.pii_redactor import default_pii_redactor

HERE = Path(__file__).resolve().parent
CASES = HERE / "pii" / "pii_cases.jsonl"


def main() -> None:
    cases = [json.loads(l) for l in CASES.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows, by_type = [], defaultdict(lambda: [0, 0])
    for c in cases:
        out = default_pii_redactor.redact_text(c["message"])
        if c["kind"] == "pii":
            leaked = [s for s in c["must_remove"] if s in out]
            ok = not leaked
        else:
            leaked = [s for s in c["must_keep"] if s not in out]  # ở đây: số lâm sàng bị che nhầm
            ok = not leaked
        by_type[c["type"]][0] += ok
        by_type[c["type"]][1] += 1
        rows.append({**c, "redacted": out, "ok": ok, "problem": leaked})
        print(f"{c['id']:7} {c['type']:10} {'OK ' if ok else 'LỖI'} {out}")
    pii = [r for r in rows if r["kind"] == "pii"]
    cln = [r for r in rows if r["kind"] == "clinical"]
    summary = {"pii_cases": len(pii), "pii_fully_redacted": sum(r["ok"] for r in pii),
               "clinical_cases": len(cln), "clinical_unchanged": sum(r["ok"] for r in cln),
               "by_type": {t: f"{a}/{n}" for t, (a, n) in by_type.items()}}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    out = HERE / "results" / f"pii_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Đã ghi", out)


if __name__ == "__main__":
    main()
