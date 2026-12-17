"""管理员：文物 CRUD。所有接口依赖 require_admin。"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..deps import require_admin
from ..models import Artifact, Audio, AudioType, User
from ..responses import ok
from ..schemas import ArtifactStatusUpdate, ArtifactWrite
from ..serializers import artifact_out
from ..services.files import validate_cover_path, validate_fragment_model_path, validate_model_path

router = APIRouter(prefix="/admin/artifacts", tags=["管理后台 · 文物"])


def _get_or_404(db: Session, artifact_id: int) -> Artifact:
    artifact = db.scalar(
        select(Artifact).options(selectinload(Artifact.audio)).where(Artifact.id == artifact_id)
    )
    if artifact is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "文物不存在")
    return artifact


def _check_audio(db: Session, audio_id: int | None) -> Audio | None:
    """只能绑定启用状态、类型为文物讲解的语音。"""
    if audio_id is None:
        return None
    audio = db.get(Audio, audio_id)
    if audio is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"语音资源 #{audio_id} 不存在")
    if audio.audio_type != AudioType.artifact:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "只能绑定类型为“文物讲解”的语音资源")
    if audio.status != 1:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "该语音已停用，请先启用后再绑定")
    return audio


def _validate_payload(db: Session, payload: ArtifactWrite, *, current_id: int | None = None) -> None:
    # 1. 编号唯一性（仅比对未删除的文物；已逻辑删除的记录会将编号改名归档，释放原编号）
    dup = db.scalar(
        select(Artifact.id).where(Artifact.code == payload.code, Artifact.deleted_at.is_(None))
    )
    if dup is not None and dup != current_id:
        raise HTTPException(status.HTTP_409_CONFLICT, f"文物编号 {payload.code} 已存在，请更换编号")

    # 2. 静态资源路径白名单 + 文件存在性
    validate_model_path(payload.model_path)
    validate_fragment_model_path(payload.fragment_model_path)
    validate_cover_path(payload.cover_image_path)

    # 3. 语音引用合法性
    _check_audio(db, payload.audio_id)


def _apply_payload(artifact: Artifact, payload: ArtifactWrite) -> None:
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

    artifact.position_x = payload.transform.position[0]
    artifact.position_y = payload.transform.position[1]
    artifact.position_z = payload.transform.position[2]
    artifact.rotation_x = payload.transform.rotation[0]
    artifact.rotation_y = payload.transform.rotation[1]
    artifact.rotation_z = payload.transform.rotation[2]
    artifact.scale = payload.transform.scale

    artifact.collider_config = payload.collider.model_dump() if payload.collider else None
    artifact.interact_config = payload.interact.model_dump()
    artifact.status = payload.status
    artifact.sort_order = payload.sort_order


@router.get("")
def list_artifacts(
    keyword: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=50),
    status_filter: int | None = Query(default=None, alias="status", ge=0, le=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    # 后台默认列表不展示已逻辑删除的文物（deleted_at 非空）
    conditions = [Artifact.deleted_at.is_(None)]
    if keyword:
        like = f"%{keyword}%"
        conditions.append(or_(Artifact.name.like(like), Artifact.code.like(like), Artifact.era.like(like)))
    if category:
        conditions.append(Artifact.category == category)
    if status_filter is not None:
        conditions.append(Artifact.status == status_filter)

    total = db.scalar(select(func.count()).select_from(Artifact).where(*conditions)) or 0
    stmt = (
        select(Artifact)
        .options(selectinload(Artifact.audio))
        .where(*conditions)
        .order_by(Artifact.sort_order.asc(), Artifact.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [artifact_out(a, include_disabled_audio=True) for a in db.scalars(stmt).all()]
    return ok({"items": items, "total": total, "page": page, "page_size": page_size})


@router.get("/{artifact_id}")
def get_artifact(artifact_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    return ok(artifact_out(_get_or_404(db, artifact_id), include_disabled_audio=True))


@router.post("", status_code=status.HTTP_201_CREATED)
def create_artifact(
    payload: ArtifactWrite,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    _validate_payload(db, payload)
    artifact = Artifact(created_by=admin.id)
    _apply_payload(artifact, payload)
    db.add(artifact)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "文物编号已存在或数据冲突")
    db.refresh(artifact)
    return ok(artifact_out(artifact, include_disabled_audio=True), "文物创建成功")


@router.put("/{artifact_id}")
def update_artifact(
    artifact_id: int,
    payload: ArtifactWrite,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    artifact = _get_or_404(db, artifact_id)
    _validate_payload(db, payload, current_id=artifact_id)
    _apply_payload(artifact, payload)
    artifact.created_by = admin.id  # 记录最后修改的管理员
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "文物编号已存在或数据冲突")
    db.refresh(artifact)
    return ok(artifact_out(artifact, include_disabled_audio=True), "文物更新成功")


@router.patch("/{artifact_id}/status")
def update_artifact_status(
    artifact_id: int,
    payload: ArtifactStatusUpdate,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    artifact = _get_or_404(db, artifact_id)
    artifact.status = payload.status
    db.commit()
    return ok({"id": artifact.id, "status": artifact.status}, "状态已更新")


@router.delete("/{artifact_id}")
def delete_artifact(
    artifact_id: int,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """逻辑删除：status 置 0、记录 deleted_at 并归档编号（释放原编号以便重新创建）。

    展厅与后台默认列表不再下发已删除文物；静态文件与记录保留，重复删除幂等。
    """
    artifact = _get_or_404(db, artifact_id)
    if artifact.deleted_at is None:
        artifact.status = 0
        artifact.deleted_at = datetime.now()
        # 归档编号：追加 ~del{id} 后缀并截断至字段上限 50，避免与后续新建文物编号冲突
        suffix = f"~del{artifact.id}"
        artifact.code = artifact.code[: 50 - len(suffix)] + suffix
    db.commit()
    return ok({"id": artifact.id, "status": 0}, "文物已删除")
