"""页数「未选不下发」回归（AGENTS.md 规则 10）。

钉住这次修复的根因：ppt_master / ppt_master_v6 / claude_draft 原先都写 `pages or 10`，
用户没选页数时也被硬塞成 10，导致"没选也百分百出 10 页"。正确行为对齐 guizang：
没选 → 提示语交回技能自己按内容决定；选了 → 用具体数字。

只验提示语文本，不起子进程、不碰额度。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # packages/

from engine.core.config import page_count_hint  # noqa: E402
from engine.impl.ppt_master.engine import PptMasterEngine  # noqa: E402
from engine.impl.ppt_master_v6.engine import PptMasterV6Engine  # noqa: E402
from engine.impl.ppt_master.claude_draft import ClaudeDraftEngine  # noqa: E402


def _page_line(prompt: str) -> str:
    return next(l for l in prompt.splitlines() if l.startswith("页数："))


def test_页数提示语唯一出处():
    assert page_count_hint(None) == "未指定，由你按内容量自行决定"
    assert page_count_hint(12) == "12"


def test_ppt_master_没选页数不写死10():
    for cls in (PptMasterEngine, PptMasterV6Engine):
        none_prompt = cls._build_prompt("标题", None, "内容", {})
        line = _page_line(none_prompt)
        assert "10" not in line, f"{cls.__name__} 没选页数却出现了 10：{line}"
        assert "由你按内容量自行决定" in line

        chosen = _page_line(cls._build_prompt("标题", 7, "内容", {}))
        assert chosen == "页数：7", f"{cls.__name__} 选了 7 页没如实下发：{chosen}"


def test_claude_draft_没选章节数不写死10(tmp_path):
    eng = ClaudeDraftEngine(jobs_root=tmp_path / "jobs")
    none_prompt = eng._build_claude_draft_prompt("素材正文", "标题", None)
    assert "建议 10 个章节" not in none_prompt
    assert "章节数量由你按内容量自行决定" in none_prompt

    chosen = eng._build_claude_draft_prompt("素材正文", "标题", 6)
    assert "建议 6 个章节" in chosen
