"""守门：积分消耗来源可核对（ADR-036 2026-12-01）。

钉住的是"用户能回答'这笔积分是哪条任务、哪个引擎、烧了多少扣的'"这条链路上每一处**容易被人顺手改掉**的环节：
流水表「任务」列、任务消耗取账本值、被杀任务取逐事件累计、契约字段。读源码断言，不起服务。
"""
from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
FE = ROOT / "packages/frontend/src"
BE = ROOT / "packages/backend/src/app"
ENGINE = ROOT / "packages/engine"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# ── 契约：字段必须对外可见，否则前端类型生成不出来 ──
def test_契约_Job出账本实扣_流水出任务标题引擎用量口径():
    spec = yaml.safe_load(_read(ROOT / "docs/contracts/openapi.yaml"))
    schemas = spec["components"]["schemas"]
    assert "credits_charged" in schemas["Job"]["properties"]
    txn = schemas["CreditTransaction"]["properties"]
    assert {"job_title", "engine", "token_usage", "rate"} <= set(txn)


# ── 前端：两张流水表必须有「任务」列，任务消耗必须取账本值 ──
def test_用户与管理员流水表都渲染任务列():
    for name in ("SettingsTab.tsx", "CreditsTab.tsx"):
        src = _read(FE / "components/tabs" / name)
        assert "title: '任务'" in src, f"{name} 丢了「任务」列"
        assert "jobCell(t)" in src, f"{name} 的「任务」列没按 短号·标题 渲染"
        assert "from '@/lib/creditsTxn'" in src


def test_管理员流水来源行显示来源名而不是id前缀():
    src = _read(FE / "components/tabs/CreditsTab.tsx")
    assert "providerName(t.provider_id)" in src
    assert "模型来源 ${t.provider_id?.slice(0, 8)" not in src


def test_任务列表与抽屉的消耗优先取账本实扣():
    lib = _read(FE / "lib/tokenUsage.ts")
    # 账本值在前、用量换算兜底：顺序反了就又回到"前端自己除"
    assert lib.index("if (charged != null) return `消耗 ${formatCreditsValue(charged)}`") < \
        lib.index("return tokenUsageSummary(job?.token_usage);")
    for name in ("GenerationJobsPanel.tsx", "DraftsPanel.tsx"):
        src = _read(FE / "components/workspace" / name)
        assert "jobCreditsSummary(" in src and "jobCreditsTotal(" in src, f"{name} 没走账本值"
        assert "tokenUsageSummary(" not in src, f"{name} 仍在直接按用量换算列表文案"


def test_流水任务列_标题缺失回落短号():
    src = _read(FE / "lib/creditsTxn.tsx")
    assert "t.job_title ? `${short} · ${t.job_title}` : short" in src


# ── 引擎：四个输出引擎的 pump 都逐事件累计（少一个就有一个引擎取消免费）──
def test_四输出引擎pump都在assistant分支逐事件累计():
    for rel in ("ppt_master/engine.py", "ppt_master_v6/engine.py", "ppt_master_v8/engine.py", "guizang_ppt/engine.py"):
        src = _read(ENGINE / "impl" / rel)
        stream = src.index('if t == "stream_event":')
        assistant = src.index('elif t == "assistant":')
        assert stream < src.index("partial.feed(d)") < assistant, \
            f"{rel} 的累计调用不在 stream_event 分支内（按 assistant 事件累加会虚高 2.5 倍，实测）"
        assert "PartialUsageTracker(self._read_job, self._write_job, job_id)" in src, f"{rel} 没建 tracker"


# ── 后端：被杀终态取逐事件累计；取消照扣 ──
def test_收割顺序_正常终态先result_被杀终态先逐事件累计():
    src = _read(BE / "core/job_json.py")
    assert '("usage_partial", "token_usage") if prefer_partial else ("token_usage", "usage_partial")' in src
    sched = _read(BE / "service/scheduler.py")
    assert '_engine_reported_usage(job_id, prefer_partial=True)' in sched
    assert "consume_and_stamp(db, fresh, self.repo)" in sched
    jobs = _read(BE / "service/jobs.py")
    assert "engine_reported_usage(job_id, prefer_partial=True)" in jobs
    assert "credit_service.consume_and_stamp(db, fresh, self.repo)" in jobs
    # 取消的用量必须与终态同一条 CAS（分开写会与调度器抢终态时多扣/漏扣）
    assert 'if self.repo.cas_status(db, job_id, from_status="running", **fields):' in jobs


def test_流水加列走迁移_老库不会被漏():
    src = _read(BE / "core/db.py")
    assert '"credit_transactions": {' in src
    for col in ("engine", "token_usage", "rate"):
        assert f'"ALTER TABLE credit_transactions ADD COLUMN {col}' in src
    assert '"ALTER TABLE jobs ADD COLUMN credits_charged INTEGER"' in src


def test_身份行不补provider_id_按来源筛的求和语义不变():
    src = _read(BE / "service/credits.py")
    identity_block = src[src.index('scope="identity", reason="consume"'):src.index('scope="provider", reason="consume"')]
    assert "provider_id=provider_id" not in identity_block


def test_个人信息的积分流水表不被限宽逼出横向滚动():
    """2026-12-02：这张表列宽合计 900，曾用 680 限宽居中把整路压窄 → 用户必须左右滑才看得到「任务」列。

    2026-12-26 更新：列宽按内容重调（合计 880，时间/变动收窄、类型加宽），scroll.x 同步 880。
    钉住按子标签分宽：个人信息一路随容器铺满（scroll.x 保留作窄屏兜底），
    默认配置那路是短表单、维持限宽居中——别把两路一起改掉或改回去。
    """
    src = _read(FE / "components/tabs/SettingsTab.tsx")
    assert "pane === 'profile'" in src
    assert "{ width: '100%' }" in src
    assert "<div style={wrapStyle}>" in src
    # 旧的单一定宽必须消失
    assert "<div style={{ maxWidth: 680" not in src
    # 默认配置仍限宽（不是整体放开）
    assert "maxWidth: 680" in src
    # 窄屏兜底保留：横向最小宽度仍在
    assert "scroll={{ x: 880 }}" in src
