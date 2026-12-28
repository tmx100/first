"""ORM 对象 → API 字典的统一序列化函数。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from .models import Artifact, Audio, User

DEFAULT_INTERACT = {"pickable": True, "fracturable": True, "explodable": True, "movable": True, "click_distance": 5.0}


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="seconds") if dt else None


def user_out(user: User) -> dict[str, Any]:
    """用户信息（绝不包含 password_hash）。"""
    return {
        "id": user.id,
        "username": user.username,
        "nickname": user.nickname,
        "email": user.email,
        "role": user.role.value,
        "status": user.status,
        "last_login_at": _iso(user.last_login_at),
        "created_at": _iso(user.created_at),
    }


def audio_out(audio: Audio, *, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": audio.id,
        "name": audio.name,
        "audio_type": audio.audio_type.value,
        "file_path": audio.file_path,
        "url": audio.file_path,
        "duration_sec": float(audio.duration_sec or 0),
        "file_size_bytes": audio.file_size_bytes,
        "mime_type": audio.mime_type,
        "status": audio.status,
        "created_at": _iso(audio.created_at),
        "updated_at": _iso(audio.updated_at),
    }
    if extra:
        data.update(extra)
    return data


def artifact_out(artifact: Artifact, *, include_disabled_audio: bool = False) -> dict[str, Any]:
    """文物输出结构：前台展厅与后台管理共用，字段与创建/更新请求体保持一致。"""
    interact = dict(DEFAULT_INTERACT)
    if isinstance(artifact.interact_config, dict):
        interact.update(artifact.interact_config)

    # 展厅只下发启用状态的讲解语音
    audio_data = None
    if artifact.audio is not None and (include_disabled_audio or artifact.audio.status == 1):
        audio_data = audio_out(artifact.audio)
        if not include_disabled_audio:
            # 展厅只需要播放所需字段，避免暴露后台状态字段
            audio_data = {
                "id": audio_data["id"],
                "name": audio_data["name"],
                "url": audio_data["url"],
                "duration_sec": audio_data["duration_sec"],
            }

    return {
        "id": artifact.id,
        "code": artifact.code,
        "name": artifact.name,
        "category": artifact.category,
        "era": artifact.era,
        "summary": artifact.summary,
        "description": artifact.description,
        "cover_image_path": artifact.cover_image_path,
        "cover_url": artifact.cover_image_path,
        "model_path": artifact.model_path,
        "model_url": artifact.model_path,
        "fragment_model_path": artifact.fragment_model_path,
        "fragment_model_url": artifact.fragment_model_path,
        "audio_id": artifact.audio_id,
        "audio": audio_data,
        "transform": {
            "position": [float(artifact.position_x), float(artifact.position_y), float(artifact.position_z)],
            "rotation": [float(artifact.rotation_x), float(artifact.rotation_y), float(artifact.rotation_z)],
            "scale": float(artifact.scale),
        },
        "collider": artifact.collider_config,
        "interact": interact,
        "status": artifact.status,
        "sort_order": artifact.sort_order,
        "created_at": _iso(artifact.created_at),
        "updated_at": _iso(artifact.updated_at),
    }
