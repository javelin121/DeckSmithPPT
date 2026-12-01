"""跨 FastAPI 版本可用的「实现侧接口」枚举器。

为什么要有这一层：`app.routes` 在 fastapi 0.141（starlette 1.7）里不再把 `include_router`
的内容摊平成一串带 `.path` 的路由对象，而是塞进 `_IncludedRouter` 包装（实测：顶层 12 项里
8 项没有 `.path`，`/api/admin/*` 的 16 条接口全部藏在包装里）。凡是直接
`for r in app.routes: r.path` 的写法都会把「实现里明明有」读成「没有」——
2026-11 那两条契约看守（管理端接口双向相等、废弃接口已下线）就是这么假红的。

这里只做一件事：把路由树递归摊平，产出 `(小写方法, path)` 集合。
不猜版本、不钉类名——将来 FastAPI 再换包装形状，只要还挂着 `routes` /
`original_router` 之一就照样能走通。
"""
from __future__ import annotations

from typing import Iterable, Iterator

_HTTP_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")


def iter_endpoints(app) -> Iterator[tuple[str, str]]:
    """深度优先摊平路由树，产出 `(method 小写, path)`。"""
    yield from _walk(list(app.routes))


def endpoint_set(app, *, prefix: str | None = None) -> set[tuple[str, str]]:
    out = set(iter_endpoints(app))
    if prefix:
        out = {(m, p) for m, p in out if p.startswith(prefix)}
    return out


def paths(app) -> set[str]:
    return {p for _, p in iter_endpoints(app)}


def _walk(nodes: Iterable) -> Iterator[tuple[str, str]]:
    for node in nodes:
        path = getattr(node, "path", None)
        methods = getattr(node, "methods", None)
        if path is not None and methods:
            for method in _HTTP_METHODS:
                if method in methods:
                    yield (method.lower(), path)
            # 有 path 的节点（Route/APIRoute）不再向下走：它没有子路由
            continue
        # 包装对象：不同版本叫法不同，两个都试
        for attr in ("routes", "original_router", "router"):
            child = getattr(node, attr, None)
            if child is None:
                continue
            child_routes = getattr(child, "routes", None)
            if child_routes:
                yield from _walk(list(child_routes))
