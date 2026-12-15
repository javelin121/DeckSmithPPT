"""图音资产计费回归测试（ADR-040）。

钉住口径：
1. 配图按张分档计费：1K=3 积分/张、2K=6 积分/张（定死常量），amount 必须显式乘
   MICRO_PER_CREDIT（3 积分/张落库 3_000_000 微积分——漏乘即每张只扣 0.000003，红线）。
2. 只记账不拦截：图音行只追加在 consume_on_finalize 内部（chokepoint 纪律），
   check_gate 不新增图音闸。
3. 身份池图音行恒写（有账身份）；图音来源池仅当 media_provider 对应档案已配
   credit_balance 才写（与文本来源完全同口径，未配=图音额度页空白是设计内事实）。
4. 引擎 helper 口径：status ∈ {Generated, Needs-Manual} 且文件在盘才计；
   Pending/Failed 不计；mtime ≤ started_at 的旧图（revise copytree 带来）不计；
   manifest 缺失/损坏/越界 → None（按 0 计费，不抛）。
5. 无图任务零回归：asset_usage 缺失 → 无 consume_media 行、返回值与旧口径一致。

不起引擎、不拉子进程：临时 SQLite + 直插行 + 临时目录造 manifest（同 test_credits.py 手法）。
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

_BACKEND_SRC = Path(__file__).resolve().parents[1] / "src"
_PACKAGES = Path(__file__).resolve().parents[2]
for p in (str(_BACKEND_SRC), str(_PACKAGES)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.models import Base, AgentProvider, make_engine, make_session_factory  # noqa: E402
from app.repository.credits import CreditRepo  # noqa: E402
from app.service.credits import (  # noqa: E402
    credit_service,
    MEDIA_UNIT_1K,
    MEDIA_UNIT_2K,
    MEDIA_RATE_ID,
    MICRO_PER_CREDIT,
)
from engine.core.usage import asset_usage_from_project  # noqa: E402


@pytest.fixture
def db(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'credits_media.db'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    yield session
    session.close()


def _make_provider(db, provider_id, agent_id, *, credit_balance):
    row = AgentProvider(
        provider_id=provider_id, agent_id=agent_id, name=f"来源{provider_id}",
        values="{}", is_active=0, credit_balance=credit_balance,
        created_at="2026-12-15T00:00:00+00:00", updated_at="2026-12-15T00:00:00+00:00",
    )
    db.add(row)
    db.commit()
    return row


def _usage(total):
    return {"input_tokens": total, "cache_creation_input_tokens": None,
            "cache_read_input_tokens": None, "output_tokens": 0, "total_tokens": total}


def _asset(n1k=0, n2k=0):
    return {"images": {"1K": n1k, "2K": n2k}, "audio_seconds": 0}


# ── 账本侧 ──

def test_混合档位计费精确且量级正确(db):
    """1K×3 + 2K×2 = 3*3+6*2 = 21 积分 = 21_000_000 微积分；3 积分/张落库必须是百万量级。"""
    credit_service.set_default_credits(db, new_user=100, new_visitor=0, operator_id="m")
    acct = credit_service.ensure_account(db, "u1", "user")
    job = {"job_id": "jm1", "created_by": "u1", "task_type": "output",
           "token_usage": _usage(2_000_000), "asset_usage": _asset(n1k=3, n2k=2)}
    ret = credit_service.consume_on_finalize(db, job)

    assert ret == 2_000_000 + 21 * MICRO_PER_CREDIT, "返回值=文本+图音合计（credits_charged 回写用）"
    media_txns = [t for t in CreditRepo().list_txns(db, job_id="jm1") if t.reason == "consume_media"]
    assert len(media_txns) == 1
    t = media_txns[0]
    assert t.scope == "identity"
    # 红线断言：3 积分/张 × 3 + 6 × 2 = 21 积分 → 21_000_000 micro（不是 21）
    assert t.amount == -21 * MICRO_PER_CREDIT
    assert t.rate == MEDIA_RATE_ID == "qwen_image_pro_per_image_v1"
    assert json.loads(t.token_usage) == {"images": {"1K": 3, "2K": 2}}, "流水自证分桶"
    db.refresh(acct)
    assert acct.balance == (100 - 2 - 21) * MICRO_PER_CREDIT


def test_单价常量贴合决策A(db):
    assert (MEDIA_UNIT_1K, MEDIA_UNIT_2K) == (3, 6), "龚成 2026-12-15 决策 A：定死 3/6"


def test_无图任务零回归(db):
    """asset_usage 缺失/None → 无 consume_media 行，返回值与旧口径一致（= total_tokens）。"""
    credit_service.set_default_credits(db, new_user=50, new_visitor=0, operator_id="m")
    acct = credit_service.ensure_account(db, "u1", "user")
    job = {"job_id": "jm2", "created_by": "u1", "task_type": "output",
           "token_usage": _usage(1_000_000)}  # 无 asset_usage 键
    ret = credit_service.consume_on_finalize(db, job)
    assert ret == 1_000_000
    assert not [t for t in CreditRepo().list_txns(db, job_id="jm2") if t.reason == "consume_media"]
    db.refresh(acct)
    assert acct.balance == (50 - 1) * MICRO_PER_CREDIT


def test_图音来源未配额度_身份行照写来源行不写(db):
    """media_provider 档案 credit_balance=NULL → 来源池不写（与文本同口径），身份池图音行照写。"""
    credit_service.set_default_credits(db, new_user=100, new_visitor=0, operator_id="m")
    _make_provider(db, "pv_media_open", "qwen_media", credit_balance=None)
    acct = credit_service.ensure_account(db, "u1", "user")
    job = {"job_id": "jm3", "created_by": "u1", "task_type": "output",
           "token_usage": _usage(0), "asset_usage": _asset(n1k=2),
           "media_provider_id": "pv_media_open"}
    ret = credit_service.consume_on_finalize(db, job)
    assert ret == 2 * 3 * MICRO_PER_CREDIT
    media = [t for t in CreditRepo().list_txns(db, job_id="jm3") if t.reason == "consume_media"]
    assert [(t.scope) for t in media] == ["identity"], "来源行不写、身份行照写"


def test_图音来源已配额度_来源行写且池被扣(db):
    credit_service.set_default_credits(db, new_user=100, new_visitor=0, operator_id="m")
    mpv = _make_provider(db, "pv_media", "qwen_media", credit_balance=30 * MICRO_PER_CREDIT)
    credit_service.ensure_account(db, "u1", "user")
    job = {"job_id": "jm4", "created_by": "u1", "task_type": "output",
           "token_usage": _usage(0), "asset_usage": _asset(n2k=1),
           "media_provider_id": "pv_media"}
    credit_service.consume_on_finalize(db, job)
    db.refresh(mpv)
    assert mpv.credit_balance == (30 - 6) * MICRO_PER_CREDIT, "2K 一张扣 6 积分"
    media = [t for t in CreditRepo().list_txns(db, job_id="jm4") if t.reason == "consume_media"]
    assert sorted(t.scope for t in media) == ["identity", "provider"]


def test_计价字段不进模型来源档案_守假控件红线(db):
    """ADR-040 决策 3（评审 N3）：单价定死常量，qwen_media 档案不得新增计价 env 字段。
    这条钉注册表形态——若日后有人把 unit_credit_* 塞回档案字段，此处即红。"""
    from app.core.agent_registry import AGENTS
    qm = next(a for a in AGENTS if a.id == "qwen_media")
    for f in qm.fields:
        assert "unit_credit" not in f.key and "media_unit" not in f.key, (
            f"计价字段 {f.key} 混进了模型来源档案——违反 ADR-040（AgentFieldSpec 必须带 env_var，"
            "计价写 env 块是假控件）")


# ── 引擎 helper 侧（asset_usage_from_project）──

def _make_project(tmp_path: Path, items: list[dict], *, started_at: float,
                  files: dict[str, float] | None = None) -> Path:
    """svg_output + images 目录；files: {filename: 相对 started_at 的偏移秒}。"""
    svg_dir = tmp_path / "proj" / "svg_output"
    svg_dir.mkdir(parents=True)
    images = tmp_path / "proj" / "images"
    images.mkdir(parents=True)
    (images / "image_prompts.json").write_text(
        json.dumps({"items": items}, ensure_ascii=False), encoding="utf-8")
    for name, offset in (files or {}).items():
        p = images / name
        p.write_bytes(b"\xff\xd8\xff\xe0fake\xff\xd9")
        ts = started_at + offset
        os.utime(p, (ts, ts))
    return svg_dir


def _item(name, status="Generated", size="1K"):
    return {"filename": name, "status": status, "image_size": size}


def test_计态口径_Generated与NeedsManual计入_PendingFailed不计(db, tmp_path):
    t0 = time.time() - 100
    svg = _make_project(tmp_path, [
        _item("a.jpg", "Generated", "1K"),
        _item("b.jpg", "Needs-Manual", "2K"),
        _item("c.jpg", "Pending", "1K"),
        _item("d.jpg", "Failed", "2K"),
    ], started_at=t0, files={n: 10 for n in ("a.jpg", "b.jpg", "c.jpg", "d.jpg")})
    out = asset_usage_from_project(svg, t0)
    assert out == {"images": {"1K": 1, "2K": 1}, "audio_seconds": 0}


def test_旧图mtime过滤_revise不重扣(db, tmp_path):
    """copytree 保留 mtime：mtime ≤ started_at 的旧图不计（N1 修订口径）。"""
    t0 = time.time() - 100
    svg = _make_project(tmp_path, [
        _item("old.jpg", "Generated", "1K"),   # 源任务旧图
        _item("new.jpg", "Generated", "1K"),   # 本任务新生成
    ], started_at=t0, files={"old.jpg": -50, "new.jpg": 10})
    out = asset_usage_from_project(svg, t0)
    assert out == {"images": {"1K": 1}, "audio_seconds": 0}


def test_文件不在盘不计_越界filename不计(db, tmp_path):
    t0 = time.time() - 100
    svg = _make_project(tmp_path, [
        _item("ghost.jpg", "Generated", "1K"),            # 状态 Generated 但文件缺失
        _item("../escape.jpg", "Generated", "1K"),        # filename 越界（穿越面）
    ], started_at=t0, files={})
    out = asset_usage_from_project(svg, t0)
    assert out == {"images": {}, "audio_seconds": 0}


def test_manifest缺失或损坏返回None(db, tmp_path):
    svg_dir = tmp_path / "p2" / "svg_output"
    svg_dir.mkdir(parents=True)
    assert asset_usage_from_project(svg_dir, time.time()) is None  # manifest 缺失
    bad = tmp_path / "p3"
    (bad / "svg_output").mkdir(parents=True)
    (bad / "images").mkdir(parents=True)
    (bad / "images" / "image_prompts.json").write_text("{broken", encoding="utf-8")
    assert asset_usage_from_project(bad / "svg_output", time.time()) is None  # JSON 坏
