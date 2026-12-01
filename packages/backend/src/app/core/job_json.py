"""读引擎自己写的 job.json（token 用量的落点，口径见 ADR-016）。

放 core 供 scheduler 与 jobs.service 共用：scheduler 已 `from .jobs import JobService`，
jobs.service 若再模块级反向引用 Scheduler 就成环，所以收割函数落在谁都忍不住的中性模块。
"""

from __future__ import annotations

import json


def read_job_json(job_id: str) -> dict:
    """读 `<JOBS_ROOT>/<job_id>/job.json`；不存在/读不成/半截 → `{}`（= 引擎没记）。"""
    from .db import JOBS_ROOT  # 延迟导入：测试会 monkeypatch app.core.db.JOBS_ROOT
    path = JOBS_ROOT / str(job_id) / "job.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _well_formed(usage: object) -> dict | None:
    """只认带派生总数的形态；残缺对象按"未记录"处理，不补 0（ADR-016）。"""
    if isinstance(usage, dict) and isinstance(usage.get("total_tokens"), int):
        return usage
    return None


def engine_reported_usage(job_id: str, *, prefer_partial: bool = False) -> dict | None:
    """收割引擎上报的 token 用量（ADR-016 决策四修订）。

    - 正常终态（completed/failed）：先 `token_usage`（result 事件的 CLI 累计，完成态口径），无则 `usage_partial`。
    - 被杀终态（cancelled/timeout，`prefer_partial=True`）：先 `usage_partial`（pump 逐事件累计，
      覆盖到被杀前最后一次完成的模型调用），无则 `token_usage`（续跑场景里前几段的 result）。
    """
    data = read_job_json(job_id)
    keys = ("usage_partial", "token_usage") if prefer_partial else ("token_usage", "usage_partial")
    for key in keys:
        usage = _well_formed(data.get(key))
        if usage is not None:
            return usage
    return None
