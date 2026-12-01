"""从上游技能说明书里读**技能自己的版本号**（界面「技能版本」的唯一取数处）。

为什么要这一层：界面上「这条任务是哪版技能生成的」必须能说得出，而版本号只有一个
权威来源——上游 `SKILL.md` front-matter 里的 `version:`。写死在我方文案里就会漂移：
2026-12-09 实测，`ppt-master-v6` 已升到 6.10.0，注册表里的显示名还写着「6.6 版」，
用户据此判断不了实际生效版本。所以这里读文件、不读文案。

上游不保证一定有 `version:`（guizang-ppt-skill 就没有），读不到时返回 `None`，
由调用方决定兜底口径——本模块不替引擎编造版本号。
"""
from __future__ import annotations

import re
from pathlib import Path

# 只认 front-matter 里那一条：`version: "6.10.0"` / `version: 6.10.0`
_VERSION_RE = re.compile(r'^\s*version:\s*"?([0-9][0-9A-Za-z.\-]*)"?\s*$', re.MULTILINE)


def read_skill_version(skill_md: Path) -> str | None:
    """返回形如 `6.10.0` 的版本串；文件缺失/读不动/没声明都返回 None。"""
    try:
        text = skill_md.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    # 只看文件开头的 front-matter 段，避免命中正文里举例用的 version: 字样
    if not text.startswith("---"):
        return None
    head = text.split("---", 2)[1] if text.count("---") >= 2 else ""
    m = _VERSION_RE.search(head)
    return m.group(1) if m else None
