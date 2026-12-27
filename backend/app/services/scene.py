"""展厅场景组装：只下发启用状态的文物、语音与当前生效的引导语音。"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..config import settings
from ..models import Artifact, Audio, AudioType
from ..serializers import artifact_out


def get_active_hall_guide(db: Session) -> Audio | None:
    """展厅引导语音：启用状态的 hall_guide 中最新更新的一条。"""
    stmt = (
        select(Audio)
        .where(Audio.audio_type == AudioType.hall_guide, Audio.status == 1)
        .order_by(Audio.updated_at.desc(), Audio.id.desc())
        .limit(1)
    )
    return db.scalars(stmt).first()


def _load_manifest() -> dict[str, Any]:
    path = settings.seed_manifest
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _scene_version(db: Session, artifacts: list[Artifact], guide: Audio | None) -> str:
    """根据文物与引导语音的更新时间生成版本号；任何变更都会改变它。"""
    parts = [f"{a.id}:{a.updated_at.isoformat() if a.updated_at else ''}" for a in artifacts]
    parts.append(f"guide:{guide.id if guide else 0}:{guide.updated_at.isoformat() if guide else ''}")
    digest = hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:12]
    return f"v-{len(artifacts)}-{digest}"


def build_scene(db: Session) -> dict[str, Any]:
    """组装展厅页面初始化所需的完整数据。"""
    artifacts = list(
        db.scalars(
            select(Artifact)
            .options(selectinload(Artifact.audio))
            .where(Artifact.status == 1, Artifact.deleted_at.is_(None))
            .order_by(Artifact.sort_order.asc(), Artifact.id.asc())
        ).all()
    )
    guide = get_active_hall_guide(db)
    manifest = _load_manifest()

    guide_out = None
    if guide is not None:
        guide_out = {
            "id": guide.id,
            "name": guide.name,
            "url": guide.file_path,
            "duration_sec": float(guide.duration_sec or 0),
        }

    return {
        "scene_version": _scene_version(db, artifacts, guide),
        "hall": {
            "name": manifest.get("hall", {}).get("name", "港通天下 · 海洋文明叙事展厅"),
            "model_url": manifest.get("hall", {}).get("model_url", "/static/models/hall.glb"),
            "spawn": manifest.get("hall", {}).get("spawn", [0.0, 0.0, 9.3]),
        },
        "hall_guide": guide_out,
        "artifacts": [artifact_out(a) for a in artifacts],
    }
