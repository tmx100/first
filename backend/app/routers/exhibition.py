"""展厅数据接口（登录用户可访问，只读）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..deps import get_current_user
from ..models import Artifact, User
from ..responses import ok
from ..serializers import artifact_out
from ..services.scene import build_scene

router = APIRouter(prefix="/exhibition", tags=["展厅"])


@router.get("/scene")
def get_scene(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """展厅初始化聚合接口：展厅模型路径、引导语音、启用文物列表与初始变换。"""
    return ok(build_scene(db))


@router.get("/artifacts/{artifact_id}")
def get_exhibition_artifact(
    artifact_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    artifact = db.scalar(
        select(Artifact)
        .options(selectinload(Artifact.audio))
        .where(Artifact.id == artifact_id, Artifact.status == 1, Artifact.deleted_at.is_(None))
    )
    if artifact is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "文物不存在或已下架")
    return ok(artifact_out(artifact))
