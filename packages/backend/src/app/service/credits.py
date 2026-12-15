"""积分业务逻辑（ADR-036）：默认额度、自动建行、发起闸、终态据实扣、管理员充扣、访客并入。

口径唯一来源见 `docs/adr/ADR-036-积分余额与消耗门控.md`。本层不懂 HTTP 之外的展示，
也不懂库里怎么放（在 `repository/credits.py`）；HTTP 错误只在 `check_gate` 里抛一次。

单位约定：函数内部一律「微积分」整数（`MICRO_PER_CREDIT = 1_000_000`）。
对契约/界面以「积分」呈现，进出本层用 `credits_to_micro` / `micro_to_credits` 换算。
因 1 积分 = 100 万 token，故任务扣分量（微积分）恰等于 `token_usage.total_tokens`。
"""
from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import HTTPException

from ..repository.credits import CreditRepo
from ..repository.jobs import JobRepo
from ..repository.settings import SystemSettingRepo

logger = logging.getLogger("decksmith.credits")

MICRO_PER_CREDIT = 1_000_000

#: 计费口径标识，随每条 consume 流水落库（ADR-036 消耗来源可核对）。
#: 现为平价：1 积分 = MICRO_PER_CREDIT token，不分输入/输出/缓存。日后分价须换标识、不得复用。
RATE_ID = "1_credit_per_1e6_tokens"

# ── 图音资产计价（ADR-040）──
# 定死为常量（龚成 2026-12-15 决策 A）：1K=3 积分/张、2K=6 积分/张，贴合千问官方
# qwen-image-3.0-pro ¥0.25/¥0.50 的 1:2 比。**不进模型来源档案字段**——AgentFieldSpec
# 纪律要求每字段必须带 env_var 且真写进配置文件，计价字段写进 Claude settings.json 的
# env 块是典型"假控件"（独立评审 N3）。将来要可配/调价：整表换 MEDIA_RATE_ID，不得复用。
MEDIA_UNIT_1K = 3  # 积分/张
MEDIA_UNIT_2K = 6  # 积分/张
MEDIA_RATE_ID = "qwen_image_pro_per_image_v1"  # 只表"哪套价目表"，单价不进名

#: 默认发放额度存进 system_settings 的键（不进 settings_catalog，故系统设置页不冒积分项 ——
#: 配置集中在积分页，与 ADR-036 决策八一致）。值即"微积分"整数。
KEY_DEFAULT_USER = "credit_default_new_user"
KEY_DEFAULT_VISITOR = "credit_default_new_visitor"
DEFAULT_NEW_USER_MICRO = 0
DEFAULT_NEW_VISITOR_MICRO = 0


def credits_to_micro(value: Any) -> int:
    """积分（数字，可小数）→ 微积分整数。非法值按 0。"""
    try:
        return int(round(float(value) * MICRO_PER_CREDIT))
    except (TypeError, ValueError):
        return 0


def micro_to_credits(micro: int | None) -> float | None:
    """微积分整数 → 积分（float，供 JSON）。None 原样 None（未配置语义）。"""
    if micro is None:
        return None
    return micro / MICRO_PER_CREDIT


