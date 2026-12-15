"""认证与权限测试：登录、注册、改密、角色守卫。"""
from __future__ import annotations

from .conftest import VISITOR_PASSWORD, VISITOR_USERNAME, _headers, _login

API = "/api/v1"


def test_health_and_public_config(client):
    health = client.get(f"{API}/health")
    assert health.status_code == 200
    assert health.json()["data"]["status"] == "ok"

    cfg = client.get(f"{API}/auth/config")
    assert cfg.status_code == 200
    assert cfg.json()["data"]["allow_register"] is True


def test_seeded_accounts_can_login_with_distinct_roles(client):
    admin = client.post(f"{API}/auth/login", json={"username": "admin", "password": "admin123"})
    visitor = client.post(f"{API}/auth/login", json={"username": "visitor", "password": "user123"})
    assert admin.status_code == visitor.status_code == 200
    assert admin.json()["data"]["user"]["role"] == "admin"
    assert visitor.json()["data"]["user"]["role"] == "user"
    # 绝不向前端泄露密码哈希
    assert "password_hash" not in admin.json()["data"]["user"]
    assert admin.json()["data"]["token_type"] == "bearer"


def test_login_failures_are_uniform(client):
    wrong_pwd = client.post(f"{API}/auth/login", json={"username": "admin", "password": "nope"})
    no_user = client.post(f"{API}/auth/login", json={"username": "ghost", "password": "nope"})
    assert wrong_pwd.status_code == 401
    assert no_user.status_code == 401
    assert wrong_pwd.json()["message"] == no_user.json()["message"]
    assert wrong_pwd.json()["code"] == 401


def test_register_login_and_change_password_flow(client):
    username = "cadet_a1"
    reg = client.post(f"{API}/auth/register", json={"username": username, "password": "secret123", "nickname": "新兵"})
    assert reg.status_code == 201, reg.text
    assert reg.json()["data"]["role"] == "user"  # 自助注册只能是普通用户
    assert reg.json()["data"]["nickname"] == "新兵"

    # 重名注册 → 409
    dup = client.post(f"{API}/auth/register", json={"username": username, "password": "secret123"})
    assert dup.status_code == 409

    # 注册参数校验 → 422（密码过短）
    bad = client.post(f"{API}/auth/register", json={"username": "cadet_b", "password": "123"})
    assert bad.status_code == 422
    assert bad.json()["code"] == 42200

    token = _login(client, username, "secret123")
    me = client.get(f"{API}/auth/me", headers=_headers(token))
    assert me.status_code == 200
    assert me.json()["data"]["username"] == username

    # 原密码错误 → 400
    bad_pwd = client.put(
        f"{API}/auth/password",
        headers=_headers(token),
        json={"old_password": "wrong-old", "new_password": "newpass456"},
    )
    assert bad_pwd.status_code == 400

    # 新密码不能与原密码相同 → 400
    same = client.put(
        f"{API}/auth/password",
        headers=_headers(token),
        json={"old_password": "secret123", "new_password": "secret123"},
    )
    assert same.status_code == 400

    ok = client.put(
        f"{API}/auth/password",
        headers=_headers(token),
        json={"old_password": "secret123", "new_password": "newpass456"},
    )
    assert ok.status_code == 200

    # 旧密码失效，新密码可登录
    assert client.post(f"{API}/auth/login", json={"username": username, "password": "secret123"}).status_code == 401
    assert client.post(f"{API}/auth/login", json={"username": username, "password": "newpass456"}).status_code == 200


def test_anonymous_requests_are_rejected(client):
    assert client.get(f"{API}/auth/me").status_code == 401
    assert client.get(f"{API}/exhibition/scene").status_code == 401
    assert client.get(f"{API}/admin/artifacts").status_code == 401
    # 非法 token
    forged = client.get(f"{API}/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert forged.status_code == 401


def test_normal_user_cannot_reach_admin_endpoints(client, user_headers):
    checks = [
        ("get", f"{API}/admin/artifacts", None),
        ("get", f"{API}/admin/audios", None),
        ("get", f"{API}/admin/users", None),
        ("get", f"{API}/admin/stats", None),
        ("post", f"{API}/admin/uploads/model", None),
        ("delete", f"{API}/admin/artifacts/1", None),
    ]
    for method, url, payload in checks:
        resp = client.request(method, url, headers=user_headers, json=payload)
        assert resp.status_code == 403, f"{method} {url} -> {resp.status_code}"
        assert resp.json()["message"] == "需要管理员权限"


def test_normal_user_can_read_exhibition(client, user_headers):
    resp = client.get(f"{API}/exhibition/scene", headers=user_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "hall" in data and "artifacts" in data


def test_disabled_account_token_is_revoked_immediately(client, admin_headers):
    """用户管理测试的一部分：禁用后旧 token 立即失效，重新启用后恢复。"""
    reg = client.post(f"{API}/auth/register", json={"username": "cadet_a2", "password": "secret123"})
    assert reg.status_code == 201
    uid = reg.json()["data"]["id"]
    token = _login(client, "cadet_a2", "secret123")
    headers = _headers(token)

    assert client.get(f"{API}/auth/me", headers=headers).status_code == 200

    off = client.patch(f"{API}/admin/users/{uid}/status", headers=admin_headers, json={"status": 0})
    assert off.status_code == 200
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 403
    assert client.post(f"{API}/auth/login", json={"username": "cadet_a2", "password": "secret123"}).status_code == 403

    on = client.patch(f"{API}/admin/users/{uid}/status", headers=admin_headers, json={"status": 1})
    assert on.status_code == 200
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 200


def test_visitor_password_constant_is_unchanged(client):
    """保证后续测试里 visitor 账号仍然可用（前置用例不应改动它）。"""
    assert _login(client, VISITOR_USERNAME, VISITOR_PASSWORD)
