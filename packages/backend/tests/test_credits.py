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