class CreditService:
    """积分服务。方法第一参数是 db 会话。"""

    def __init__(self) -> None:
        self.repo = CreditRepo()
        self._settings = SystemSettingRepo()
        # 只为流水标出「哪条任务」与实扣回写用（ADR-036 消耗来源可核对），不碰任务的其它读写
        self._jobs_repo = JobRepo()

    # ── 默认发放额度（积分页读写）──
    def get_default_credits(self, db) -> dict:
        """读两个默认额度（积分 float）。未配置回内置默认。"""
        u = self._settings.get(db, KEY_DEFAULT_USER)
        v = self._settings.get(db, KEY_DEFAULT_VISITOR)
        return {
            "new_user_credits": micro_to_credits(
                DEFAULT_NEW_USER_MICRO if u is None else int(u)),
            "new_visitor_credits": micro_to_credits(
                DEFAULT_NEW_VISITOR_MICRO if v is None else int(v)),
        }

    def set_default_credits(self, db, *, new_user: float | None,
                            new_visitor: float | None, operator_id: str | None) -> dict:
        """写入默认额度（None=不改动该项）。只影响之后新建的账户，不回溯存量。"""
        if new_user is not None:
            self._settings.upsert(db, KEY_DEFAULT_USER, credits_to_micro(new_user), operator_id)
        if new_visitor is not None:
            self._settings.upsert(db, KEY_DEFAULT_VISITOR, credits_to_micro(new_visitor), operator_id)
        return self.get_default_credits(db)

    def _default_micro_for(self, db, kind: str) -> int:
        key = KEY_DEFAULT_USER if kind == "user" else KEY_DEFAULT_VISITOR
        fallback = DEFAULT_NEW_USER_MICRO if kind == "user" else DEFAULT_NEW_VISITOR_MICRO
        raw = self._settings.get(db, key)
        return fallback if raw is None else int(raw)

    # ── 账户：取，无则按默认额度自动建行 ──
    def ensure_account(self, db, subject_id: str, subject_kind: str, grant_default: bool = True):
        """返回该身份积分账户；不存在则建行。

        - grant_default=True（默认）：新用户注册、访客首次消耗时按对应默认额度起手。
        - grant_default=False：管理员主动给一个还没账的用户充值时，以 0 为基准起算，
          不把"默认额度"和"管理员给的具体数"叠加成两笔。
        """
        if not subject_id:
            return None
        acct = self.repo.get_account(db, subject_id)
        if acct is not None:
            return acct
        balance = self._default_micro_for(db, subject_kind) if grant_default else 0
        acct = self.repo.create_account(db, subject_id, subject_kind, balance)
        if balance:
            self.repo.add_txn(db, scope="identity", reason="grant_default", amount=balance,
                              subject_id=subject_id, subject_kind=subject_kind,
                              balance_after=acct.balance)
        return acct

    def get_balance(self, db, subject_id: str) -> int | None:
        acct = self.repo.get_account(db, subject_id)
        return acct.balance if acct else None

    # ── 发起闸：余额 > 0 才放行（不设最低 1 分线，见 ADR-036 决策三连带）──
    def check_gate(self, db, subject_id: str, provider_id: str | None) -> None:
        """积分不足则抛 HTTPException 拒绝发起。

        前提：调用方已对该身份 `ensure_account`（访客首用即在那一步按访客默认额度建行），
        本方法只读余额判定，不再建行，避免把身份 kind 猜错。
        - 身份池：账户缺失或余额 ≤ 0 → 拒（"积分不足"）。
        - 来源池：仅当本次将用的来源已配置额度（credit_balance 非 NULL）时参与判定；
          未配置的来源不受来源闸限制（ADR-036：NULL≠0）。
        """
        acct = self.repo.get_account(db, subject_id)
        if acct is None or acct.balance <= 0:
            raise HTTPException(status_code=409,
                                detail="积分不足，暂时无法发起。请联系管理员为账户充值。")
        if provider_id:
            pv = self.repo.get_provider(db, provider_id)
            if pv is not None and pv.credit_balance is not None and pv.credit_balance <= 0:
                raise HTTPException(status_code=409,
                                    detail="当前模型来源的积分已用尽，暂时无法发起。请联系管理员。")

    # ── 终态据实扣（在调度器认领到终态写入权后调用，天然不重复计费）──
    def consume_on_finalize(self, db, job_row: dict) -> int | None:
        """按 `token_usage.total_tokens` 扣身份池 + 来源池各一笔，各写一行流水。

        - 用量未记录（token_usage 为 NULL）→ 不扣，仅在身份侧写一行 usage_unrecorded（amount=0）做证据。
        - 身份缺失（存量任务 created_by 为空）→ 跳过身份侧，绝不凭空造账。
        - 来源未配置额度（credit_balance 为 NULL）→ 不动来源池（该来源本就不受闸）。

        返回按口径应扣的微积分（= total_tokens，任务烧掉的就是这么多），用量未记录返回 None；
        调用方据此回写 `jobs.credits_charged`。注意：身份缺失（存量 created_by 为空）且来源未配额度时
        两个池都不会被扣，但仍返回 cost——credits_charged 记的是「任务烧了多少」，不是「谁付了钱」
        （ADR-036 消耗来源可核对）。consume 两行都带 engine / 用量快照 / 计费口径，让一笔流水能自答
        「哪个引擎、烧了多少、按什么价」。
        """
        subject_id = job_row.get("created_by")
        task_type = job_row.get("task_type")
        job_id = job_row.get("job_id")
        provider_id = job_row.get("provider_id")
        engine = job_row.get("engine")
        # 只要是合法 TokenUsage 就原样快照（含分项）；取 total 的判法与下方一致
        usage = job_row.get("token_usage")
        usage_snap = usage if isinstance(usage, dict) else None

        total_tokens = None
        if isinstance(usage, dict) and isinstance(usage.get("total_tokens"), int):
            total_tokens = usage.get("total_tokens")

        # 用量未记录：身份侧留证据行，来源侧不记（没消耗可归属）。
        # 图音独立于 token 记录（ADR-040）：图生成了钱就花了，资产行照记——
        # 有图音返回其应扣（credits_charged=图音实扣），无则维持"未记录"语义 None。
        if not total_tokens:
            if subject_id:
                acct = self.repo.get_account(db, subject_id)
                self.repo.add_txn(
                    db, scope="identity", reason="usage_unrecorded", amount=0,
                    subject_id=subject_id, subject_kind=acct.subject_kind if acct else None,
                    job_id=job_id, task_type=task_type, engine=engine, rate=RATE_ID,
                    balance_after=acct.balance if acct else None)
            return self._charge_media_assets(db, job_row) or None

        cost = int(total_tokens)  # 微积分 == total_tokens

        # 身份池扣（允许负）；账户缺失（存量任务没建行）→ 不凭空造账，跳过身份侧
        # 身份行不补 provider_id：按来源筛流水的求和语义要保持"一行只动一个池"（ADR-036 决策八）
        if subject_id:
            acct = self.repo.get_account(db, subject_id)
            if acct is not None:
                new_bal = acct.balance - cost
                self.repo.set_account_balance(db, acct, new_bal)
                self.repo.add_txn(
                    db, scope="identity", reason="consume", amount=-cost,
                    subject_id=subject_id, subject_kind=acct.subject_kind,
                    job_id=job_id, task_type=task_type, balance_after=new_bal,
                    engine=engine, token_usage=usage_snap, rate=RATE_ID)

        # 来源池扣（仅当该来源已配置额度）
        if provider_id:
            pv = self.repo.get_provider(db, provider_id)
            if pv is not None and pv.credit_balance is not None:
                new_pbal = pv.credit_balance - cost
                self.repo.set_provider_credit(db, provider_id, new_pbal)
                self.repo.add_txn(
                    db, scope="provider", reason="consume", amount=-cost,
                    provider_id=provider_id, job_id=job_id, task_type=task_type,
                    balance_after=new_pbal, engine=engine, token_usage=usage_snap, rate=RATE_ID)

        # ── 图音资产计费（ADR-040）：只记账、不拦截（不在 check_gate 设 fork 前闸）。
        # 必须在 provider consume 块之后追加：credits_source_ui_test 对上面两个 consume
        # 锚点之间的源码做字符串切片守门，图音块插中间必红。本行也仍在 consume_and_stamp
        # 这个 chokepoint 内（唯一两个调用点都先过终态 CAS），无 (job_id,reason) 唯一约束
        # 也不会重复扣。资产计费独立于 token 是否记录——图生成了钱就花了，token 网关没回报
        # 也不该漏掉图音（故 0-token 早退分支同样走它）。
        media_cost = self._charge_media_assets(db, job_row)

        # credits_charged 记「任务烧了多少」：文本 + 图音合计；无图任务 media_cost=0，与旧口径完全一致
        return cost + media_cost

    def _charge_media_assets(self, db, job_row: dict) -> int:
        """按 job_row.asset_usage 对 AI 配图计费（双池，ADR-040）。返回图音应扣微积分。

        从 consume_on_finalize 拆出的私有段，**只能被它调用**（扣费幂等全靠
        consume_and_stamp 这个 chokepoint——credit_transactions 无 (job_id,reason)
        唯一约束，在别处另调即破坏"只扣一次"纪律）。
        """
        asset_usage = job_row.get("asset_usage") if isinstance(job_row.get("asset_usage"), dict) else None
        images = (asset_usage or {}).get("images") or {}
        n1 = int(images.get("1K") or 0)
        n2 = int(images.get("2K") or 0)
        if not (n1 or n2):
            return 0
        media_cost = (MEDIA_UNIT_1K * n1 + MEDIA_UNIT_2K * n2) * MICRO_PER_CREDIT
        # 流水自证：token_usage 快照列复用为 asset_usage 分桶快照（免加列，
        # 保持"一笔流水能自答烧了多少"的纪律）；传 dict 由 add_txn 统一编码
        media_snap = {"images": {"1K": n1, "2K": n2}}
        subject_id = job_row.get("created_by")
        task_type = job_row.get("task_type")
        job_id = job_row.get("job_id")
        engine = job_row.get("engine")
        if subject_id:
            acct = self.repo.get_account(db, subject_id)
            if acct is not None:
                new_bal = acct.balance - media_cost
                self.repo.set_account_balance(db, acct, new_bal)
                self.repo.add_txn(
                    db, scope="identity", reason="consume_media", amount=-media_cost,
                    subject_id=subject_id, subject_kind=acct.subject_kind,
                    job_id=job_id, task_type=task_type, balance_after=new_bal,
                    engine=engine, token_usage=media_snap, rate=MEDIA_RATE_ID)
        # 图音来源池（仅当已配额度，与文本来源完全同口径；未配则该行不写、
        # 图音档案额度页保持空白——ADR-040 后果段"条件成立"如实声明）
        media_provider_id = job_row.get("media_provider_id")
        if media_provider_id:
            mpv = self.repo.get_provider(db, media_provider_id)
            if mpv is not None and mpv.credit_balance is not None:
                new_pbal = mpv.credit_balance - media_cost
                self.repo.set_provider_credit(db, media_provider_id, new_pbal)
                self.repo.add_txn(
                    db, scope="provider", reason="consume_media", amount=-media_cost,
                    provider_id=media_provider_id, job_id=job_id, task_type=task_type,
                    balance_after=new_pbal, engine=engine, token_usage=media_snap,
                    rate=MEDIA_RATE_ID)
        return media_cost

    def consume_and_stamp(self, db, job_row: dict, jobs_repo) -> int | None:
        """终态扣费 + 把实扣回写 `jobs.credits_charged`（只在还没记过时，幂等）。

        两个调用点（调度器 `_finalize`、用户取消 `cancel`）都走这里，异常处理只写一遍：
        扣账异常不能把任务终态改判（终态已由 CAS 落定），记 error 日志、返回 None。
        """
        job_id = str(job_row.get("job_id") or "")
        try:
            cost = self.consume_on_finalize(db, job_row)
        except Exception:  # noqa: BLE001
            logger.exception("任务 %s 积分扣减失败（不影响任务终态）", job_id[:8])
            return None
        if cost is not None:
            try:
                jobs_repo.set_credits_charged_if_null(db, job_id, cost)
            except Exception:  # noqa: BLE001
                logger.exception("任务 %s 实扣回写失败（账本已扣，jobs.credits_charged 为空）", job_id[:8])
        return cost

    # ── 管理员充 / 扣 ──
    def charge_identity(self, db, subject_id: str, delta_credits: float, *,
                        reason: str, operator_id: str | None) -> dict:
        """对某身份余额加/减（delta 为积分，正=充、负=扣），写流水，返回新余额。

        管理员主动充扣：还没账的以 0 起算（不叠默认额度，见 ensure_account）。
        """
        acct = self.repo.get_account(db, subject_id) or self.ensure_account(db, subject_id, "user", grant_default=False)
        delta = credits_to_micro(delta_credits)
        new_bal = acct.balance + delta
        self.repo.set_account_balance(db, acct, new_bal)
        self.repo.add_txn(db, scope="identity", reason=reason, amount=delta,
                          subject_id=subject_id, subject_kind=acct.subject_kind,
                          balance_after=new_bal, operator_id=operator_id)
        return {"subject_id": subject_id, "balance_credits": micro_to_credits(new_bal)}

    def charge_provider(self, db, provider_id: str, delta_credits: float, *,
                        reason: str, operator_id: str | None) -> dict | None:
        """对某来源池余额加/减。未配置额度（NULL）的来源首次充扣时以 0 为基准起算。"""
        pv = self.repo.get_provider(db, provider_id)
        if pv is None:
            return None
        base = pv.credit_balance if pv.credit_balance is not None else 0
        delta = credits_to_micro(delta_credits)
        new_bal = base + delta
        self.repo.set_provider_credit(db, provider_id, new_bal)
        self.repo.add_txn(db, scope="provider", reason=reason, amount=delta,
                          provider_id=provider_id, balance_after=new_bal,
                          operator_id=operator_id)
        return {"provider_id": provider_id, "balance_credits": micro_to_credits(new_bal)}

    # ── 访客登录并入 ──
    def merge_visitor_into_user(self, db, visitor_id: str | None, user_id: str) -> int:
        """把访客积分账户余额并入用户账户，返回并入的微积分数（0=无访客账户/无需并入）。

        与登录内联认领项目同时机调用（见 api/auth.py）。并入后访客账户清零、用户账户累加。
        """
        if not visitor_id or not user_id or visitor_id == user_id:
            return 0
        vacct = self.repo.get_account(db, visitor_id)
        if vacct is None or vacct.balance == 0:
            return 0
        moved = vacct.balance
        uacct = self.repo.get_account(db, user_id) or self.ensure_account(db, user_id, "user", grant_default=False)
        self.repo.set_account_balance(db, vacct, 0)
        new_bal = uacct.balance + moved
        self.repo.set_account_balance(db, uacct, new_bal)
        self.repo.add_txn(db, scope="identity", reason="merge", amount=-moved,
                          subject_id=visitor_id, subject_kind="visitor", balance_after=0)
        self.repo.add_txn(db, scope="identity", reason="merge", amount=moved,
                          subject_id=user_id, subject_kind=uacct.subject_kind,
                          balance_after=new_bal, operator_id=user_id)
        logger.info("访客 %s 积分并入用户 %s：%s 微积分", visitor_id[:8], user_id[:8], moved)
        return moved

    # ── 出参组装（供 api/credits 与积分页）──
    def account_out(self, acct, display_name: str | None = None, provisioned: bool = True) -> dict:
        return {
            "subject_id": acct.subject_id,
            "subject_kind": acct.subject_kind,
            "display_name": display_name,
            "balance_credits": micro_to_credits(acct.balance),
            "provisioned": provisioned,
            "created_at": acct.created_at,
            "updated_at": acct.updated_at,
        }

    def txn_out(self, t) -> dict:
        usage = None
        if getattr(t, "token_usage", None):
            try:
                usage = json.loads(t.token_usage)
            except (TypeError, ValueError):
                usage = None
        return {
            "id": t.id,
            "scope": t.scope,
            "reason": t.reason,
            "amount_credits": micro_to_credits(t.amount),
            "subject_id": t.subject_id,
            "subject_kind": t.subject_kind,
            "provider_id": t.provider_id,
            "job_id": t.job_id,
            "task_type": t.task_type,
            # 消耗来源可核对（ADR-036）：引擎名 / 用量快照 / 计费口径；非 consume 行为 None
            "engine": getattr(t, "engine", None),
            "token_usage": usage,
            "rate": getattr(t, "rate", None),
            "balance_after_credits": micro_to_credits(t.balance_after),
            "operator_id": t.operator_id,
            "created_at": t.created_at,
        }

    def txn_outs_with_job(self, db, txns) -> list[dict]:
        """流水出参并给每行补 `job_title`（批量 IN 查 jobs，不逐行查）。

        账本早就有 job_id，界面却一直没显示——这一步让"哪笔任务扣的"在接口层就能回答。
        任务被级联删除或标题未回填时 job_title 为 None，界面回落显示短号。
        流水行自带的 engine（账本列）优先于 jobs.engine（联表值），两者本应一致。
        """
        outs = [self.txn_out(t) for t in txns]
        briefs = self._jobs_repo.job_briefs_by_ids(db, [o["job_id"] for o in outs if o.get("job_id")])
        for o in outs:
            brief = briefs.get(o.get("job_id") or "")
            o["job_title"] = brief["job_title"] if brief else None
            if not o.get("engine") and brief:
                o["engine"] = brief["engine"]
        return outs


credit_service = CreditService()
