"""初始化演示数据：演示账号、语音记录与文物记录。

用法：
    python -m app.seed            # 幂等：仅在数据库为空时写入
    python -m app.seed --reset    # 危险：清空三张表后重建并写入演示数据
启动时若 AUTO_SEED=true 且数据库为空，也会自动调用 seed_database()。
"""
from __future__ import annotations

import argparse
import json
import logging
from typing import Any

from sqlalchemy import func, select

from .config import settings
from .database import Base, SessionLocal, engine
from .models import Artifact, Audio, AudioType, User, UserRole
from .schemas import ArtifactWrite
from .security import hash_password

logger = logging.getLogger("uvicorn.error")


def _load_manifest() -> dict[str, Any]:
    path = settings.seed_manifest
    if not path.is_file():
        logger.warning("未找到种子清单 %s，跳过演示数据初始化", path)
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("读取种子清单失败：%s", exc)
        return {}


def seed_database() -> bool:
    """数据库为空时写入演示数据；返回是否实际写入。"""
    manifest = _load_manifest()
    if not manifest:
        return False

    with SessionLocal() as db:
        user_count = db.scalar(select(func.count()).select_from(User)) or 0
        artifact_count = db.scalar(select(func.count()).select_from(Artifact)) or 0
        audio_count = db.scalar(select(func.count()).select_from(Audio)) or 0
        if user_count or artifact_count or audio_count:
            return False  # 已有数据，保持幂等

        # 1. 演示账号
        admin = User(
            username=settings.seed_admin_username,
            password_hash=hash_password(settings.seed_admin_password),
            nickname="馆长",
            role=UserRole.admin,
            status=1,
        )
        visitor = User(
            username=settings.seed_user_username,
            password_hash=hash_password(settings.seed_user_password),
            nickname="星际访客",
            role=UserRole.user,
            status=1,
        )
        db.add_all([admin, visitor])
        db.flush()

        # 2. 语音资源
        audio_by_key: dict[str, Audio] = {}
        for item in manifest.get("audios", []):
            audio = Audio(
                name=item["name"],
                audio_type=AudioType(item["audio_type"]),
                file_path=item["file_path"],
                duration_sec=item.get("duration_sec", 0),
                file_size_bytes=item.get("file_size_bytes", 0),
                mime_type="audio/mpeg",
                status=int(item.get("status", 1)),
            )
            db.add(audio)
            db.flush()
            audio_by_key[item["key"]] = audio

        # 3. 文物（通过 ArtifactWrite 复用同一套校验）
        for raw in manifest.get("artifacts", []):
            audio_key = raw.get("audio_key")
            audio_id = audio_by_key[audio_key].id if audio_key and audio_key in audio_by_key else None
            clean = {k: v for k, v in raw.items() if k != "audio_key"}
            clean["audio_id"] = audio_id
            payload = ArtifactWrite(**clean)
            artifact = Artifact(created_by=admin.id)
            artifact.code = payload.code
            artifact.name = payload.name
            artifact.category = payload.category
            artifact.era = payload.era
            artifact.summary = payload.summary
            artifact.description = payload.description
            artifact.cover_image_path = payload.cover_image_path
            artifact.model_path = payload.model_path
            artifact.fragment_model_path = payload.fragment_model_path
            artifact.audio_id = payload.audio_id
            artifact.position_x, artifact.position_y, artifact.position_z = payload.transform.position
            artifact.rotation_x, artifact.rotation_y, artifact.rotation_z = payload.transform.rotation
            artifact.scale = payload.transform.scale
            artifact.collider_config = payload.collider.model_dump() if payload.collider else None
            artifact.interact_config = payload.interact.model_dump()
            artifact.status = payload.status
            artifact.sort_order = payload.sort_order
            db.add(artifact)

        db.commit()
        logger.info("已写入演示数据：管理员 %s，普通用户 %s", settings.seed_admin_username, settings.seed_user_username)
        return True


def main() -> None:
    parser = argparse.ArgumentParser(description="星骸馆数据库初始化")
    parser.add_argument("--reset", action="store_true", help="清空三张表后重建（危险）")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if args.reset:
        Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    created = seed_database()
    print("完成：已写入演示数据" if created else "完成：数据库已有数据，未重复写入")


if __name__ == "__main__":
    main()
