"""提交前必须按契约枚举剔除非法参数值（2026-12-09 龚成实测的兜底闸）。

界面清空是第一道，但任何其它写表单的路径都可能带进上一台引擎的取值；
「没选」与「选了个本引擎没有的值」都必须不落到 engine_params 里——下发非法值会被
引擎当成一次真实选择，agent 拿着解释不了的参数继续做，失败还看不出原因。
"""
from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MODAL = REPO / "packages/frontend/src/components/workspace/DraftsPanel.tsx"


def test_提交时丢弃不在契约枚举里的参数值():
    src = MODAL.read_text(encoding="utf-8")
    assert "allowed.includes(value" in src and "genEngineProps[key]?.enum" in src, (
        "提交前的清洗必须按契约枚举剔除残留值——只靠界面清空不够，"
        "任何其它写入表单的路径都可能带进非法取值"
    )
