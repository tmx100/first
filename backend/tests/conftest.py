"""pytest 公共夹具：使用独立的临时 SQLite 数据库与临时静态目录。

注意：所有环境变量必须在导入 `app.*` 之前设置，因为 `app.config.settings`
在模块导入时就会读取 `.env` 与环境变量并缓存。
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="srh_test_"))
_STATIC = _TMP / "static"
_SEED = _TMP / "seed"

for _sub in ("models/artifacts", "models/uploads", "audio", "images", "images/uploads"):
    (_STATIC / _sub).mkdir(parents=True, exist_ok=True)
_SEED.mkdir(parents=True, exist_ok=True)

# 伪造一个满足 GLB 头的静态文件（测试只校验存在性，不真正解析模型）
FAKE_GLB = b"glTF" + (2).to_bytes(4, "little") + (20).to_bytes(4, "little") + b"\x00" * 20


def _write(rel: str, data: bytes) -> None:
    (_STATIC / rel).parent.mkdir(parents=True, exist_ok=True)
    (_STATIC / rel).write_bytes(data)


_write("models/hall.glb", FAKE_GLB)
_write("models/artifacts/core.glb", FAKE_GLB)
_write("models/artifacts/core_fragments.glb", FAKE_GLB)
_write("audio/guide.mp3", b"ID3" + b"\x00" * 64)
_write("images/core.webp", b"RIFF\x00\x00\x00\x00WEBP")

# 种子清单：两段语音 + 一件文物，结构与 backend/seed/manifest.json 一致
(_SEED / "manifest.json").write_text(
    json.dumps(
        {
            "hall": {"model_url": "/static/models/hall.glb", "spawn": [0, 0, 7.2]},
            "audios": [
                {
                    "key": "guide",
                    "name": "展厅引导语音",
                    "audio_type": "hall_guide",
                    "file_path": "/static/audio/guide.mp3",
                    "duration_sec": 18.5,
                    "file_size_bytes": 1024,
                    "status": 1,
                },
                {
                    "key": "core",
                    "name": "零点核心讲解",
                    "audio_type": "artifact",
                    "file_path": "/static/audio/core.mp3",
                    "duration_sec": 12.0,
                    "file_size_bytes": 2048,
                    "status": 1,
                },
            ],
            "artifacts": [
                {
                    "code": "S1-CORE",
                    "name": "零点核心",
                    "category": "能量奇物",
                    "era": "星历 2187",
                    "summary": "悬浮于展台之上的多面晶体。",
                    "description": "据传是旧纪元轨道站的能量枢纽残片。",
                    "cover_image_path": "/static/images/core.webp",
                    "model_path": "/static/models/artifacts/core.glb",
                    "fragment_model_path": "/static/models/artifacts/core_fragments.glb",
                    "audio_key": "core",
                    "transform": {"position": [0, 1.75, 2.5], "rotation": [0, 0, 0], "scale": 1.35},
                    "collider": {"size": [0.8, 1.0, 0.8], "offset": [0, 0.5, 0]},
                    "interact": {"pickable": True, "fracturable": True, "click_distance": 5.0},
                    "status": 1,
                    "sort_order": 1,
                }
            ],
        },
        ensure_ascii=False,
        indent=2,
    ),
    encoding="utf-8",
)

os.environ.update(
    {
        "DATABASE_URL": f"sqlite:///{(_TMP / 'test.db').as_posix()}",
        "STATIC_DIR": str(_STATIC),
        "SEED_MANIFEST": str(_SEED / "manifest.json"),
        "AUTO_SEED": "true",
        "ALLOW_REGISTER": "true",
        "JWT_SECRET_KEY": "unit-test-secret",
        "SEED_ADMIN_USERNAME": "admin",
        "SEED_ADMIN_PASSWORD": "admin123",
        "SEED_USER_USERNAME": "visitor",
        "SEED_USER_PASSWORD": "user123",
        "MAX_IMAGE_MB": "2",
    }
)

from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SAMPLE_MP3 = FIXTURES / "sample.mp3"

TEST_USERNAME = "admin"
TEST_PASSWORD = "admin123"
VISITOR_USERNAME = "visitor"
VISITOR_PASSWORD = "user123"


@pytest.fixture(scope="session")
def tmp_static() -> Path:
    """测试专用静态目录（避免污染 backend/static）。"""
    return settings.static_dir


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    # with 语句触发 lifespan：建表 + 写入种子数据
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, username: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["access_token"]


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def admin_token(client: TestClient) -> str:
    return _login(client, TEST_USERNAME, TEST_PASSWORD)


@pytest.fixture(scope="session")
def user_token(client: TestClient) -> str:
    return _login(client, VISITOR_USERNAME, VISITOR_PASSWORD)


@pytest.fixture(scope="session")
def admin_headers(admin_token: str) -> dict[str, str]:
    return _headers(admin_token)


@pytest.fixture(scope="session")
def user_headers(user_token: str) -> dict[str, str]:
    return _headers(user_token)


def pytest_sessionfinish(session, exitstatus):  # noqa: ARG001
    """测试结束后清理临时目录。"""
    shutil.rmtree(_TMP, ignore_errors=True)
