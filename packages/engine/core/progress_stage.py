"""首页落盘前那段「黑盒等待」的阶段归类（读侧展示专用，不碰状态机/计费）。

背景：三个真引擎（ppt_master / ppt_master_v6 / guizang_ppt）在第一页出来之前，
界面只有一个写死的 `stage_label`（如「正在生成 PPT」）+ 一个 0 页计数，用户看不到
「这段时间在干什么」。但引擎子进程的每个动作都已被 `_pump_run_stream` 蒸馏成一行
`⚙ 工具名 路径/命令` 写进 run.log——这就是判定的原始证据，三引擎格式完全一致。

本模块提供一份**通用分类器**：扫 run.log 的 `⚙` 行，按各引擎给的关键词表，返回
「证据已出现的最高阶段」。设计纪律：

- **只前进不回退**：取已出现证据的最高序号阶段，逐页阶段里若又回读规划参考也不退回。
- **只在有正证据时才推进**：没有任何匹配就返回 None，由调用方走兜底句，绝不臆测、
  不显示百分比、不编造阶段。
- **粗粒度但真实**：阶段边界靠脚本/参考文件名匹配；模型纯推理（如 guizang 的叙事弧
  规划）无可识别事件，不单列假阶段，并进前一步显示。

阶段词表按引擎分开定义于此，集中可见、可测；引擎只在自己 `get_progress` 里取用。
"""
from __future__ import annotations

from pathlib import Path

# 兜底句：首页前 run.log 里认不出任何已知阶段时用（不含「正在」前缀，由调用方拼）。
PRE_FIRST_PAGE_FALLBACK = "准备，即将生成第一页"

# ppt_master / ppt_master_v6 共用：quick-generate 首页前的三步（依据 quick-generate.md
# §2 与 AGENTS.md 命令表；关键词均按 run.log 里 `⚙ 工具名 路径/命令` 的小写提示串匹配）。
PPT_MASTER_PRE_FIRST_PAGE_STAGES: list[tuple[str, list[str]]] = [
    ("整理素材", ["source_to_md", "import-sources", "project_manager", "topic-research"]),
    (
        "规划大纲与设计",
        [
            "plan-core", "canvas-formats", "modes/_index", "visual-styles",
            "image-renderings", "chart-vocabulary", "table-vocabulary", "icons/readme",
        ],
    ),
    (
        "准备配图与图标",
        [
            "image_gen", "slice_images", "icon_sync", "analyze_images",
            "image_prompts", "visualization_recall", "image-searcher", "image-generator",
        ],
    ),
]

# guizang_ppt 专用：产物是单个 result.html，首页前实际只跑「读技能/版式参考」+「复制骨架」
# 两步（依据引擎 prompt engine.py:389-431 钉死的产出协议；中间的叙事弧规划无事件，并入第一步）。
GUIZANG_PRE_FIRST_PAGE_STAGES: list[tuple[str, list[str]]] = [
    ("阅读技能与版式规范", ["skill.md", "references/", "presenter-mode", "layouts", "themes"]),
    ("套用模板骨架", ["cp ", "template"]),
]


def read_run_log_text(job_dir: Path) -> str:
    """读任务目录里的 run.log 全文；读不到返回空串，绝不因日志缺失让状态查询本身失败。"""
    try:
        return (Path(job_dir) / "run.log").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def pre_first_page_label(run_log_text: str, stages: list[tuple[str, list[str]]]) -> str | None:
    """扫 run.log 的 `⚙` 事件行，返回 `stages` 中证据已出现的**最高**阶段标签。

    - 无任何 `⚙` 行命中 → 返回 None（调用方走兜底句）。
    - 单调取最高序号，不回退、不预测、不显示百分比。
    """
    best: int | None = None
    for line in run_log_text.splitlines():
        s = line.strip()
        if not s.startswith("⚙"):
            continue
        low = s.lower()
        for idx, (_label, keywords) in enumerate(stages):
            if any(kw in low for kw in keywords) and (best is None or idx > best):
                best = idx
    return stages[best][0] if best is not None else None
