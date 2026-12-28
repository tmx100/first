"""文物 CRUD、场景同步与参数校验测试（管理员权限下的 /admin/artifacts）。"""
from __future__ import annotations

API = "/api/v1"
CORE_MODEL = "/static/models/artifacts/core.glb"


def make_payload(code: str, **overrides) -> dict:
    """构造一份合法的文物创建/更新请求体。"""
    payload = {
        "code": code,
        "name": "测试文物",
        "category": "能量奇物",
        "era": "星历 2200",
        "summary": "用于自动化测试的文物摘要。",
        "description": "用于自动化测试的文物详细介绍。",
        "cover_image_path": None,
        "model_path": CORE_MODEL,
        "fragment_model_path": None,
        "audio_id": None,
        "transform": {"position": [0.0, 1.2, 0.0], "rotation": [0.0, 0.0, 0.0], "scale": 1.0},
        "collider": None,
        "interact": {"pickable": True, "fracturable": True, "click_distance": 5.0},
        "status": 1,
        "sort_order": 10,
    }
    payload.update(overrides)
    return payload


def _scene(client, headers) -> dict:
    resp = client.get(f"{API}/exhibition/scene", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def _scene_ids(client, headers) -> set[int]:
    return {a["id"] for a in _scene(client, headers)["artifacts"]}


def _find_artifact(client, headers, code: str) -> dict:
    resp = client.get(f"{API}/admin/artifacts", headers=headers, params={"keyword": code, "page_size": 50})
    assert resp.status_code == 200
    for item in resp.json()["data"]["items"]:
        if item["code"] == code:
            return item
    raise AssertionError(f"未找到文物 {code}")


def _find_audio(client, headers, name: str) -> dict:
    resp = client.get(f"{API}/admin/audios", headers=headers, params={"keyword": name, "page_size": 50})
    assert resp.status_code == 200
    for item in resp.json()["data"]["items"]:
        if item["name"] == name:
            return item
    raise AssertionError(f"未找到语音 {name}")


def test_scene_contract_and_seed_data(client, admin_headers, user_headers):
    scene = _scene(client, user_headers)
    assert scene["scene_version"].startswith("v-")
    assert scene["hall"]["model_url"] == "/static/models/hall.glb"
    assert scene["hall"]["spawn"] == [0, 0, 7.2]
    # 种子数据包含一条启用的引导语音
    assert scene["hall_guide"] is not None
    assert scene["hall_guide"]["url"].startswith("/static/audio/")
    assert scene["hall_guide"]["name"] == "展厅引导语音"

    core = _find_artifact(client, admin_headers, "S1-CORE")
    in_scene = next(a for a in scene["artifacts"] if a["id"] == core["id"])
    assert in_scene["model_url"] == CORE_MODEL
    assert in_scene["fragment_model_url"] == "/static/models/artifacts/core_fragments.glb"
    assert in_scene["audio"]["name"] == "零点核心讲解"
    assert set(in_scene["audio"].keys()) == {"id", "name", "url", "duration_sec"}  # 展厅不暴露后台字段
    assert in_scene["transform"]["position"] == [0.0, 1.75, 2.5]
    assert in_scene["transform"]["scale"] == 1.35
    assert in_scene["collider"]["size"] == [0.8, 1.0, 0.8]
    assert in_scene["interact"]["click_distance"] == 5.0

    # 只下发启用文物
    assert all(a["status"] == 1 for a in scene["artifacts"])


def test_admin_artifact_crud_lifecycle(client, admin_headers):
    core_audio = _find_audio(client, admin_headers, "零点核心讲解")

    # --- 创建 ---
    resp = client.post(f"{API}/admin/artifacts", headers=admin_headers, json=make_payload("T-CRUD"))
    assert resp.status_code == 201, resp.text
    created = resp.json()["data"]
    aid = created["id"]
    assert created["code"] == "T-CRUD"
    assert created["model_url"] == CORE_MODEL
    assert created["cover_url"] is None
    assert created["audio"] is None
    assert created["status"] == 1
    assert created["transform"]["position"] == [0.0, 1.2, 0.0]
    assert created["interact"] == {"pickable": True, "fracturable": True, "explodable": True, "movable": True, "click_distance": 5.0}

    # 新文物立即出现在展厅场景中，场景版本号随数据变化
    assert aid in _scene_ids(client, admin_headers)

    # --- 查询：列表 / 关键字 / 分类 / 分页 ---
    listed = client.get(f"{API}/admin/artifacts", headers=admin_headers, params={"keyword": "T-CRUD"})
    assert listed.status_code == 200
    body = listed.json()["data"]
    assert body["total"] == 1 and body["items"][0]["id"] == aid
    assert set(body.keys()) == {"items", "total", "page", "page_size"}

    by_cat = client.get(f"{API}/admin/artifacts", headers=admin_headers, params={"category": "能量奇物", "page_size": 100})
    assert any(item["id"] == aid for item in by_cat.json()["data"]["items"])

    detail = client.get(f"{API}/admin/artifacts/{aid}", headers=admin_headers)
    assert detail.status_code == 200 and detail.json()["data"]["name"] == "测试文物"

    # --- 更新 ---
    update_payload = make_payload(
        "T-CRUD",
        name="零点核心·改",
        summary="更新后的摘要",
        description="更新后的详细介绍",
        cover_image_path="/static/images/core.webp",
        fragment_model_path="/static/models/artifacts/core_fragments.glb",
        audio_id=core_audio["id"],
        transform={"position": [1.0, 2.0, 3.0], "rotation": [0.0, 45.0, 0.0], "scale": 1.5},
        collider={"size": [1.0, 1.2, 1.0], "offset": [0.0, 0.6, 0.0]},
        interact={"pickable": False, "fracturable": False, "click_distance": 3.5},
        sort_order=5,
    )
    updated = client.put(f"{API}/admin/artifacts/{aid}", headers=admin_headers, json=update_payload)
    assert updated.status_code == 200, updated.text
    data = updated.json()["data"]
    assert data["name"] == "零点核心·改"
    assert data["cover_url"] == "/static/images/core.webp"
    assert data["audio"]["id"] == core_audio["id"]
    assert data["transform"] == {"position": [1.0, 2.0, 3.0], "rotation": [0.0, 45.0, 0.0], "scale": 1.5}
    assert data["collider"] == {"size": [1.0, 1.2, 1.0], "offset": [0.0, 0.6, 0.0]}
    assert data["interact"] == {"pickable": False, "fracturable": False, "explodable": True, "movable": True, "click_distance": 3.5}
    assert data["sort_order"] == 5

    # 展厅同步到更新后的数据
    scene_item = next(a for a in _scene(client, admin_headers)["artifacts"] if a["id"] == aid)
    assert scene_item["name"] == "零点核心·改"
    assert scene_item["audio"]["url"] == "/static/audio/core.mp3"
    assert scene_item["fragment_model_url"] == "/static/models/artifacts/core_fragments.glb"
    assert scene_item["interact"]["pickable"] is False

    # --- 上下架 ---
    off = client.patch(f"{API}/admin/artifacts/{aid}/status", headers=admin_headers, json={"status": 0})
    assert off.status_code == 200 and off.json()["data"] == {"id": aid, "status": 0}
    assert aid not in _scene_ids(client, admin_headers)  # 下架后展厅不再下发
    assert client.get(f"{API}/admin/artifacts/{aid}", headers=admin_headers).json()["data"]["status"] == 0

    admin_off_list = client.get(f"{API}/admin/artifacts", headers=admin_headers, params={"status": 0, "page_size": 100})
    assert any(item["id"] == aid for item in admin_off_list.json()["data"]["items"])
    assert all(item["status"] == 0 for item in admin_off_list.json()["data"]["items"])

    back = client.patch(f"{API}/admin/artifacts/{aid}/status", headers=admin_headers, json={"status": 1})
    assert back.status_code == 200 and aid in _scene_ids(client, admin_headers)
    # 非法状态值 → 422
    invalid = client.patch(f"{API}/admin/artifacts/{aid}/status", headers=admin_headers, json={"status": 2})
    assert invalid.status_code == 422

    # 下架（逻辑删除）后展厅排除；记录仍保留，重复删除幂等
    deleted = client.delete(f"{API}/admin/artifacts/{aid}", headers=admin_headers)
    assert deleted.status_code == 200 and deleted.json()["data"] == {"id": aid, "status": 0}
    assert aid not in _scene_ids(client, admin_headers)
    assert client.delete(f"{API}/admin/artifacts/{aid}", headers=admin_headers).status_code == 200
    assert client.get(f"{API}/admin/artifacts/{aid}", headers=admin_headers).json()["data"]["status"] == 0

    # 逻辑删除后的文物不再出现在后台默认列表（任何筛选/关键字都查不到）
    default_list = client.get(f"{API}/admin/artifacts", headers=admin_headers, params={"page_size": 100})
    assert default_list.status_code == 200
    assert all(item["id"] != aid for item in default_list.json()["data"]["items"])
    assert default_list.json()["data"]["total"] == len(default_list.json()["data"]["items"])
    for params in ({"keyword": "T-CRUD"}, {"status": 0}, {"status": 1}, {"category": "能量奇物", "page_size": 100}):
        rows = client.get(f"{API}/admin/artifacts", headers=admin_headers, params=params).json()["data"]
        assert all(item["id"] != aid for item in rows["items"]), params

    # 统计接口同样排除已删除文物：总数与在展数不包含它
    stats = client.get(f"{API}/admin/stats", headers=admin_headers)
    assert stats.status_code == 200
    stat_data = stats.json()["data"]
    assert aid not in {item["id"] for item in stat_data["recent_artifacts"]}
    assert stat_data["artifact_total"] == len(default_list.json()["data"]["items"])
    assert stat_data["artifact_online"] == sum(1 for item in default_list.json()["data"]["items"] if item["status"] == 1)

    # 已删除文物的原编号被释放（归档为 ~del{id} 后缀）：可用同一编号重新创建新文物
    recreated = client.post(
        f"{API}/admin/artifacts", headers=admin_headers, json=make_payload("T-CRUD", name="重建文物")
    )
    assert recreated.status_code == 201, recreated.text
    recreated_id = recreated.json()["data"]["id"]
    assert recreated_id != aid and recreated.json()["data"]["code"] == "T-CRUD"
    assert recreated_id in _scene_ids(client, admin_headers)
    client.delete(f"{API}/admin/artifacts/{recreated_id}", headers=admin_headers)


def test_create_artifact_rejects_bad_paths_and_references(client, admin_headers):
    guide_audio = _find_audio(client, admin_headers, "展厅引导语音")
    base = "T-BAD"

    def expect_400(field: str, value, code: str):
        resp = client.post(f"{API}/admin/artifacts", headers=admin_headers, json=make_payload(code, **{field: value}))
        assert resp.status_code == 400, f"{field}={value!r} -> {resp.status_code} {resp.text}"

    # 路径穿越 / 目录不对 / 文件不存在
    expect_400("model_path", "/static/models/../secret.glb", f"{base}P1")
    expect_400("model_path", "/static/audio/guide.mp3", f"{base}P2")
    expect_400("model_path", "/static/models/artifacts/missing.glb", f"{base}P3")
    expect_400("model_path", "/static/models/artifacts/core.obj", f"{base}P4")
    expect_400("fragment_model_path", "/static/models/../core.glb", f"{base}P5")
    expect_400("fragment_model_path", "/static/models/artifacts/nope.glb", f"{base}P6")
    expect_400("cover_image_path", "/static/images/missing.webp", f"{base}P7")
    expect_400("cover_image_path", "/static/images/core.gif", f"{base}P8")
    expect_400("cover_image_path", "/static/models/hall.glb", f"{base}P9")

    # 语音引用：不存在 / 类型不是“文物讲解”（引导语音）
    expect_400("audio_id", 999999, f"{base}A1")
    expect_400("audio_id", guide_audio["id"], f"{base}A2")
    # 显式空串路径按 None 处理（表单项留空的常见提交）
    ok_empty = client.post(
        f"{API}/admin/artifacts",
        headers=admin_headers,
        json=make_payload(f"{base}OK", cover_image_path="", fragment_model_path=""),
    )
    assert ok_empty.status_code == 201
    assert ok_empty.json()["data"]["cover_url"] is None
    assert ok_empty.json()["data"]["fragment_model_url"] is None
    client.delete(f"{API}/admin/artifacts/{ok_empty.json()['data']['id']}", headers=admin_headers)

    # 字段格式校验 → 422
    assert client.post(f"{API}/admin/artifacts", headers=admin_headers, json=make_payload("BAD CODE!")).status_code == 422
    assert client.post(
        f"{API}/admin/artifacts",
        headers=admin_headers,
        json=make_payload(f"{base}V1", transform={"position": [0, 1], "rotation": [0, 0, 0], "scale": 1}),
    ).status_code == 422
    assert client.post(
        f"{API}/admin/artifacts",
        headers=admin_headers,
        json=make_payload(f"{base}V2", transform={"position": [0, 1, 0], "rotation": [0, 0, 0], "scale": 0}),
    ).status_code == 422
    assert client.post(
        f"{API}/admin/artifacts",
        headers=admin_headers,
        json=make_payload(f"{base}V3", collider={"size": [0, 1, 1], "offset": [0, 0, 0]}),
    ).status_code == 422
    assert client.post(
        f"{API}/admin/artifacts",
        headers=admin_headers,
        json=make_payload(f"{base}V4", interact={"pickable": True, "fracturable": True, "click_distance": 99}),
    ).status_code == 422


def test_duplicate_code_conflicts(client, admin_headers):
    first = client.post(f"{API}/admin/artifacts", headers=admin_headers, json=make_payload("T-DUP1"))
    second = client.post(f"{API}/admin/artifacts", headers=admin_headers, json=make_payload("T-DUP2"))
    assert first.status_code == second.status_code == 201
    id1, id2 = first.json()["data"]["id"], second.json()["data"]["id"]

    dup = client.post(f"{API}/admin/artifacts", headers=admin_headers, json=make_payload("T-DUP1"))
    assert dup.status_code == 409

    # 更新为别人的编号 → 409；保留自己的编号 → 200
    conflict = client.put(f"{API}/admin/artifacts/{id2}", headers=admin_headers, json=make_payload("T-DUP1"))
    assert conflict.status_code == 409
    keep = client.put(f"{API}/admin/artifacts/{id2}", headers=admin_headers, json=make_payload("T-DUP2", name="改名"))
    assert keep.status_code == 200 and keep.json()["data"]["name"] == "改名"

    for aid in (id1, id2):
        client.delete(f"{API}/admin/artifacts/{aid}", headers=admin_headers)


def test_artifact_not_found(client, admin_headers):
    assert client.get(f"{API}/admin/artifacts/999999", headers=admin_headers).status_code == 404
    assert client.put(f"{API}/admin/artifacts/999999", headers=admin_headers, json=make_payload("T-404")).status_code == 404
    assert client.patch(f"{API}/admin/artifacts/999999/status", headers=admin_headers, json={"status": 1}).status_code == 404
    assert client.delete(f"{API}/admin/artifacts/999999", headers=admin_headers).status_code == 404
    # 展厅单件接口：不存在 → 404
    assert client.get(f"{API}/exhibition/artifacts/999999", headers=admin_headers).status_code == 404


def test_disabled_audio_is_hidden_from_exhibition(client, admin_headers, user_headers):
    core = _find_artifact(client, admin_headers, "S1-CORE")
    audio = _find_audio(client, admin_headers, "零点核心讲解")
    try:
        off = client.put(f"{API}/admin/audios/{audio['id']}", headers=admin_headers, json={"status": 0})
        assert off.status_code == 200 and off.json()["data"]["status"] == 0

        # 展厅不再下发被停用的讲解语音；后台仍可见绑定关系
        scene_item = next(a for a in _scene(client, user_headers)["artifacts"] if a["id"] == core["id"])
        assert scene_item["audio"] is None
        admin_item = client.get(f"{API}/admin/artifacts/{core['id']}", headers=admin_headers).json()["data"]
        assert admin_item["audio"]["status"] == 0

        # 停用的语音不能被新文物绑定
        resp = client.post(
            f"{API}/admin/artifacts", headers=admin_headers, json=make_payload("T-OFFAUDIO", audio_id=audio["id"])
        )
        assert resp.status_code == 400
        assert "已停用" in resp.json()["message"]

        # 展厅单件接口同样不含停用语音
        single = client.get(f"{API}/exhibition/artifacts/{core['id']}", headers=user_headers)
        assert single.status_code == 200 and single.json()["data"]["audio"] is None
    finally:
        restore = client.put(f"{API}/admin/audios/{audio['id']}", headers=admin_headers, json={"status": 1})
        assert restore.status_code == 200

    scene_item = next(a for a in _scene(client, user_headers)["artifacts"] if a["id"] == core["id"])
    assert scene_item["audio"] is not None and scene_item["audio"]["id"] == audio["id"]

    # 下架文物在展厅单件接口中不可访问
    off = client.patch(f"{API}/admin/artifacts/{core['id']}/status", headers=admin_headers, json={"status": 0})
    assert off.status_code == 200
    try:
        hidden = client.get(f"{API}/exhibition/artifacts/{core['id']}", headers=user_headers)
        assert hidden.status_code == 404
    finally:
        on = client.patch(f"{API}/admin/artifacts/{core['id']}/status", headers=admin_headers, json={"status": 1})
        assert on.status_code == 200
