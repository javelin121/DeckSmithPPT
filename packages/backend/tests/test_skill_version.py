"""技能版本可核对（2026-12-09 龚成提出「生成演示文件时看不出用的是哪版技能」）。

守三件事（发起即快照那条在 `tests/contract/skill_version_snapshot_test.py`，
那里才有真客户端与访客身份）：

1. **注册表按钩子派生**：`/api/engines` 每项都带 `skill_version`，值取自引擎的
   `skill_version()` 钩子（读上游 `SKILL.md` 的 `version:`），**不在文案里写死**——
   写死就会漂移：技能已升到 6.10.0，界面显示名当时还停在「6.6 版」。
2. **上游没声明就返回空**：guizang-ppt-skill 的说明书没有 `version:` 字段，
   钩子必须返回 None（界面整行不显示），不兜底成子模块短码、也不写「未标注」字样。
3. **老库补得了列**：生产升级路径靠 `_MIGRATIONS`，这里对一份没有该列的旧库真跑一遍。
"""
from __future__ import annotations

import importlib
import re
import sqlite3
from pathlib import Path

from app.core.db import run_startup_migrations
from app.engines.registry import ENGINE_REGISTRY, engine_class

# 声明了 version 的引擎（ppt-master 系注册名各自驱动一份说明书：v6/v8 分别指向对应上游线）
_DECLARED = ("ppt_master", "ppt_master_v6", "ppt_master_v8")


def _skill_md_of(engine_name: str) -> Path:
    """引擎实现模块里声明的说明书路径（钩子的取数来源，与界面同源）。"""
    cls = engine_class(engine_name)
    module = importlib.import_module(cls.__module__)
    return module._SKILL_MD  # noqa: SLF001  # 引擎自己声明的说明书路径


def test_注册表暴露技能版本且取自上游说明书():
    for name, entry in ENGINE_REGISTRY.items():
        assert "skill_version" in entry, f"{name} 的注册项没有 skill_version 键"

    for name in _DECLARED:
        entry = ENGINE_REGISTRY[name]
        upstream = re.search(r'^\s*version:\s*"?([^"\n]+)"?',
                             _skill_md_of(name).read_text(encoding="utf-8"), re.MULTILINE)
        assert upstream, f"{name} 的说明书里找不到 version 行，本测试的前置不成立"
        assert entry["skill_version"] == upstream.group(1).strip(), (
            f"{name} 界面版本 {entry['skill_version']!r} 与上游声明 "
            f"{upstream.group(1).strip()!r} 不一致——说明有人在文案里写死了版本"
        )


def test_上游未声明版本的引擎返回空界面不显示():
    """2026-12-09 龚成定口径：上游没标注版本的，界面**不显示**这一项。

    不兜底成子模块短码、也不写「未标注」之类的句子——那种串对用户没有解释力，
    要查当时钉的是哪次提交看仓库指针与发版记录，不占界面位置。
    """
    cls = engine_class("guizang_ppt")
    module = importlib.import_module(cls.__module__)
    declared = re.search(r'^\s*version:', (module._SKILL_DIR / "SKILL.md").read_text(encoding="utf-8"), re.MULTILINE)  # noqa: SLF001
    assert declared is None, "上游若已补上 version 字段，本测试的前置不成立，请改为守正向取值"
    assert ENGINE_REGISTRY["guizang_ppt"]["skill_version"] is None, (
        "读不到版本却返回了值——界面会出现一个冒充「技能版本」的字符串"
    )


def test_老库启动迁移能补出技能版本列(tmp_path):
    """生产升级路径：旧库没有这一列，靠 _MIGRATIONS 补上（可空列，不升 SCHEMA_VERSION）。"""
    db = tmp_path / "decksmith.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        """
        CREATE TABLE jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id VARCHAR(64) UNIQUE,
            project_id VARCHAR(64),
            title VARCHAR(255),
            pages INTEGER,
            status VARCHAR(16),
            engine VARCHAR(32),
            agent VARCHAR(16),
            content_style VARCHAR(64) DEFAULT 'marketing_promo',
            engine_params TEXT DEFAULT '{}',
            content TEXT,
            result_path VARCHAR(512),
            error TEXT,
            created_at VARCHAR(32),
            updated_at VARCHAR(32)
        );
        """
    )
    conn.commit()
    before = {r[1] for r in conn.execute("PRAGMA table_info(jobs)")}
    conn.close()
    assert "skill_version" not in before, "前置不成立：这份旧库已经有该列了"

    run_startup_migrations(db)

    after = {r[1] for r in sqlite3.connect(db).execute("PRAGMA table_info(jobs)")}
    assert "skill_version" in after, (
        f"迁移后仍没有 skill_version 列（现有列：{sorted(after)}）——"
        "线上老库升级后技能版本会整列为空，界面永远显示不出来"
    )
