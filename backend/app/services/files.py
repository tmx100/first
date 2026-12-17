"""静态资源上传与路径合法性校验。

安全要点：
1. 扩展名 + 文件魔数（GLB 头 glTF / MP3 帧同步 / 图片由 Pillow 解码）双重校验；
2. 上传文件一律用 UUID 重命名，不采用用户文件名，杜绝路径穿越；
3. 文物表单提交的静态路径必须在白名单目录内且文件真实存在，不信任前端任意路径。
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile, status
from mutagen.mp3 import MP3
from PIL import Image, ImageOps, UnidentifiedImageError

from ..config import settings

MODEL_PATH_RE = re.compile(r"^/static/models/[A-Za-z0-9_\-/]+\.glb$")
IMAGE_PATH_RE = re.compile(r"^/static/images/[A-Za-z0-9_\-/]+\.(png|jpg|jpeg|webp)$")

MB = 1024 * 1024


def _static_root() -> Path:
    root = settings.static_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _disk_path(url_path: str) -> Path:
    """把 /static/... 映射为磁盘绝对路径，并确保不会逃出 static 目录。"""
    rel = url_path[len("/static/"):]
    root = _static_root()
    target = (root / rel).resolve()
    if root not in target.parents and target != root:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "非法的资源路径")
    return target


async def _read_limited(file: UploadFile, max_mb: int, label: str) -> bytes:
    limit = max_mb * MB
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(MB)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE,
                f"{label}大小超过限制（最大 {max_mb}MB）",
            )
        chunks.append(chunk)
    if total == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{label}为空文件")
    return b"".join(chunks)


def _save_bytes(url_path: str, data: bytes) -> None:
    target = _disk_path(url_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def _month_dir() -> str:
    return datetime.now().strftime("%Y%m")


def safe_original_name(name: str | None) -> str:
    raw = (name or "file").replace("\\", "/").split("/")[-1]
    return raw[:80] or "file"


async def save_model(file: UploadFile) -> dict[str, Any]:
    """保存 GLB 模型：校验扩展名、大小与 glTF 二进制头。"""
    original = safe_original_name(file.filename)
    if not original.lower().endswith(".glb"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "模型仅支持 .glb 格式")

    data = await _read_limited(file, settings.max_model_mb, "模型文件")
    if len(data) < 20:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "GLB 文件内容不完整")
    if data[:4] != b"glTF":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "文件不是有效的 GLB（缺少 glTF 魔数）")

    version = int.from_bytes(data[4:8], "little")
    if version != 2:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"仅支持 glTF 2.0 的 GLB 文件（当前版本 {version}）")

    rel = f"models/uploads/{_month_dir()}/{uuid.uuid4().hex}.glb"
    url_path = f"/static/{rel}"
    _save_bytes(url_path, data)
    return {"path": url_path, "url": url_path, "file_name": original, "size_bytes": len(data)}


async def save_image(file: UploadFile) -> dict[str, Any]:
    """保存封面图：Pillow 解码校验后统一转为 WebP 并压缩到 1280px 内。"""
    original = safe_original_name(file.filename)
    if not original.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "图片仅支持 png / jpg / jpeg / webp")

    data = await _read_limited(file, settings.max_image_mb, "图片")
    try:
        with Image.open(BytesIO(data)) as probe:
            probe.verify()
        with Image.open(BytesIO(data)) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
            im.thumbnail((1280, 1280))
            out = BytesIO()
            im.save(out, "WEBP", quality=82, method=4)
            width, height = im.size
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "图片文件损坏或格式不受支持")

    payload = out.getvalue()
    rel = f"images/uploads/{_month_dir()}/{uuid.uuid4().hex}.webp"
    url_path = f"/static/{rel}"
    _save_bytes(url_path, payload)
    return {
        "path": url_path,
        "url": url_path,
        "file_name": original,
        "size_bytes": len(payload),
        "width": width,
        "height": height,
    }


async def save_audio(file: UploadFile) -> dict[str, Any]:
    """保存 MP3 语音：校验扩展名、帧同步头，并用 mutagen 解析真实时长。"""
    original = safe_original_name(file.filename)
    if not original.lower().endswith(".mp3"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "语音仅支持 .mp3 格式")

    data = await _read_limited(file, settings.max_audio_mb, "语音文件")
    looks_id3 = data[:3] == b"ID3"
    looks_frame = len(data) > 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0
    if not (looks_id3 or looks_frame):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "文件不是有效的 MP3 音频")

    try:
        duration = float(MP3(BytesIO(data)).info.length)
    except Exception:  # mutagen 的异常类型较多，统一视为解析失败
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "MP3 解析失败，文件可能已损坏")
    if duration <= 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "MP3 时长为 0，文件可能已损坏")

    rel = f"audio/uploads/{_month_dir()}/{uuid.uuid4().hex}.mp3"
    url_path = f"/static/{rel}"
    _save_bytes(url_path, data)
    return {
        "path": url_path,
        "url": url_path,
        "original_name": original,
        "duration_sec": round(duration, 2),
        "size_bytes": len(data),
        "mime_type": "audio/mpeg",
    }


def validate_model_path(path: str | None, *, required: bool = True) -> None:
    if path is None:
        if required:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "请先上传文物模型（.glb）")
        return
    if ".." in path or not MODEL_PATH_RE.match(path):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "模型路径非法，必须位于 /static/models/ 下且为 .glb")
    disk = _disk_path(path)
    if not disk.is_file():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "模型文件不存在，请重新上传")


def validate_fragment_model_path(path: str | None) -> None:
    if path is None:
        return
    validate_model_path(path, required=False)


def validate_cover_path(path: str | None) -> None:
    if path is None:
        return
    if ".." in path or not IMAGE_PATH_RE.match(path):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "封面路径非法，必须位于 /static/images/ 下")
    if not _disk_path(path).is_file():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "封面图片不存在，请重新上传")
