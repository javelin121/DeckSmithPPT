"""任务级 token 消耗（token_usage）的取值、累加与派生规则。

契约见 docs/contracts/openapi.yaml 的 TokenUsage 与 docs/contracts/engine.schema.json
的 $defs.TokenUsage，口径决策见 docs/adr/ADR-016。

放在 core 供各引擎共用：四个引擎都是 `claude -p --output-format stream-json` 起子进程，
result 事件里 usage 的抽取与累加规则若各写一遍，resume 续跑的口径迟早写歪。

三条不变式：
1. 分项是 int 或 None。None 表示「引擎/网关未回报该项」，不是 0——本机走第三方兼容网关时
   cache_* 实测就是 null，把 null 记成 0 会让"这轮没吃缓存"的假象混进数字。
2. 四项全为 None 时整体为 None（未记录），绝不产出 total_tokens=0 的对象。
3. 累加时 None 按加法单位元处理且被已知值覆盖（首跑没报、续跑报了 cache_read，
   结果应保留 cache_read，而不是因为加过 None 就退回未知）。
"""

from __future__ import annotations

# 分项字段（顺序即详情展示顺序；与 CLI result.usage 的键一致）
USAGE_PARTS = (
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
)


def _as_int(value: object) -> int | None:
    """把上报值收敛成非负 int 或 None。

    网关可能给出 float、字符串、负数或缺字段；除 None 外只认非负整数，其余按未回报处理，
    避免脏值把派生总数带偏。bool 是 int 的子类，须先挡掉（True 记成 1 是假数据）。
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float) and value.is_integer():
        return int(value) if value >= 0 else None
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def usage_from_result(event: dict) -> dict | None:
    """从 claude stream-json 的 result 事件里取出 token_usage。

    result.usage 是整段会话的累计值（CLI 运行时构造处为 usage:this.totalUsage），
    不是末轮快照，所以一次任务内每个 result 事件只计一次、多个 result 之间做累加。

    Args:
        event: type=="result" 的事件 dict（或其等价物，含 usage 子字典）。

    Returns:
        TokenUsage 形态 dict（分项 + total_tokens）；四项都拿不到时返回 None。
    """
    raw = event.get("usage") if isinstance(event, dict) else None
    if not isinstance(raw, dict):
        return None
    return _build({key: _as_int(raw.get(key)) for key in USAGE_PARTS})


def usage_from_assistant(event: dict) -> dict | None:
    """从 claude stream-json 的 assistant 事件里取出这一次模型调用的 token_usage。

    ⚠ 不要拿它累加当会话总量：assistant 事件里的 `message.usage` 与 CLI 的 result.usage 口径不同
    （2026-12-01 实测按它累加是 result 的 2.5 倍、且 output_tokens 恒为 0）。
    要与 result.usage 同口径请用 `StreamUsageAccumulator`。这里只保留取值能力。
    """
    message = event.get("message") if isinstance(event, dict) else None
    if not isinstance(message, dict):
        return None
    return usage_from_result(message)


def _override_nonzero(current: dict | None, incoming: dict | None) -> dict | None:
    """CLI 的 H_6：输入侧三项 incoming 非零则覆盖、否则保留 current 的（message_delta 若没带输入侧，
    就用 message_start 的）；`output_tokens` 则按 nullish 覆盖（CLI 对它用的是 `??`，0 也覆盖——
    message_delta 的 output 是本段累计值，message_start 的只是初始值）。两边都没有的分项保持 None。"""
    if incoming is None:
        return dict(current) if current is not None else None
    if current is None:
        return dict(incoming)
    merged: dict[str, int | None] = {}
    for key in USAGE_PARTS:
        cur, new = current.get(key), incoming.get(key)
        if key == "output_tokens":
            merged[key] = new if new is not None else cur
        else:
            merged[key] = new if (new is not None and new > 0) else cur
    return _build(merged)


class StreamUsageAccumulator:
    """按 claude CLI 自己的 totalUsage 算法逐事件累计，与 result.usage **同口径**（ADR-016 决策四修订）。

    CLI（2.1.x 运行时）对每个模型调用只认三件事：`message_start` 取 message.usage（输入侧 + 初始 output），
    `message_delta` 用它的 usage 覆盖（输入侧三项非零才覆盖；output_tokens 按 nullish，因为它才是本段
    的累计值），`message_stop` 时把这段分项相加进 total。这里逐字复刻，所以被杀（取消/超时，result 永远不来）时拿它兜底计费，
    数量级与完成态的 result.usage 一致——按 assistant 事件累加会虚高 2.5 倍，不能用。

    只计主会话：带 parent_tool_use_id 的是子代理调用，CLI 的主 result.usage 不含它们（实测口径一致）。
    """

    def __init__(self) -> None:
        self.total: dict | None = None
        self._current: dict | None = None

    def feed(self, event: dict) -> dict | None:
        """喂一个 stream-json 事件；返回累计总量（None = 还没有任何一次模型调用完成）。"""
        if event.get("parent_tool_use_id"):
            return self.total
        ev = event.get("event") or {}
        kind = ev.get("type")
        if kind == "message_start":
            self._current = usage_from_result(ev.get("message") or {})
        elif kind == "message_delta":
            self._current = _override_nonzero(self._current, usage_from_result({"usage": ev.get("usage")}))
        elif kind == "message_stop":
            self.total = add_usage(self.total, self._current)
            self._current = None
        return self.total


class PartialUsageTracker:
    """把一次 pump 里累计到的用量落到 job.json 的 `usage_partial`（跨续跑段累加）。

    base 取 pump 启动时 job.json 里已有的 usage_partial（guizang --resume 续跑各段读同一份文件，天然累加）。
    每完成一次模型调用写一次；写失败只是少一个中途数字，不能打断日志流。
    """

    def __init__(self, read_job, write_job, job_id) -> None:
        self._read_job, self._write_job, self._job_id = read_job, write_job, job_id
        try:
            prev = read_job(job_id)
        except OSError:  # 基线读不到就当 0 起算；构造在 pump 的 try 里，不能让它把整条日志流带走
            prev = {}
        prev = prev if isinstance(prev, dict) else {}
        self._base = prev.get("usage_partial")
        self._acc = StreamUsageAccumulator()

    def feed(self, event: dict) -> dict | None:
        total = self._acc.feed(event)
        if total is None:
            return None
        merged = add_usage(self._base, total)
        try:
            self._write_job(self._job_id, usage_partial=merged)
        except OSError:
            pass
        return merged


def add_usage(total: dict | None, incoming: dict | None) -> dict | None:
    """按分项累加一次上报（同一任务 --resume 续跑会产生多个 result）。

    未知项（None）不参与求和、也不覆盖已知项；两边都为 None 的分项保持 None。
    incoming 为 None（该次未上报）时原样返回 total，不抹掉已有数字。
    """
    if incoming is None:
        return total
    if total is None:
        return dict(incoming)
    merged: dict[str, int | None] = {}
    for key in USAGE_PARTS:
        known, extra = total.get(key), incoming.get(key)
        if known is None:
            merged[key] = extra
        elif extra is None:
            merged[key] = known
        else:
            merged[key] = known + extra
    return _build(merged)


def _build(parts: dict[str, int | None]) -> dict | None:
    """由分项派生 total_tokens；四项全缺则整体为 None（未记录）。"""
    known = [v for v in parts.values() if v is not None]
    if not known:
        return None
    return {**parts, "total_tokens": sum(known)}


# ── 非 token 资产计量（ADR-040）：AI 配图按张分档 ──

#: 上游 image_gen.py:526-530 的 VALID_STATUSES 四态；只有这两态代表"成品已产出并进 deck"
#:（含外部工具补图），Pending/Failed 未产出成品不计费。
_BILLED_IMAGE_STATUSES = {"Generated", "Needs-Manual"}


def asset_usage_from_project(svg_dir, started_at):
    """从产物目录读 images/image_prompts.json，统计本次实际产出的配图（按档位分桶）。

    口径（ADR-040 决策 2）：
    - 只计 status ∈ {Generated, Needs-Manual} **且图片文件确实在 images/ 目录**的项；
    - 只计 mtime 晚于 started_at 的文件——revise 整包 copytree 会把源任务已计过费的
      旧图原样带过来（copytree 保留 mtime），不按 mtime 过滤就会重复计费；
    - image_size 原样作分桶键（1K/2K），未知值也如实进桶，计费侧只对已定价档位乘单价。

    Returns:
        dict：{"images": {"1K": n, ...}, "audio_seconds": 0}（manifest 可读即返回，0 张也是证据）；
        None：manifest 缺失/损坏/路径异常——调用方按 0 计费处理，不抛错、不阻断终态。
    """
    import json as _json

    try:
        project_dir = svg_dir.parent.resolve()
        images_dir = (project_dir / "images").resolve()
        # 双侧 resolve 防穿越（ADR-012 决策 6 纪律）：images 必须仍在产物项目目录内
        if not images_dir.is_relative_to(project_dir):
            return None
        manifest = images_dir / "image_prompts.json"
        data = _json.loads(manifest.read_text(encoding="utf-8"))
        items = data.get("items")
        if not isinstance(items, list):
            return None
        buckets: dict[str, int] = {}
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("status") not in _BILLED_IMAGE_STATUSES:
                continue
            filename = item.get("filename")
            if not filename:
                continue
            f = (images_dir / filename).resolve()
            # filename 不得借 ../ 越出 images 目录
            if not f.is_relative_to(images_dir) or not f.is_file():
                continue
            if started_at and f.stat().st_mtime <= started_at:
                continue  # 旧任务的图（revise copytree 带过来的），已计过费
            size = str(item.get("image_size") or "unknown")
            buckets[size] = buckets.get(size, 0) + 1
        return {"images": buckets, "audio_seconds": 0}
    except Exception:
        return None
