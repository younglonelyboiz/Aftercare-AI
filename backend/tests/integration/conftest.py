"""Hạ tầng integration test: DB riêng `aftercare_rebuild_test`, migrate + seed, dọn dữ liệu sau mỗi test.

AN TOÀN: chỉ làm việc với DB `aftercare_rebuild_test`. Không bao giờ đụng aftercare_db / aftercare_rebuild.
Bảng medical_knowledge_chunks không bao giờ bị TRUNCATE.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from uuid import UUID

import pytest

TEST_DB = "aftercare_rebuild_test"
SOURCE_DB = "aftercare_rebuild"
PROTECTED = {"medical_knowledge_chunks", "alembic_version"}
BACKEND = Path(__file__).resolve().parents[2]

# Phải đặt trước khi src.core.config được dùng để dựng engine.
os.environ["REBUILD_POSTGRES_DB"] = TEST_DB
os.environ.pop("DATABASE_URL", None)

PATIENT_AN = UUID("00000000-0000-0000-0000-000000001001")    # plan: pef nền null, thuốc khi_can
PATIENT_MAI = UUID("00000000-0000-0000-0000-000000001002")   # plan: pef 280, symbicort theo_lich + ventolin
USER_AN = UUID("00000000-0000-0000-0000-000000000101")
USER_MAI = UUID("00000000-0000-0000-0000-000000000102")
DOT_AN = UUID("00000000-0000-0000-0000-000000002001")
DOT_MAI = UUID("00000000-0000-0000-0000-000000002002")
NURSE_HA = UUID("00000000-0000-0000-0000-000000000201")
NURSE_TUAN = UUID("00000000-0000-0000-0000-000000000202")
DOCTOR_HUY = UUID("00000000-0000-0000-0000-000000000301")


def pytest_collection_modifyitems(config, items):
    for item in items:
        if "tests/integration" in str(item.fspath).replace("\\", "/"):
            item.add_marker(pytest.mark.integration)
        if "slow" in item.keywords and os.environ.get("RUN_SLOW") != "1":
            item.add_marker(pytest.mark.skip(reason="slow: đặt RUN_SLOW=1 để chạy"))


def _admin_conn():
    import psycopg2
    from src.core.config import get_settings
    s = get_settings()
    conn = psycopg2.connect(host=s.POSTGRES_HOST, port=s.POSTGRES_PORT, user=s.POSTGRES_USER,
                            password=s.POSTGRES_PASSWORD, dbname="postgres", connect_timeout=3)
    conn.autocommit = True
    return conn


def _copy_chunks() -> None:
    """Chép medical_knowledge_chunks từ aftercare_rebuild (chỉ đọc nguồn) nếu chưa có trong DB test."""
    import psycopg2
    from src.core.config import get_settings
    s = get_settings()
    try:
        c = psycopg2.connect(host=s.POSTGRES_HOST, port=s.POSTGRES_PORT, user=s.POSTGRES_USER,
                             password=s.POSTGRES_PASSWORD, dbname=TEST_DB)
        cur = c.cursor()
        cur.execute("select to_regclass('public.medical_knowledge_chunks')")
        exists = cur.fetchone()[0] is not None
        c.close()
        if exists:
            return
    except Exception:
        return
    env = {**os.environ, "PGPASSWORD": s.POSTGRES_PASSWORD}
    cmd = ["pg_dump", "-h", s.POSTGRES_HOST, "-p", str(s.POSTGRES_PORT), "-U", s.POSTGRES_USER,
           "-t", "medical_knowledge_chunks", SOURCE_DB]
    load = ["psql", "-q", "-h", s.POSTGRES_HOST, "-p", str(s.POSTGRES_PORT), "-U", s.POSTGRES_USER, TEST_DB]
    try:
        dump = subprocess.run(cmd, env=env, capture_output=True, check=True, timeout=120)
        subprocess.run(load, env=env, input=dump.stdout, capture_output=True, check=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        # Không có pg_dump/psql trên host: thử qua container.
        try:
            dump = subprocess.run(["docker", "exec", "p052-postgres", "pg_dump", "-U", s.POSTGRES_USER,
                                   "-t", "medical_knowledge_chunks", SOURCE_DB],
                                  capture_output=True, check=True, timeout=120)
            subprocess.run(["docker", "exec", "-i", "p052-postgres", "psql", "-q", "-U", s.POSTGRES_USER, TEST_DB],
                           input=dump.stdout, capture_output=True, check=True, timeout=120)
        except (OSError, subprocess.SubprocessError):
            pass  # migration sẽ tạo bảng rỗng; test knowledge tự skip


def _clean() -> None:
    from sqlalchemy import text
    from src.core.db import get_engine
    assert get_engine().url.database == TEST_DB, "từ chối dọn DB không phải DB test"
    with get_engine().begin() as conn:
        names = [r[0] for r in conn.execute(text("select tablename from pg_tables where schemaname='public'"))]
        todo = [f'"{n}"' for n in names if n not in PROTECTED]
        if todo:
            conn.execute(text("TRUNCATE " + ", ".join(todo) + " RESTART IDENTITY CASCADE"))


def _seed() -> None:
    from scripts import seed_rebuild
    import io
    from contextlib import redirect_stdout
    with redirect_stdout(io.StringIO()):
        seed_rebuild.main()


@pytest.fixture(scope="session", autouse=True)
def _database():
    try:
        import psycopg2  # noqa: F401
        conn = _admin_conn()
    except Exception as exc:  # Postgres không truy cập được
        pytest.skip(f"Postgres không truy cập được: {exc}", allow_module_level=False)
    from src.core.config import get_settings
    from src.core import db
    get_settings.cache_clear()
    db.get_engine.cache_clear()
    db.get_session_factory.cache_clear()
    assert get_settings().REBUILD_POSTGRES_DB == TEST_DB
    cur = conn.cursor()
    cur.execute("select 1 from pg_database where datname=%s", (TEST_DB,))
    if cur.fetchone() is None:
        cur.execute(f'CREATE DATABASE "{TEST_DB}"')
    conn.close()
    # extension cần cho bảng chunks chép sang
    from sqlalchemy import text
    with db.get_engine().begin() as c:
        c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    _copy_chunks()
    from alembic import command
    from alembic.config import Config
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    cwd = os.getcwd()
    os.chdir(BACKEND)
    try:
        command.upgrade(cfg, "head")
    finally:
        os.chdir(cwd)
    yield


@pytest.fixture(autouse=True)
def clean_db(_database):
    """Trước mỗi test: dọn các bảng của migration 0001 (trừ medical_knowledge_chunks) rồi seed lại."""
    _clean()
    _seed()
    yield


@pytest.fixture
def session(clean_db):
    from src.core.db import get_session_factory
    s = get_session_factory()()
    try:
        yield s
        s.commit()
    finally:
        s.close()


def make_ctx(role: str, user_id: UUID, patient_id: UUID | None = None, ma_dot: UUID | None = None, extra=()):
    from src.core.security import AuthContext
    return AuthContext(user_id=user_id, role=role, patient_id=patient_id, ma_dot=ma_dot, quyen_bo_sung=tuple(extra))


@pytest.fixture
def ctx_an():
    return make_ctx("benh_nhan", USER_AN, PATIENT_AN, DOT_AN)


@pytest.fixture
def ctx_mai():
    return make_ctx("benh_nhan", USER_MAI, PATIENT_MAI, DOT_MAI)


@pytest.fixture
def nurse_ha():
    return make_ctx("dieu_duong", NURSE_HA)


@pytest.fixture
def nurse_tuan():
    return make_ctx("dieu_duong", NURSE_TUAN)
