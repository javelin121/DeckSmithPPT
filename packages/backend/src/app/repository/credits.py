"""积分账本的数据存取（ADR-036）。

只管"库里怎么放"，不懂扣费时机、不懂默认额度语义 —— 那些在 `service/credits.py`。
内部单位一律「微积分」整数：1 积分 = 100 万微积分；又因 1 积分 = 100 万 token，
故 1 微积分 = 1 token，任务扣分量（微积分）恰等于 Job.token_usage.total_tokens。
全程整数，杜绝余额反复加减的浮点漂移（ADR-036 决策六推荐②）。

返回 ORM 对象或纯 dict 视调用方需要；余额字段始终是整数微积分，换算交给上层。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select

from ..models import CreditAccount, CreditTransaction, AgentProvider


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class CreditRepo:
    """积分账户 / 流水 / 模型来源池的 CRUD。方法第一参数是 db 会话。"""

    # ── 身份积分账户 ──
    def get_account(self, db, subject_id: str) -> CreditAccount | None:
        return db.execute(
            select(CreditAccount).where(CreditAccount.subject_id == subject_id)
        ).scalar_one_or_none()

    def create_account(self, db, subject_id: str, subject_kind: str,
                       balance: int) -> CreditAccount:
        now = _now()
        acct = CreditAccount(
            subject_id=subject_id, subject_kind=subject_kind, balance=balance,
            created_at=now, updated_at=now,
        )
        db.add(acct)
        db.commit()
        db.refresh(acct)
        return acct

    def set_account_balance(self, db, acct: CreditAccount, balance: int) -> CreditAccount:
        acct.balance = int(balance)
        acct.updated_at = _now()
        db.commit()
        db.refresh(acct)
        return acct

    def list_accounts(self, db) -> list[CreditAccount]:
        return list(db.execute(
            select(CreditAccount).order_by(CreditAccount.created_at.desc(), CreditAccount.id.desc())
        ).scalars().all())

    # ── 模型来源积分池 ──
    def get_provider(self, db, provider_id: str) -> AgentProvider | None:
        return db.execute(
            select(AgentProvider).where(AgentProvider.provider_id == provider_id)
        ).scalar_one_or_none()

    def list_providers(self, db) -> list[AgentProvider]:
        return list(db.execute(
            select(AgentProvider).order_by(AgentProvider.created_at)
        ).scalars().all())

    def set_provider_credit(self, db, provider_id: str,
                            balance: int | None) -> AgentProvider | None:
        """写入来源池余额（微积分）；None=清空回"未配置"。"""
        row = self.get_provider(db, provider_id)
        if row is None:
            return None
        row.credit_balance = None if balance is None else int(balance)
        row.updated_at = _now()
        db.commit()
        db.refresh(row)
        return row

    # ── 流水 ──
    def add_txn(self, db, *, scope: str, reason: str, amount: int,
                subject_id: str | None = None, subject_kind: str | None = None,
                provider_id: str | None = None, job_id: str | None = None,
                task_type: str | None = None,
                balance_after: int | None = None,
                operator_id: str | None = None,
                engine: str | None = None, token_usage: dict | None = None,
                rate: str | None = None) -> CreditTransaction:
        txn = CreditTransaction(
            scope=scope, reason=reason, amount=int(amount),
            subject_id=subject_id, subject_kind=subject_kind, provider_id=provider_id,
            job_id=job_id, task_type=task_type, balance_after=balance_after,
            operator_id=operator_id,
            # 消耗来源可核对（ADR-036）：consume 行带引擎名 / 用量快照 / 计费口径
            engine=engine, token_usage=json.dumps(token_usage) if token_usage else None,
            rate=rate, created_at=_now(),
        )
        db.add(txn)
        db.commit()
        db.refresh(txn)
        return txn

    def list_txns(self, db, *, subject_id: str | None = None, provider_id: str | None = None,
                  job_id: str | None = None, reason: str | None = None,
                  limit: int = 50, offset: int = 0) -> list[CreditTransaction]:
        stmt = select(CreditTransaction).order_by(
            CreditTransaction.created_at.desc(), CreditTransaction.id.desc())
        if subject_id:
            stmt = stmt.where(CreditTransaction.subject_id == subject_id)
        if provider_id:
            stmt = stmt.where(CreditTransaction.provider_id == provider_id)
        if job_id:
            stmt = stmt.where(CreditTransaction.job_id == job_id)
        if reason:
            stmt = stmt.where(CreditTransaction.reason == reason)
        stmt = stmt.limit(limit).offset(offset)
        return list(db.execute(stmt).scalars().all())
