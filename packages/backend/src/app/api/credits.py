"""积分路由（ADR-036）。

权限：配置与全量流水一律 `require_admin`（与用户管理/系统设置同口径，前端隐藏只是体验）。
另有一个 `require_login` 的 `/api/credits/me` 只读接口，让使用者看见自己余额与近期明细——
这是为了解释"为什么发起被拦"，不开放任何写操作。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..core.auth import get_db, require_admin, require_login
from ..core.schemas import (
    CreditAccountOut, CreditChargeIn, CreditDefaultsIn, CreditDefaultsOut, CreditMeOut,
    CreditOverviewOut, CreditProviderOut, CreditTransactionOut,
)
from ..repository.credits import CreditRepo
from ..repository.users import UserRepo
from ..service.credits import credit_service

router = APIRouter()
_repo = CreditRepo()


def _display_map(db: Session) -> dict[str, str]:
    """user_id → 显示名，供积分页认出是谁（访客不在 users 表，落回短标识）。"""
    out: dict[str, str] = {}
    for u in UserRepo().list(db):
        name = (u.get("nickname") or u.get("username") or "").strip() or u.get("username")
        out[u["user_id"]] = name or u["user_id"]
    return out


def _account_display(acct, users: dict[str, str]) -> str:
    if acct.subject_kind == "user":
        return users.get(acct.subject_id, acct.subject_id)
    return f"访客 · {acct.subject_id[:8]}"


def _merged_accounts(db: Session) -> list[CreditAccountOut]:
    """列出所有注册用户（没建账的按余额 0、provisioned=false 显示）+ 已有账的访客/历史主体。

    根因修复：积分账本是懒建的（提交任务时才建行），只列已有账会让老用户在积分页凭空消失、
    管理员够不着。这里以 users 表为准逐个列出，再补上访客等有账但不在 users 表的主体。
    """
    accts = {a.subject_id: a for a in _repo.list_accounts(db)}
    rows: list[CreditAccountOut] = []
    for u in UserRepo().list(db):
        uid = u["user_id"]
        a = accts.pop(uid, None)
        name = (u.get("nickname") or u.get("username") or "").strip() or u.get("username") or uid
        rows.append(CreditAccountOut(
            subject_id=uid, subject_kind="user", display_name=name,
            balance_credits=(a.balance / 1_000_000) if a else 0.0,
            provisioned=a is not None,
            created_at=a.created_at if a else None,
            updated_at=a.updated_at if a else None,
        ))
    # 剩下没被 users 认领的账户：访客（或历史遗留主体）
    for a in accts.values():
        rows.append(CreditAccountOut(**credit_service.account_out(a, _account_display(a, _display_map(db)), True)))
    return rows


# ── 管理员：积分页 ──
@router.get("/api/admin/credits/overview", response_model=CreditOverviewOut)
def overview(db: Session = Depends(get_db), user=Depends(require_admin)):
    """身份账户（含未建账的注册用户）+ 模型来源池 + 默认发放额度，一次拉齐给积分页首屏。"""
    accounts = _merged_accounts(db)
    providers = [
        CreditProviderOut(
            provider_id=p.provider_id, name=p.name, agent_id=p.agent_id,
            is_active=bool(p.is_active),
            credit_balance=(p.credit_balance / 1_000_000) if p.credit_balance is not None else None,
        )
        for p in _repo.list_providers(db)
    ]
    d = credit_service.get_default_credits(db)
    return CreditOverviewOut(
        accounts=accounts, providers=providers,
        defaults=CreditDefaultsOut(**d),
    )


@router.get("/api/admin/credits/transactions", response_model=list[CreditTransactionOut])
def list_transactions(
    subject_id: str | None = Query(default=None),
    provider_id: str | None = Query(default=None),
    reason: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user=Depends(require_admin),
):
    rows = _repo.list_txns(db, subject_id=subject_id, provider_id=provider_id,
                           reason=reason, limit=limit, offset=offset)
    return [CreditTransactionOut(**o) for o in credit_service.txn_outs_with_job(db, rows)]


@router.post("/api/admin/credits/identity/{subject_id}/charge", response_model=CreditAccountOut)
def charge_identity(subject_id: str, body: CreditChargeIn, db: Session = Depends(get_db),
                    user=Depends(require_admin)):
    """给某身份充值/扣除（正=充、负=扣）。会按需自动建行，便于管理员先充值后让对方使用。"""
    if body.delta_credits == 0:
        raise HTTPException(status_code=400, detail="变动积分不能为 0")
    acct = credit_service.charge_identity(
        db, subject_id, body.delta_credits,
        reason="recharge" if body.delta_credits > 0 else "deduct",
        operator_id=getattr(user, "user_id", None))
    # charge_identity 返回 dict，这里取回账户出参
    obj = _repo.get_account(db, acct["subject_id"])
    return CreditAccountOut(**credit_service.account_out(obj, _account_display(obj, _display_map(db))))


@router.post("/api/admin/credits/provider/{provider_id}/charge", response_model=CreditProviderOut)
def charge_provider(provider_id: str, body: CreditChargeIn, db: Session = Depends(get_db),
                    user=Depends(require_admin)):
    """给某模型来源池充值/扣除（正=充、负=扣）。"""
    if body.delta_credits == 0:
        raise HTTPException(status_code=400, detail="变动积分不能为 0")
    res = credit_service.charge_provider(
        db, provider_id, body.delta_credits,
        reason="recharge" if body.delta_credits > 0 else "deduct",
        operator_id=getattr(user, "user_id", None))
    if res is None:
        raise HTTPException(status_code=404, detail="该模型来源不存在")
    p = _repo.get_provider(db, provider_id)
    return CreditProviderOut(
        provider_id=p.provider_id, name=p.name, agent_id=p.agent_id,
        is_active=bool(p.is_active),
        credit_balance=(p.credit_balance / 1_000_000) if p.credit_balance is not None else None,
    )


@router.put("/api/admin/credits/defaults", response_model=CreditDefaultsOut)
def set_defaults(body: CreditDefaultsIn, db: Session = Depends(get_db),
                 user=Depends(require_admin)):
    """设默认发放额度（新用户、新访客各一个数）。只影响之后新建的账户。"""
    d = credit_service.set_default_credits(
        db, new_user=body.new_user_credits, new_visitor=body.new_visitor_credits,
        operator_id=getattr(user, "user_id", None))
    return CreditDefaultsOut(**d)


# ── 使用者本人：只读自己的余额与明细（解释"为什么被拦"，不开放写）──
@router.get("/api/credits/me", response_model=CreditMeOut)
def my_transactions(limit: int = Query(default=50, ge=1, le=200),
                    db: Session = Depends(get_db), user=Depends(require_login)):
    acct = _repo.get_account(db, user.user_id)
    rows = _repo.list_txns(db, subject_id=user.user_id, limit=limit)
    return CreditMeOut(
        balance_credits=(acct.balance / 1_000_000) if acct else 0.0,
        transactions=[CreditTransactionOut(**o) for o in credit_service.txn_outs_with_job(db, rows)],
    )
