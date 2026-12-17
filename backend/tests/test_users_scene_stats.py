"""用户管理、数据概览与场景版本号测试。"""
from __future__ import annotations

import re

API = "/api/v1"


def _register(client, username: str, password: str = "secret123") -> int:
    resp = client.post(f"{API}/auth/register", json={"username": username, "password": password})
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _login(client, username: str, password: str = "secret123") -> dict[str, str]:
    resp = client.post(f"{API}/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def test_user_list_filters_and_pagination(client, admin_headers):
    resp = client.get(f"{API}/admin/users", headers=admin_headers, params={"page_size": 100})
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert set(body.keys()) == {"items", "total", "page", "page_size"}
    by_name = {u["username"]: u for u in body["items"]}
    assert by_name["admin"]["role"] == "admin"
    assert by_name["visitor"]["role"] == "user"
    assert all("password_hash" not in u for u in body["items"])

    # 关键字检索
    kw = client.get(f"{API}/admin/users", headers=admin_headers, params={"keyword": "visitor"})
    assert kw.json()["data"]["total"] == 1 and kw.json()["data"]["items"][0]["username"] == "visitor"

    # 角色筛选
    only_admin = client.get(f"{API}/admin/users", headers=admin_headers, params={"role": "admin"})
    assert all(u["role"] == "admin" for u in only_admin.json()["data"]["items"])
    assert any(u["username"] == "admin" for u in only_admin.json()["data"]["items"])

    # 状态筛选
    disabled = client.get(f"{API}/admin/users", headers=admin_headers, params={"status": 0})
    assert all(u["status"] == 0 for u in disabled.json()["data"]["items"])

    # 分页
    page = client.get(f"{API}/admin/users", headers=admin_headers, params={"page": 1, "page_size": 2})
    assert len(page.json()["data"]["items"]) == 2
    page2 = client.get(f"{API}/admin/users", headers=admin_headers, params={"page": 2, "page_size": 2})
    ids1 = {u["id"] for u in page.json()["data"]["items"]}
    ids2 = {u["id"] for u in page2.json()["data"]["items"]}
    assert ids1.isdisjoint(ids2)

    # 非法查询参数 → 422
    assert client.get(f"{API}/admin/users", headers=admin_headers, params={"status": 5}).status_code == 422
    assert client.get(f"{API}/admin/users", headers=admin_headers, params={"role": "root"}).status_code == 422
    assert client.get(f"{API}/admin/users", headers=admin_headers, params={"page_size": 1000}).status_code == 422


def test_admin_self_protection(client, admin_headers):
    me = client.get(f"{API}/auth/me", headers=admin_headers).json()["data"]
    assert client.patch(f"{API}/admin/users/{me['id']}/status", headers=admin_headers, json={"status": 0}).status_code == 400
    assert client.patch(f"{API}/admin/users/{me['id']}/role", headers=admin_headers, json={"role": "user"}).status_code == 400
    # 非法取值
    assert client.patch(f"{API}/admin/users/{me['id']}/status", headers=admin_headers, json={"status": 3}).status_code == 422
    assert client.patch(f"{API}/admin/users/{me['id']}/role", headers=admin_headers, json={"role": "root"}).status_code == 422
    # 不存在的用户
    assert client.patch(f"{API}/admin/users/999999/status", headers=admin_headers, json={"status": 0}).status_code == 404
    assert client.patch(f"{API}/admin/users/999999/role", headers=admin_headers, json={"role": "admin"}).status_code == 404


def test_promote_then_demote_user(client, admin_headers):
    uid = _register(client, "cadet_role")
    user_headers = _login(client, "cadet_role")

    # 普通用户访问后台接口被拒
    assert client.get(f"{API}/admin/stats", headers=user_headers).status_code == 403

    promoted = client.patch(f"{API}/admin/users/{uid}/role", headers=admin_headers, json={"role": "admin"})
    assert promoted.status_code == 200 and promoted.json()["data"]["role"] == "admin"
    # 角色每请求从数据库校验，无需重新登录即可获得管理员权限
    assert client.get(f"{API}/admin/stats", headers=user_headers).status_code == 200

    # 新管理员可以管理业务数据
    assert client.get(f"{API}/admin/artifacts", headers=user_headers).status_code == 200

    demoted = client.patch(f"{API}/admin/users/{uid}/role", headers=admin_headers, json={"role": "user"})
    assert demoted.status_code == 200 and demoted.json()["data"]["role"] == "user"
    # 降级后旧 token 立即失去后台权限
    assert client.get(f"{API}/admin/artifacts", headers=user_headers).status_code == 403
    assert client.get(f"{API}/admin/stats", headers=user_headers).status_code == 403


def test_disable_admin_target_by_other_admin(client, admin_headers):
    uid = _register(client, "cadet_admin2")
    assert client.patch(f"{API}/admin/users/{uid}/role", headers=admin_headers, json={"role": "admin"}).status_code == 200
    headers2 = _login(client, "cadet_admin2")

    # 管理员 A 禁用管理员 B：允许（仍保留 A 这一名启用管理员）
    off = client.patch(f"{API}/admin/users/{uid}/status", headers=admin_headers, json={"status": 0})
    assert off.status_code == 200 and off.json()["data"]["status"] == 0
    # B 的 token 立即失效
    assert client.get(f"{API}/admin/stats", headers=headers2).status_code == 403
    # 重新启用
    on = client.patch(f"{API}/admin/users/{uid}/status", headers=admin_headers, json={"status": 1})
    assert on.status_code == 200
    assert client.get(f"{API}/admin/stats", headers=headers2).status_code == 200


def test_admin_stats(client, admin_headers):
    resp = client.get(f"{API}/admin/stats", headers=admin_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["artifact_total"] >= 1
    assert 0 < data["artifact_online"] <= data["artifact_total"]
    assert data["audio_total"] >= 2
    assert data["user_total"] >= 2
    assert "能量奇物" in data["categories"]
    assert 1 <= len(data["recent_artifacts"]) <= 5
    for item in data["recent_artifacts"]:
        assert set(item.keys()) == {"id", "code", "name", "category", "status", "updated_at"}


def test_scene_version_format_and_filtering(client, admin_headers, user_headers):
    scene = client.get(f"{API}/exhibition/scene", headers=user_headers).json()["data"]
    assert re.match(r"^v-\d+-[0-9a-f]{12}$", scene["scene_version"])
    # 列表按 sort_order 升序
    orders = []
    for a in scene["artifacts"]:
        orders.append(a["sort_order"])
    assert orders == sorted(orders)
    # 每个文物都带齐前端渲染所需字段
    for a in scene["artifacts"]:
        for key in ("id", "code", "name", "era", "summary", "description", "model_url", "transform", "interact"):
            assert key in a
        assert a["model_url"].startswith("/static/models/")
        assert len(a["transform"]["position"]) == 3 and len(a["transform"]["rotation"]) == 3
        assert a["transform"]["scale"] > 0
