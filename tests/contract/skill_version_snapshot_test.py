"""技能版本入库快照的契约：发起那一刻定版，之后不随技能升级而变。

为什么单独守这一条：出包会升级技能，而历史成品必须能用**当时**那版技能解释。
若界面去查当前注册表，昨天用 6.10.0 出的成品在下周升到 6.11 后就会显示成 6.11，
排查时会被引向「这版技能改坏了」的错误方向。
"""
from __future__ import annotations

from app.engines.registry import ENGINE_REGISTRY


def test_发起任务即写入技能版本快照(client, visitor):
    expected = ENGINE_REGISTRY["ppt_master_v6"]["skill_version"]
    assert expected, "前置不成立：注册表没读出 V6 的技能版本"

    r = client.post(
        "/api/decks",
        json={
            "engine": "ppt_master_v6", "engine_type": "output",
            "content": "# 版本快照验证\n\n## 一、要点\n\n内容", "pages": 2,
            "title": "版本快照验证",
        },
        cookies={"ds_visitor": visitor["visitor_id"]},
    )
    assert r.status_code == 202, r.text
    job = r.json()
    assert job["skill_version"] == expected, (
        f"受理响应里的技能版本是 {job['skill_version']!r}，发起时注册表值为 {expected!r}"
    )

    got = client.get(f"/api/jobs/{job['job_id']}").json()
    assert got["skill_version"] == expected, "读取路径丢了这一字段（入库了但没出参）"


def test_读不到版本的引擎任务字段为空不冒充(client, visitor):
    """guizang 上游没声明版本 → 任务字段为 null，界面整行不显示，绝不塞猜测值。"""
    assert ENGINE_REGISTRY["guizang_ppt"]["skill_version"] is None, "前置不成立：guizang 已能读到版本"
    r = client.post(
        "/api/decks",
        json={
            "engine": "guizang_ppt", "engine_type": "output",
            "content": "# 无版本引擎验证\n\n## 一、要点\n\n内容", "pages": 2,
            "title": "无版本引擎验证",
        },
        cookies={"ds_visitor": visitor["visitor_id"]},
    )
    assert r.status_code == 202, r.text
    assert r.json()["skill_version"] in (None, ""), (
        f"读不到版本却写出了 {r.json()['skill_version']!r}——界面会把它冒充成技能版本"
    )
