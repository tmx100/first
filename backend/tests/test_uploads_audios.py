"""文件上传（GLB / 图片 / MP3）与语音管理测试。"""
from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path

from PIL import Image

from .conftest import FAKE_GLB, SAMPLE_MP3

API = "/api/v1"
MODEL_UPLOAD_RE = re.compile(r"^/static/models/uploads/\d{6}/[0-9a-f]{32}\.glb$")
AUDIO_UPLOAD_RE = re.compile(r"^/static/audio/uploads/\d{6}/[0-9a-f]{32}\.mp3$")
IMAGE_UPLOAD_RE = re.compile(r"^/static/images/uploads/\d{6}/[0-9a-f]{32}\.webp$")


def _disk(tmp_static: Path, url_path: str) -> Path:
    """把 /static/... 映射到测试静态目录。"""
    return tmp_static / url_path[len("/static/"):]


def _png_bytes(size: tuple[int, int] = (64, 32), mode: str = "RGB") -> bytes:
    buf = BytesIO()
    Image.new(mode, size, (40, 120, 220) if mode == "RGB" else (40, 120, 220, 180)).save(buf, "PNG")
    return buf.getvalue()


# --------------------------------------------------------------------------
# 模型上传
# --------------------------------------------------------------------------
def test_upload_model_and_bind_to_artifact(client, admin_headers, tmp_static):
    resp = client.post(
        f"{API}/admin/uploads/model",
        headers=admin_headers,
        files={"file": ("my relic.glb", FAKE_GLB, "model/gltf-binary")},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert MODEL_UPLOAD_RE.match(data["path"]), data["path"]
    assert data["url"] == data["path"]
    assert data["file_name"] == "my relic.glb"
    assert data["size_bytes"] == len(FAKE_GLB)
    # 使用 UUID 重命名落盘，路径与原始文件名无关
    saved = _disk(tmp_static, data["path"])
    assert saved.is_file() and saved.read_bytes() == FAKE_GLB

    # 静态资源可直接下载
    served = client.get(data["path"])
    assert served.status_code == 200
    assert served.content == FAKE_GLB

    # 上传得到的路径可以直接用于新建文物（表单 → 上传 → 保存 的完整链路）
    payload = {
        "code": "T-UPLOAD",
        "name": "上传模型文物",
        "model_path": data["path"],
        "transform": {"position": [0, 1, 0], "rotation": [0, 0, 0], "scale": 1.0},
        "interact": {"pickable": True, "fracturable": True, "click_distance": 5.0},
    }
    created = client.post(f"{API}/admin/artifacts", headers=admin_headers, json=payload)
    assert created.status_code == 201, created.text
    assert created.json()["data"]["model_url"] == data["path"]
    client.delete(f"{API}/admin/artifacts/{created.json()['data']['id']}", headers=admin_headers)


def test_upload_model_validation(client, admin_headers):
    def upload(name: str, content: bytes):
        return client.post(f"{API}/admin/uploads/model", headers=admin_headers, files={"file": (name, content, "application/octet-stream")})

    assert upload("model.obj", b"v 0 0 0") .status_code == 400  # 仅支持 .glb
    assert upload("model.glb", b"").status_code == 400  # 空文件
    assert upload("model.glb", b"glTF" + b"\x02\x00\x00\x00").status_code == 400  # 长度不足
    assert upload("model.glb", b"NOPE" + b"\x02\x00\x00\x00" + b"\x00" * 40).status_code == 400  # 魔数错误
    assert upload("model.glb", b"glTF" + b"\x01\x00\x00\x00" + b"\x00" * 40).status_code == 400  # 非 glTF 2.0
    # 小写扩展名 / 大小写混合可以接受
    assert upload("RELIC.GLB", FAKE_GLB).status_code == 200


def test_uploads_require_admin(client, user_headers):
    resp = client.post(f"{API}/admin/uploads/model", headers=user_headers, files={"file": ("a.glb", FAKE_GLB, "model/gltf-binary")})
    assert resp.status_code == 403
    resp = client.post(f"{API}/admin/uploads/image", headers=user_headers, files={"file": ("a.png", _png_bytes(), "image/png")})
    assert resp.status_code == 403
    resp = client.post(
        f"{API}/admin/audios",
        headers=user_headers,
        files={"file": ("a.mp3", SAMPLE_MP3.read_bytes(), "audio/mpeg")},
        data={"name": "越权上传", "audio_type": "artifact"},
    )
    assert resp.status_code == 403


# --------------------------------------------------------------------------
# 图片上传
# --------------------------------------------------------------------------
def test_upload_image_converts_to_webp(client, admin_headers, tmp_static):
    resp = client.post(f"{API}/admin/uploads/image", headers=admin_headers, files={"file": ("cover.png", _png_bytes(), "image/png")})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert IMAGE_UPLOAD_RE.match(data["path"]), data["path"]
    assert (data["width"], data["height"]) == (64, 32)
    assert data["file_name"] == "cover.png"
    saved = _disk(tmp_static, data["path"])
    assert saved.is_file()
    with Image.open(saved) as im:
        assert im.format == "WEBP" and im.size == (64, 32)

    # 带透明通道的 PNG 保持 RGBA → WebP
    rgba = client.post(f"{API}/admin/uploads/image", headers=admin_headers, files={"file": ("a.png", _png_bytes(mode="RGBA"), "image/png")})
    assert rgba.status_code == 200

    # 超过 1280px 的图片会被等比压缩
    big = client.post(f"{API}/admin/uploads/image", headers=admin_headers, files={"file": ("big.jpg", _jpeg_bytes((2000, 1000)), "image/jpeg")})
    assert big.status_code == 200
    assert big.json()["data"]["width"] == 1280 and big.json()["data"]["height"] == 640

    # 上传得到的封面路径可以绑定到文物
    payload = {
        "code": "T-COVER",
        "name": "带封面文物",
        "model_path": "/static/models/artifacts/core.glb",
        "cover_image_path": data["path"],
        "transform": {"position": [0, 1, 0], "rotation": [0, 0, 0], "scale": 1.0},
        "interact": {"pickable": True, "fracturable": True, "click_distance": 5.0},
    }
    created = client.post(f"{API}/admin/artifacts", headers=admin_headers, json=payload)
    assert created.status_code == 201
    assert created.json()["data"]["cover_url"] == data["path"]
    client.delete(f"{API}/admin/artifacts/{created.json()['data']['id']}", headers=admin_headers)


def _jpeg_bytes(size: tuple[int, int]) -> bytes:
    buf = BytesIO()
    Image.new("RGB", size, (200, 80, 40)).save(buf, "JPEG", quality=80)
    return buf.getvalue()


def test_upload_image_validation(client, admin_headers):
    def upload(name: str, content: bytes):
        return client.post(f"{API}/admin/uploads/image", headers=admin_headers, files={"file": (name, content, "image/png")})

    assert upload("cover.gif", _png_bytes()).status_code == 400  # 不支持的扩展名
    assert upload("fake.png", b"this is not an image at all").status_code == 400  # 内容不是图片
    assert upload("empty.png", b"").status_code == 400
    # 超过 MAX_IMAGE_MB（测试环境设为 2MB）→ 413
    oversize = b"\x89PNG\r\n\x1a\n" + b"\x00" * (2 * 1024 * 1024 + 10)
    resp = upload("huge.png", oversize)
    assert resp.status_code == 413


# --------------------------------------------------------------------------
# 语音上传与管理
# --------------------------------------------------------------------------
def _find_audio(client, headers, name: str) -> dict | None:
    resp = client.get(f"{API}/admin/audios", headers=headers, params={"keyword": name, "page_size": 100})
    assert resp.status_code == 200
    for item in resp.json()["data"]["items"]:
        if item["name"] == name:
            return item
    return None


def _upload_audio(client, headers, name: str, audio_type: str, status: int = 1, file_bytes: bytes | None = None):
    return client.post(
        f"{API}/admin/audios",
        headers=headers,
        files={"file": ("narrative.mp3", file_bytes if file_bytes is not None else SAMPLE_MP3.read_bytes(), "audio/mpeg")},
        data={"name": name, "audio_type": audio_type, "status": str(status)},
    )


def test_upload_audio_and_validation(client, admin_headers, tmp_static):
    resp = _upload_audio(client, admin_headers, "临时讲解语音", "artifact")
    assert resp.status_code == 201, resp.text
    data = resp.json()["data"]
    assert AUDIO_UPLOAD_RE.match(data["file_path"]), data["file_path"]
    assert data["url"] == data["file_path"]
    assert data["audio_type"] == "artifact"
    assert data["duration_sec"] > 0.5  # 由 mutagen 解析出的真实时长
    assert data["file_size_bytes"] == SAMPLE_MP3.stat().st_size
    assert data["mime_type"] == "audio/mpeg"
    assert data["referenced_count"] == 0 and data["is_active_guide"] is False
    assert _disk(tmp_static, data["file_path"]).is_file()

    # 可在管理列表中检索到
    listed = client.get(f"{API}/admin/audios", headers=admin_headers, params={"audio_type": "artifact", "keyword": "临时讲解语音"})
    assert listed.status_code == 200
    assert any(item["id"] == data["id"] for item in listed.json()["data"]["items"])
    assert all(item["audio_type"] == "artifact" for item in listed.json()["data"]["items"])

    # 非法文件
    assert _upload_audio(client, admin_headers, "坏语音", "artifact", file_bytes=b"not an mp3 file").status_code == 400
    assert _upload_audio(client, admin_headers, "空语音", "artifact", file_bytes=b"").status_code == 400
    wrong_ext = client.post(
        f"{API}/admin/audios",
        headers=admin_headers,
        files={"file": ("voice.wav", SAMPLE_MP3.read_bytes(), "audio/wav")},
        data={"name": "格式错误", "audio_type": "artifact"},
    )
    assert wrong_ext.status_code == 400
    no_name = client.post(
        f"{API}/admin/audios",
        headers=admin_headers,
        files={"file": ("v.mp3", SAMPLE_MP3.read_bytes(), "audio/mpeg")},
        data={"name": "   ", "audio_type": "artifact"},
    )
    assert no_name.status_code in (400, 422)

    # 将新语音绑定给文物后，删除被引用语音 → 409；解除绑定后可删除
    payload = {
        "code": "T-AUDIO",
        "name": "绑定语音文物",
        "model_path": "/static/models/artifacts/core.glb",
        "audio_id": data["id"],
        "transform": {"position": [0, 1, 0], "rotation": [0, 0, 0], "scale": 1.0},
        "interact": {"pickable": True, "fracturable": True, "click_distance": 5.0},
    }
    art = client.post(f"{API}/admin/artifacts", headers=admin_headers, json=payload)
    assert art.status_code == 201, art.text
    art_id = art.json()["data"]["id"]

    # 被引用后：类型不可修改；删除返回 409
    assert client.put(f"{API}/admin/audios/{data['id']}", headers=admin_headers, json={"audio_type": "hall_guide"}).status_code == 400
    blocked = client.delete(f"{API}/admin/audios/{data['id']}", headers=admin_headers)
    assert blocked.status_code == 409
    assert "引用" in blocked.json()["message"]

    item = _find_audio(client, admin_headers, "临时讲解语音")
    assert item["referenced_count"] == 1

    # 文物改为不绑定语音 → 语音可删除
    payload_no_audio = {**payload, "audio_id": None}
    assert client.put(f"{API}/admin/artifacts/{art_id}", headers=admin_headers, json=payload_no_audio).status_code == 200
    assert client.delete(f"{API}/admin/audios/{data['id']}", headers=admin_headers).status_code == 200
    assert _find_audio(client, admin_headers, "临时讲解语音") is None
    # 静态文件保留（避免误删共享资源）
    assert _disk(tmp_static, data["file_path"]).is_file()

    client.delete(f"{API}/admin/artifacts/{art_id}", headers=admin_headers)


def test_audio_update_and_delete_protections(client, admin_headers):
    guide = _find_audio(client, admin_headers, "展厅引导语音")
    core = _find_audio(client, admin_headers, "零点核心讲解")
    assert guide and core
    assert guide["is_active_guide"] is True
    assert core["referenced_count"] >= 1

    # 引导语音类型不可改为文物讲解；被引用的语音不可改类型
    assert client.put(f"{API}/admin/audios/{guide['id']}", headers=admin_headers, json={"audio_type": "artifact"}).status_code == 400
    assert client.put(f"{API}/admin/audios/{core['id']}", headers=admin_headers, json={"audio_type": "hall_guide"}).status_code == 400

    # 改名 + 恢复
    renamed = client.put(f"{API}/admin/audios/{core['id']}", headers=admin_headers, json={"name": "零点核心讲解·修订"})
    assert renamed.status_code == 200 and renamed.json()["data"]["name"] == "零点核心讲解·修订"
    empty = client.put(f"{API}/admin/audios/{core['id']}", headers=admin_headers, json={"name": "   "})
    assert empty.status_code == 400
    restored = client.put(f"{API}/admin/audios/{core['id']}", headers=admin_headers, json={"name": "零点核心讲解"})
    assert restored.status_code == 200

    # 删除保护：被文物引用 / 正在使用的引导语音 → 409；不存在 → 404
    ref_delete = client.delete(f"{API}/admin/audios/{core['id']}", headers=admin_headers)
    assert ref_delete.status_code == 409 and "引用" in ref_delete.json()["message"]

    guide_delete = client.delete(f"{API}/admin/audios/{guide['id']}", headers=admin_headers)
    assert guide_delete.status_code == 409 and "引导语音" in guide_delete.json()["message"]

    assert client.delete(f"{API}/admin/audios/999999", headers=admin_headers).status_code == 404
    assert client.put(f"{API}/admin/audios/999999", headers=admin_headers, json={"name": "x"}).status_code == 404


def test_only_one_active_hall_guide(client, admin_headers, user_headers):
    old_guide = _find_audio(client, admin_headers, "展厅引导语音")
    assert old_guide is not None and old_guide["is_active_guide"] is True

    created = _upload_audio(client, admin_headers, "二期启动引导", "hall_guide", status=1)
    assert created.status_code == 201, created.text
    new_guide = created.json()["data"]
    assert new_guide["is_active_guide"] is True

    try:
        # 新引导启用后，旧引导被自动停用
        old_after = _find_audio(client, admin_headers, "展厅引导语音")
        assert old_after["id"] == old_guide["id"] and old_after["status"] == 0 and old_after["is_active_guide"] is False

        guides = client.get(f"{API}/admin/audios", headers=admin_headers, params={"audio_type": "hall_guide", "status": 1})
        active_ids = [a["id"] for a in guides.json()["data"]["items"]]
        assert active_ids == [new_guide["id"]]

        # 展厅自动使用新引导
        scene = client.get(f"{API}/exhibition/scene", headers=user_headers).json()["data"]
        assert scene["hall_guide"]["id"] == new_guide["id"]

        # 正在使用的引导不能删除；停用后展厅无引导语音
        assert client.delete(f"{API}/admin/audios/{new_guide['id']}", headers=admin_headers).status_code == 409
        disabled = client.put(f"{API}/admin/audios/{new_guide['id']}", headers=admin_headers, json={"status": 0})
        assert disabled.status_code == 200
        scene = client.get(f"{API}/exhibition/scene", headers=user_headers).json()["data"]
        assert scene["hall_guide"] is None

        # 重新启用旧引导
        reactivated = client.put(f"{API}/admin/audios/{old_guide['id']}", headers=admin_headers, json={"status": 1})
        assert reactivated.status_code == 200 and reactivated.json()["data"]["is_active_guide"] is True
        scene = client.get(f"{API}/exhibition/scene", headers=user_headers).json()["data"]
        assert scene["hall_guide"]["id"] == old_guide["id"]
    finally:
        # 清理：确保旧引导启用，并删除临时上传的新引导
        client.put(f"{API}/admin/audios/{old_guide['id']}", headers=admin_headers, json={"status": 1})
        client.put(f"{API}/admin/audios/{new_guide['id']}", headers=admin_headers, json={"status": 0})
        client.delete(f"{API}/admin/audios/{new_guide['id']}", headers=admin_headers)

    assert _find_audio(client, admin_headers, "二期启动引导") is None


def test_audio_list_filters_and_pagination(client, admin_headers):
    resp = client.get(f"{API}/admin/audios", headers=admin_headers, params={"page": 1, "page_size": 1})
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert set(body.keys()) == {"items", "total", "page", "page_size"}
    assert len(body["items"]) == 1 and body["total"] >= 2
