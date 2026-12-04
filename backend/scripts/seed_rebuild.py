"""Nạp dữ liệu mô phỏng Data/seeds/rebuild_seed.json vào DB của backend mới (idempotent: merge theo khóa chính).

Chạy: cd backend && ../venv/bin/python -m scripts.seed_rebuild
Mật khẩu "TODO(hash)" trong seed được thay bằng mật khẩu dev SEED_PASSWORD (mặc định Demo@123).
Không đụng medical_knowledge_chunks.
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime
from pathlib import Path
from uuid import UUID

from src.core.db import UnitOfWork
from src.core.security import hash_password
from src.modules.care.models import CareEpisode, CarePlan
from src.modules.identity.models import Patient, User

SEED = Path(__file__).resolve().parents[2] / "Data" / "seeds" / "rebuild_seed.json"
ORDER = [("users", User), ("patients", Patient), ("care_episodes", CareEpisode), ("care_plans", CarePlan)]


def _coerce(model, row: dict) -> dict:
    out = {}
    for k, v in row.items():
        col = model.__table__.columns.get(k)
        if col is None:
            continue
        try:
            py = col.type.python_type
        except NotImplementedError:
            py = None
        if v is not None and py is UUID:
            v = UUID(v)
        elif v is not None and py is datetime:
            v = datetime.fromisoformat(v.replace("Z", "+00:00"))
        elif v is not None and py is date:
            v = date.fromisoformat(v)
        out[k] = v
    return out


def main() -> None:
    data = json.loads(SEED.read_text(encoding="utf-8"))
    pw = hash_password(os.environ.get("SEED_PASSWORD", "Demo@123"))
    with UnitOfWork() as uow:
        for key, model in ORDER:
            for row in data.get(key, []):
                if key == "users" and row.get("mat_khau_bam") == "TODO(hash)":
                    row = {**row, "mat_khau_bam": pw}
                uow.session.merge(model(**_coerce(model, row)))
            uow.session.flush()
            print(f"{key}: {len(data.get(key, []))}")
        # Đăng ký chunk đã ingest thành tài liệu DA_DUYET (chỉ ghi knowledge_documents/links).
        from src.modules.knowledge import service as knowledge_service
        admin = next((UUID(u["ma"]) for u in data.get("users", []) if u.get("vai_tro") == "quan_tri_vien"), None)
        print("knowledge:", knowledge_service.register_existing_chunks(uow.session, nguoi_duyet=admin))


if __name__ == "__main__":
    main()
