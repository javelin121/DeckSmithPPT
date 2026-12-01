"""技能版本上界面的两处看守（2026-12-09 龚成提出「生成演示文件时看不出用的是哪版技能」）。

① 任务详情抽屉必须显示「技能版本」，且按「有值才显示」渲染；
② 创建任务弹窗必须显示**当前所选生成方式**的技能版本（发起前就该看到这单会用哪版）。

判据按源码文本形状查，改坏即红。切换生成方式残留非法取值那条守的是另一件事，
见 `engine_param_switch_test.py`。
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FRONTEND = REPO / "packages/frontend/src"

DRAWER = FRONTEND / "components/workspace/GenerationJobsPanel.tsx"
MODAL = FRONTEND / "components/workspace/DraftsPanel.tsx"


def _text(p: Path) -> str:
    assert p.is_file(), f"前端文件不在预期位置：{p}"
    return p.read_text(encoding="utf-8")


def test_任务详情抽屉显示技能版本():
    src = _text(DRAWER)
    assert re.search(r"label=\"技能版本\"[\s\S]{0,200}drawer\.skill_version", src), (
        "抽屉里没有「技能版本」这一项，或它没取 drawer.skill_version——"
        "后端记了版本但界面看不到，等于白记"
    )
    assert "drawer.skill_version &&" in src, (
        "技能版本必须按「有值才显示」渲染：读不到版本的引擎与存量任务该整行不出现，"
        "不该显示空白或 null"
    )

def test_创建任务弹窗显示所选生成方式的技能版本():
    src = _text(MODAL)
    assert re.search(r"genEngineInfo\?\.skill_version \?", src), (
        "弹窗里「技能版本」必须按有值才渲染：读不到版本的引擎整行不显示"
    )
    assert re.search(r"技能版本 \{genEngineInfo\.skill_version\}", src), (
        "弹窗显示的技能版本必须取自当前所选引擎（genEngineInfo），"
        "写死或取别的引擎都会与「生成方式」对不上"
    )
