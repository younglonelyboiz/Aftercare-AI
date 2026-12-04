"""Public API của screening (A06). LLM không quyết định ket_qua; engine tất định."""
from __future__ import annotations

from contextlib import contextmanager
from uuid import UUID

from sqlalchemy.orm import Session

from src.core.db import UnitOfWork
from src.core.errors import NotFound
from src.core.security import AuthContext
from src.modules.care import service as care_service
from src.modules.cases import service as cases_service
from src.modules.identity import policy
from src.modules.screening import engine
from src.modules.screening import repository as repo


@contextmanager
def _scope(session: Session | None):
    if session is not None:
        yield session
    else:
        with UnitOfWork() as uow:
            yield uow.session


def _result_dict(row, guidance: dict | None = None) -> dict:
    return {"id": row.ma, "ma_observation": row.ma_observation, "lan_danh_gia": row.lan_danh_gia,
            "ket_qua": row.ket_qua, "rule_version": row.rule_version, "ly_do": row.ly_do,
            "rule_ids": [m["id"] for m in (row.ly_do or {}).get("quy_tac", [])],
            "huong_dan_khan": row.huong_dan_khan, "huong_dan": guidance}


def screen_observation(session: Session, *, ma_observation: UUID, ma_dot: UUID, ma_ke_hoach: UUID | None,
                       du_lieu: dict) -> dict:
    """Sàng lọc một observation (nội bộ, không kiểm quyền: observation.service đã kiểm).

    Idempotent: đã có kết quả thì trả lại. DO/VANG -> mở hồ sơ (care_cases) khóa `screen:{id}`.
    """
    existing = repo.get_latest_for_observation(session, ma_observation)
    plan_row = care_service.get_active_plan_internal(session, ma_dot)
    plan = plan_row["noi_dung"] if plan_row else None
    if existing is not None:
        return _result_dict(existing, engine.guidance(existing.ket_qua, plan))

    history = repo.history_for_episode(session, ma_dot, exclude_observation=ma_observation)
    outcome = engine.evaluate(du_lieu, plan, history)
    guide = engine.guidance(outcome.ket_qua, plan)
    row = repo.add_result(
        session, ma_observation=ma_observation, lan_danh_gia=repo.next_round(session, ma_observation),
        rule_version=outcome.rule_version, ket_qua=outcome.ket_qua, ly_do=outcome.to_ly_do(),
        huong_dan_khan="\n".join(guide["cac_buoc"]) if outcome.ket_qua in ("DO", "VANG") else None)
    if guide["mo_ho_so"]:
        cases_service.open_from_screening(
            session, ma_dot=ma_dot, ma_sang_loc=row.ma, loai_viec=guide["mo_ho_so"]["loai_viec"],
            uu_tien=guide["mo_ho_so"]["uu_tien"], huong_dan=row.huong_dan_khan)
    return _result_dict(row, guide)


def get_result(ctx: AuthContext, ma_observation: UUID, session: Session | None = None) -> dict:
    with _scope(session) as s:
        obs = repo.observation_scope(s, ma_observation)
        if obs is None:
            raise NotFound("Không tìm thấy phiếu.")
        ep = care_service.get_episode_info(s, obs["ma_dot"])
        policy.ensure_can_read_episode(ctx, ma_benh_nhan=ep["ma_benh_nhan"], ma_bac_si_phu_trach=ep["ma_bac_si_phu_trach"])
        row = repo.get_latest_for_observation(s, ma_observation)
        if row is None:
            raise NotFound("Chưa sàng lọc xong.")
        return _result_dict(row)


def backfill_missing(session: Session, limit: int = 100) -> int:
    """W03: sàng lọc bù các observation chưa có kết quả. Trả số bản ghi đã xử lý."""
    n = 0
    for o in repo.unscreened_observations(session, limit):
        screen_observation(session, ma_observation=o["ma"], ma_dot=o["ma_dot"], ma_ke_hoach=o["ma_ke_hoach"],
                           du_lieu=o["du_lieu"])
        n += 1
    return n


def rescreen(ctx: AuthContext, ma_observation: UUID, session: Session | None = None) -> dict:
    """Đánh giá lại cùng một observation (lan_danh_gia + 1) với kế hoạch/lịch sử hiện tại; giữ nguyên các lần trước.
    Chỉ điều dưỡng hoặc bác sĩ phụ trách đợt. Chỉ mở hồ sơ mới khi kết quả đổi sang DO/VANG khác lần trước
    (không tự đóng hồ sơ đang mở)."""
    with _scope(session) as s:
        obs = repo.observation_scope(s, ma_observation)
        if obs is None:
            raise NotFound("Không tìm thấy phiếu.")
        ep = care_service.get_episode_info(s, obs["ma_dot"])
        if ctx.role == "bac_si":
            policy.ensure_attending_doctor(ctx, ma_bac_si_phu_trach=ep["ma_bac_si_phu_trach"])
        else:
            policy.ensure_role(ctx, "dieu_duong")
        prev = repo.get_latest_for_observation(s, ma_observation)
        if prev is None:
            raise NotFound("Chưa sàng lọc lần đầu; không thể đánh giá lại.")
        plan_row = care_service.get_active_plan_internal(s, obs["ma_dot"])
        plan = plan_row["noi_dung"] if plan_row else None
        outcome = engine.evaluate(obs["du_lieu"], plan, repo.history_for_episode(s, obs["ma_dot"], exclude_observation=ma_observation))
        guide = engine.guidance(outcome.ket_qua, plan)
        row = repo.add_result(
            s, ma_observation=ma_observation, lan_danh_gia=repo.next_round(s, ma_observation),
            rule_version=outcome.rule_version, ket_qua=outcome.ket_qua, ly_do=outcome.to_ly_do(),
            huong_dan_khan="\n".join(guide["cac_buoc"]) if outcome.ket_qua in ("DO", "VANG") else None)
        if guide["mo_ho_so"] and outcome.ket_qua != prev.ket_qua:
            cases_service.open_from_screening(
                s, ma_dot=obs["ma_dot"], ma_sang_loc=row.ma, loai_viec=guide["mo_ho_so"]["loai_viec"],
                uu_tien=guide["mo_ho_so"]["uu_tien"], huong_dan=row.huong_dan_khan)
        return _result_dict(row, guide)
