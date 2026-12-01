"""积分系统后端回归测试（ADR-036）。

钉住口径：
1. 默认发放额度 → 自动建行按身份 kind 起手；余额内部用微积分整数（1 积分 = 100 万微积分）。
2. 发起闸：余额 > 0 放行、≤ 0 拦（不设最低 1 分线，与"按实际扣"一致）。
3. 终态据实扣：身份池 + 已配置来源池各扣一笔，扣分量恰等于 total_tokens（1 微积分 = 1 token）。
4. 来源未配置额度（credit_balance NULL）→ 不动来源池、不写来源流水（NULL≠0，ADR-016 精神）。
5. 用量未记录（token_usage NULL）→ 不扣，只写一行 amount=0 的证据流水。
6. 允许扣成负余额；管理员充扣；访客登录并入用户。

不起引擎、不拉子进程：临时 SQLite + 直插 AgentProvider/CreditAccount 行。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_BACKEND_SRC = Path(__file__).resolve().parents[1] / "src"
_PACKAGES = Path(__file__).resolve().parents[2]
for p in (str(_BACKEND_SRC), str(_PACKAGES)):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi import HTTPException  # noqa: E402
from app.models import Base, AgentProvider, make_engine, make_session_factory  # noqa: E402
from app.repository.credits import CreditRepo  # noqa: E402
from app.repository.jobs import JobRepo as JobRepoForStamp  # noqa: E402
from app.service.credits import credit_service, MICRO_PER_CREDIT  # noqa: E402


@pytest.fixture
def db(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'credits.db'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    yield session
    session.close()


def _make_provider(db, provider_id, *, credit_balance):
    row = AgentProvider(
        provider_id=provider_id, agent_id="claude", name=f"来源{provider_id}",
        values="{}", is_active=0, credit_balance=credit_balance,
        created_at="2026-11-17T00:00:00+00:00", updated_at="2026-11-17T00:00:00+00:00",
    )
    db.add(row)
    db.commit()
    return row


def _usage(total):
    return {"input_tokens": total, "cache_creation_input_tokens": None,
            "cache_read_input_tokens": None, "output_tokens": 0, "total_tokens": total}


# ── 1 默认额度 + 自动建行 ──
def test_默认额度_新用户与新访客分开建行(db):
    credit_service.set_default_credits(db, new_user=10, new_visitor=3, operator_id="m")
    user = credit_service.ensure_account(db, "u_1", "user")
    visitor = credit_service.ensure_account(db, "v_1", "visitor")
    assert user.balance == 10 * MICRO_PER_CREDIT
    assert visitor.balance == 3 * MICRO_PER_CREDIT
    # 再 ensure 不重置
    assert credit_service.ensure_account(db, "u_1", "user").balance == 10 * MICRO_PER_CREDIT


# ── 2 发起闸 ──
def test_发起闸_余额为正放行_为零或负拦(db):
    credit_service.ensure_account(db, "u_ok", "user")  # 默认 0（未配额度）→ 应被拦
    _make_provider(db, "p0", credit_balance=5 * MICRO_PER_CREDIT)
    with pytest.raises(HTTPException) as e:
        credit_service.check_gate(db, "u_ok", "p0")
    assert e.value.status_code == 409

    credit_service.charge_identity(db, "u_ok", 1.5, reason="recharge", operator_id="m")
    credit_service.check_gate(db, "u_ok", "p0")  # 不抛 = 放行

    credit_service.charge_identity(db, "u_ok", -1.5, reason="deduct", operator_id="m")
    assert credit_service.get_balance(db, "u_ok") == 0
    with pytest.raises(HTTPException):
        credit_service.check_gate(db, "u_ok", "p0")


def test_来源池空拦发起_未配置来源不拦(db):
    credit_service.charge_identity(db, "u1", 100, reason="recharge", operator_id="m")
    _make_provider(db, "pv_empty", credit_balance=0)
    with pytest.raises(HTTPException) as e:
        credit_service.check_gate(db, "u1", "pv_empty")
    assert "模型来源" in e.value.detail
    # 来源未配置额度（NULL）→ 不拦
    _make_provider(db, "pv_open", credit_balance=None)
    credit_service.check_gate(db, "u1", "pv_open")  # 不抛


# ── 3 终态据实扣（双池） ──
def test_终态扣_身份与来源各扣一笔(db):
    credit_service.set_default_credits(db, new_user=100, new_visitor=0, operator_id="m")
    acct = credit_service.ensure_account(db, "u1", "user")
    pv = _make_provider(db, "p1", credit_balance=200 * MICRO_PER_CREDIT)
    job = {"job_id": "j1", "created_by": "u1", "provider_id": "p1",
           "task_type": "output", "token_usage": _usage(4_500_000)}
    credit_service.consume_on_finalize(db, job)
    assert acct.balance == (100 - 4.5) * MICRO_PER_CREDIT
    db.refresh(pv)
    assert pv.credit_balance == (200 - 4.5) * MICRO_PER_CREDIT
    txns = CreditRepo().list_txns(db, job_id="j1")
    reasons = sorted((t.scope, t.reason) for t in txns)
    assert reasons == [("identity", "consume"), ("provider", "consume")]
    assert all(t.amount == -4_500_000 for t in txns)


def test_扣成负余额_允许且下次拦(db):
    credit_service.set_default_credits(db, new_user=1, new_visitor=1, operator_id="m")
    credit_service.ensure_account(db, "u1", "user")
    _make_provider(db, "p1", credit_balance=None)
    job = {"job_id": "j1", "created_by": "u1", "provider_id": "p1",
           "task_type": "output", "token_usage": _usage(3_000_000)}
    credit_service.consume_on_finalize(db, job)
    assert credit_service.get_balance(db, "u1") == (1 - 3) * MICRO_PER_CREDIT  # 负
    with pytest.raises(HTTPException):
        credit_service.check_gate(db, "u1", "p1")


# ── 4 来源未配置：不动来源池 ──
def test_来源未配置额度_终态只扣身份(db):
    credit_service.set_default_credits(db, new_user=100, new_visitor=0, operator_id="m")
    credit_service.ensure_account(db, "u1", "user")
    _make_provider(db, "p1", credit_balance=None)
    job = {"job_id": "j1", "created_by": "u1", "provider_id": "p1",
           "task_type": "output", "token_usage": _usage(2_000_000)}
    credit_service.consume_on_finalize(db, job)
    scopes = {t.scope for t in CreditRepo().list_txns(db, job_id="j1")}
    assert scopes == {"identity"}


# ── 5 用量未记录 ──
def test_用量未记录_不扣只留证据(db):
    credit_service.set_default_credits(db, new_user=50, new_visitor=0, operator_id="m")
    credit_service.ensure_account(db, "u1", "user")
    before = credit_service.get_balance(db, "u1")
    job = {"job_id": "j1", "created_by": "u1", "provider_id": "p1",
           "task_type": "output", "token_usage": None}
    credit_service.consume_on_finalize(db, job)
    assert credit_service.get_balance(db, "u1") == before  # 没扣
    (txn,) = CreditRepo().list_txns(db, job_id="j1")
    assert txn.reason == "usage_unrecorded" and txn.amount == 0


# ── 7 访客并入用户 ──
def test_访客积分并入用户(db):
    credit_service.set_default_credits(db, new_user=10, new_visitor=7, operator_id="m")
    credit_service.ensure_account(db, "u1", "user")
    credit_service.ensure_account(db, "v1", "visitor")
    moved = credit_service.merge_visitor_into_user(db, "v1", "u1")
    assert moved == 7 * MICRO_PER_CREDIT
    assert credit_service.get_balance(db, "v1") == 0
    assert credit_service.get_balance(db, "u1") == 17 * MICRO_PER_CREDIT


# ── 8 管理员给未建账用户充值：以 0 起算，不叠默认额度（空列表根因修复的相关口径） ──
def test_管理员充值不叠默认额度_未建账用户以0起算(db):
    credit_service.set_default_credits(db, new_user=100, new_visitor=100, operator_id="m")
    # 该用户从没发过任务、没账
    assert credit_service.get_balance(db, "brand_new") is None
    res = credit_service.charge_identity(db, "brand_new", 50, reason="recharge", operator_id="m")
    # 结果就是 50，而不是默认的 100 + 50
    assert res["balance_credits"] == 50.0
    assert credit_service.get_balance(db, "brand_new") == 50 * MICRO_PER_CREDIT


# ── 9 本人首次使用才享受默认额度（与上面充扣区分） ──
def test_首次消耗才按默认额度起手(db):
    credit_service.set_default_credits(db, new_user=30, new_visitor=30, operator_id="m")
    acct = credit_service.ensure_account(db, "first_use", "user")  # grant_default 默认 True
    assert acct.balance == 30 * MICRO_PER_CREDIT


# ── 消耗来源可核对（ADR-036 2026-12-01）──
def _mk_job(db, job_id, **kw):
    from app.repository.jobs import JobRepo
    ts = "2026-12-01T00:00:00+00:00"
    JobRepo().create(db, job_id=job_id, project_id="p1", task_type="output", status="running",
                     engine="ppt_master_v6", agent="claude", content_style="marketing_promo",
                     engine_params={}, content="# 草稿", created_at=ts, updated_at=ts, **kw)
    return JobRepo().get(db, job_id)


def test_consume两行流水带引擎用量快照与口径_并返回实扣(db):
    from app.service.credits import RATE_ID
    credit_service.ensure_account(db, "u1", "user", grant_default=False)
    _make_provider(db, "p1", credit_balance=200 * MICRO_PER_CREDIT)
    usage = _usage(4_500_000)
    cost = credit_service.consume_on_finalize(db, {
        "job_id": "j1", "created_by": "u1", "provider_id": "p1", "task_type": "output",
        "engine": "ppt_master_v6", "token_usage": usage})
    assert cost == 4_500_000
    for t in CreditRepo().list_txns(db, job_id="j1"):
        assert t.engine == "ppt_master_v6"
        assert t.rate == RATE_ID
        assert json.loads(t.token_usage) == usage
    ident = [t for t in CreditRepo().list_txns(db, job_id="j1") if t.scope == "identity"][0]
    assert ident.provider_id is None   # 身份行不补 provider_id：按来源筛的求和语义保持"一行只动一个池"
    # 用量未记录：证据行也带引擎与口径，让人看出"这条是哪个引擎跑的、只是没计量"
    assert credit_service.consume_on_finalize(db, {
        "job_id": "j2", "created_by": "u1", "engine": "guizang_ppt", "token_usage": None}) is None
    ev = CreditRepo().list_txns(db, job_id="j2")[0]
    assert (ev.reason, ev.engine, ev.rate) == ("usage_unrecorded", "guizang_ppt", RATE_ID)


def test_consume_and_stamp回写实扣且幂等_扣账异常返回None不改任务(db):
    credit_service.ensure_account(db, "u1", "user", grant_default=False)
    row = _mk_job(db, "j_stamp", created_by="u1", token_usage=_usage(2_000_000))
    assert row["credits_charged"] is None

    assert credit_service.consume_and_stamp(db, row, JobRepoForStamp()) == 2_000_000
    stamped = JobRepoForStamp().get(db, "j_stamp")
    assert stamped["credits_charged"] == 2.0           # 行字典出积分
    assert stamped["status"] == "running"              # 回写不碰终态/状态
    # 再扣一次（模拟误调用）：账本会再扣（调用方须靠 CAS 保证只进来一次），但 credits_charged 不被覆盖
    credit_service.consume_and_stamp(db, stamped, JobRepoForStamp())
    assert JobRepoForStamp().get(db, "j_stamp")["credits_charged"] == 2.0
    # 扣账抛异常：吞掉、返回 None，任务行不动
    def boom(*_a, **_k):
        raise RuntimeError("ledger down")
    orig = credit_service.consume_on_finalize
    credit_service.consume_on_finalize = boom
    try:
        assert credit_service.consume_and_stamp(db, stamped, JobRepoForStamp()) is None
    finally:
        credit_service.consume_on_finalize = orig
    assert JobRepoForStamp().get(db, "j_stamp")["credits_charged"] == 2.0


def test_流水出参批量联出任务标题_任务被删则None_账本引擎优先(db):
    from app.repository.jobs import JobRepo
    _mk_job(db, "j_t", title="季度汇报")
    credit_service.ensure_account(db, "u1", "user", grant_default=False)
    credit_service.consume_on_finalize(db, {
        "job_id": "j_t", "created_by": "u1", "engine": "ppt_master_v6", "token_usage": _usage(10)})
    CreditRepo().add_txn(db, scope="identity", reason="recharge", amount=5, subject_id="u1",
                         job_id="j_gone", balance_after=5)  # 任务已级联删除的流水
    CreditRepo().add_txn(db, scope="identity", reason="grant_default", amount=1, subject_id="u1",
                         job_id="j_t")                    # 加列之前的旧行：engine 为空 → 回落 jobs.engine

    rows = credit_service.txn_outs_with_job(db, CreditRepo().list_txns(db, subject_id="u1"))
    outs = {o["job_id"]: o for o in rows}
    consume = next(o for o in rows if o["reason"] == "consume")
    assert consume["job_title"] == "季度汇报" and consume["engine"] == "ppt_master_v6"
    assert consume["token_usage"]["total_tokens"] == 10 and consume["rate"]
    legacy = next(o for o in rows if o["reason"] == "grant_default")
    assert legacy["engine"] == "ppt_master_v6"   # 账本列空 → 联表值兜底
    assert outs["j_gone"]["job_title"] is None and outs["j_gone"]["engine"] is None


def test_旧库升级补出流水三列与任务实扣列_历史行为NULL(tmp_path):
    """v0.8.0 的 credit_transactions 是 create_all 直建的，之后加列必须走 _MIGRATIONS；
    漏了这组，老库插流水直接 500（积分测试全部用新库，测不到这条）。"""
    import sqlite3
    from app.core.db import run_startup_migrations

    db_path = tmp_path / "decksmith.db"
    conn = sqlite3.connect(db_path)
    with conn:
        conn.executescript(
            "CREATE TABLE projects (id INTEGER PRIMARY KEY, project_id VARCHAR(64) UNIQUE,"
            " name VARCHAR(255) NOT NULL, created_at VARCHAR(32), updated_at VARCHAR(32));"
            "CREATE TABLE presentations (id INTEGER PRIMARY KEY, presentation_id VARCHAR(64),"
            " project_id VARCHAR(64), task_id VARCHAR(64), filename VARCHAR(255),"
            " format VARCHAR(16), path VARCHAR(512), created_at VARCHAR(32));"
            "CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_id VARCHAR(64) UNIQUE,"
            " project_id VARCHAR(64), status VARCHAR(16) NOT NULL, title VARCHAR(255),"
            " pages INTEGER, engine VARCHAR(64), agent VARCHAR(32), engine_params TEXT,"
            " content TEXT, result_path VARCHAR(512), error TEXT,"
            " created_at VARCHAR(32), updated_at VARCHAR(32));"
            "CREATE TABLE credit_transactions (id INTEGER NOT NULL, subject_id VARCHAR(64),"
            " subject_kind VARCHAR(16), provider_id VARCHAR(64), scope VARCHAR(16) NOT NULL,"
            " job_id VARCHAR(64), task_type VARCHAR(16), amount INTEGER NOT NULL,"
            " reason VARCHAR(24) NOT NULL, balance_after INTEGER, operator_id VARCHAR(64),"
            " created_at VARCHAR(32) NOT NULL, PRIMARY KEY (id));"
        )
        conn.execute("INSERT INTO jobs (job_id,status,engine,agent,engine_params,created_at,updated_at)"
                     " VALUES ('old1','completed','ppt_master','claude','{}','t','t')")
        conn.execute("INSERT INTO credit_transactions (scope,reason,amount,job_id,created_at)"
                     " VALUES ('identity','consume',-4760000,'old1','t')")
    conn.close()

    run_startup_migrations(db_path)

    c = sqlite3.connect(db_path)
    txn_cols = {r[1] for r in c.execute("PRAGMA table_info(credit_transactions)")}
    assert {"engine", "token_usage", "rate"} <= txn_cols
    job_cols = {r[1] for r in c.execute("PRAGMA table_info(jobs)")}
    assert "credits_charged" in job_cols
    # 历史行停在 NULL：不回填估算（与 token_usage 的存量口径一致）
    assert c.execute("SELECT engine, token_usage, rate FROM credit_transactions").fetchone() == (None, None, None)
    assert c.execute("SELECT credits_charged FROM jobs").fetchone() == (None,)
    c.close()
