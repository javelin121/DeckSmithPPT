"""`route_probe` 自身的看守：防止「摊平读空」把契约检查变成假绿。

被守的两条检查（`agent_settings_guard_test`、`permission_hardening_test`）都是
「实现侧集合 vs 契约侧集合」的比对。如果摊平器哪天在新版 FastAPI 下读回**空集**，
「后端有但契约没写」这条会绿，「契约有但后端没实现」会红——看起来像真缺陷，
实际是探针瞎了。更坏的情况是两条都绿（契约也空）。所以这里不比对契约，
只钉**探针必须看得见实现**这一件事：

1. 总数有下限（当前实测 70 条接口，钉 40 条为下限，够宽松不误伤）；
2. 若干条**确定存在**的接口必须被枚举到（含藏在 `_IncludedRouter` 里的管理端）；
3. 反证：直接遍历 `app.routes` 取 `.path` 的老写法必须**看不见**管理端接口——
   证明本探针不是可有可无的包装，而是修掉了一个真实读法缺陷。
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO / "packages" / "backend" / "src"), str(REPO / "tests" / "contract")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.main import app  # noqa: E402
from route_probe import endpoint_set, paths  # noqa: E402

# 确定在实现里的接口（跨 router 分布：顶层、admin 路由器、credits 路由器）
_MUST_SEE = {
    "/api/engines",
    "/api/decks",
    "/api/admin/settings",
    "/api/admin/providers",
    "/api/auth/me",
}


def test_探针枚举到全部已知接口且数量有下限():
    got = paths(app)
    missing = sorted(_MUST_SEE - got)
    assert not missing, f"route_probe 读不到这些确实存在的接口：{missing}"
    assert len(endpoint_set(app)) >= 40, (
        f"只枚举出 {len(endpoint_set(app))} 条接口（下限 40）——"
        "探针大概率在新版路由结构下读空了，依赖它的契约检查此刻不可信"
    )


def test_老写法读不见管理端接口_所以探针不是多余包装():
    naive = {getattr(r, "path", "") for r in app.routes}
    assert "/api/admin/settings" not in naive, (
        "直接遍历 app.routes 已能取到 .path——fastapi 若改回摊平，"
        "请把 route_probe 一并简化，别留着无人守的分支"
    )
    assert "/api/admin/settings" in paths(app), "探针与老写法的差集正是它存在的理由"
