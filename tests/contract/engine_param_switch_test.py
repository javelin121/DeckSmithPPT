"""切换生成方式必须清空已填的引擎参数（2026-12-09 龚成实测）。

各引擎的取值集合互不相通：「视觉风格」在 Guizang 里是 `magazine`/`swiss`，在 V6 里是
18 个风格名。实测残留：从 Guizang 切到 V6 后，下拉框显示成界面上根本没有的英文原值
`swiss`，并且会被当成一次真实选择提交进引擎。

判据按源码文本形状查，改坏即红。
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MODAL = REPO / "packages/frontend/src/components/workspace/DraftsPanel.tsx"


def test_切换生成方式清空引擎参数():
    src = MODAL.read_text(encoding="utf-8")
    # Select 是自闭合写法 `<Select ... />`，所以边界取 `/>`，别找 `</Select>`
    block = re.search(r'name="engine"[\s\S]{0,1200}?/>', src)
    assert block, "找不到「生成方式」下拉的实现段"
    assert re.search(r"onChange=\{\(\)\s*=>\s*genForm\.setFieldsValue\(\{\s*engine_params:\s*undefined\s*\}\)\}",
                     block.group(0)), (
        "切换生成方式没有清空引擎参数——上一台引擎的取值会残留成界面上不存在的英文原值"
        "（实测：切到 V6 后视觉风格显示 swiss）"
    )
