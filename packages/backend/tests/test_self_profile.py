"""自助改资料（PATCH /api/auth/me/profile 的后端底座）。

钉住与管理员那条 `UserRepo.update` 的区别：
- 自助那条**只动昵称/手机号**，且对所有登录角色（含 manager）都可改自己；
- 管理员那条拒绝动 manager（防越权改内置账号）——那是另一条路径，不受影响。
用户名、权限、密码都不在自助接口能力范围内。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_BACKEND_SRC = Path(__file__).resolve().parents[1] / "src"
_PACKAGES = Path(__file__).resolve().parents[2]
for p in (str(_BACKEND_SRC), str(_PACKAGES)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.models import Base, User, make_engine, make_session_factory  # noqa: E402
from app.repository.users import UserRepo  # noqa: E402


@pytest.fixture
def db(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'profile.db'}")
    Base.metadata.create_all(engine)
    s = make_session_factory(engine)()
    yield s
    s.close()


def _mk_user(db, user_id, role, nickname, phone=None):
    db.add(User(user_id=user_id, username=user_id, nickname=nickname, phone=phone,
                role=role, status="enabled", password_hash="x",
                created_at="2026-11-18T00:00:00+00:00", updated_at="2026-11-18T00:00:00+00:00"))
    db.commit()


def test_自助改昵称手机号_普通用户可改(db):
    _mk_user(db, "u1", "normal", "旧名", "111")
    out = UserRepo().update_self_profile(db, "u1", nickname="新名", phone="222")
    assert out["nickname"] == "新名" and out["phone"] == "222"


def test_自助改资料_manager也能改自己(db):
    # 与管理员那条 update() 关键差异：那条遇到 manager 返回 None；自助这条要放行本人
    _mk_user(db, "m1", "manager", "管理员")
    out = UserRepo().update_self_profile(db, "m1", nickname="大管家")
    assert out is not None and out["nickname"] == "大管家"
    # 对照：管理员那条 update() 确实拒绝动 manager
    assert UserRepo().update(db, "m1", nickname="强改") is None


def test_自助只动传入字段_缺字段不抹(db):
    _mk_user(db, "u2", "normal", "保持", "999")
    out = UserRepo().update_self_profile(db, "u2", nickname="只改这个")
    assert out["nickname"] == "只改这个" and out["phone"] == "999"  # phone 未传，保持原值


def test_自助改不存在用户返回None(db):
    assert UserRepo().update_self_profile(db, "ghost", nickname="x") is None
