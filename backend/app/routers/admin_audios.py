"""管理员：语音资源管理（上传、试听文件、编辑、删除保护）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_admin
from ..models import Artifact, Audio, AudioType, User
from ..responses import ok
from ..schemas import AudioUpdate
from ..serializers import audio_out
from ..services import scene as scene_service
from ..services.files import save_audio

router = APIRouter(prefix="/admin/audios", tags=["管理后台 · 语音"])


def _get_or_404(db: Session, audio_id: int) -> Audio:
    audio = db.get(Audio, audio_id)
    if audio is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "语音资源不存在")
    return audio


def _referenced_count(db: Session, audio_id: int) -> int:
    """统计仍在使用该语音的文物数量（已逻辑删除的文物不占用引用）。"""
    return (
        db.scalar(
            select(func.count())
            .select_from(Artifact)
            .where(Artifact.audio_id == audio_id, Artifact.deleted_at.is_(None))
        )
        or 0
    )


def _admin_audio_out(db: Session, audio: Audio) -> dict:
    active_guide = scene_service.get_active_hall_guide(db)
    return audio_out(
        audio,
        extra={
            "referenced_count": _referenced_count(db, audio.id),
            "is_active_guide": bool(active_guide and active_guide.id == audio.id),
        },
    )


@router.get("")
def list_audios(
    keyword: str | None = Query(default=None, max_length=100),
    audio_type: AudioType | None = Query(default=None),
    status_filter: int | None = Query(default=None, alias="status", ge=0, le=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    conditions = []
    if keyword:
        conditions.append(Audio.name.like(f"%{keyword}%"))
    if audio_type is not None:
        conditions.append(Audio.audio_type == audio_type)
    if status_filter is not None:
        conditions.append(Audio.status == status_filter)

    total = db.scalar(select(func.count()).select_from(Audio).where(*conditions)) or 0
    audios = db.scalars(
        select(Audio)
        .where(*conditions)
        .order_by(Audio.updated_at.desc(), Audio.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return ok(
        {
            "items": [_admin_audio_out(db, a) for a in audios],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_audio(
    file: UploadFile = File(..., description="MP3 语音文件，≤20MB"),
    name: str = Form(..., min_length=1, max_length=100),
    audio_type: AudioType = Form(AudioType.artifact),
    status_value: int = Form(default=1, alias="status", ge=0, le=1),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    name = name.strip()
    if not name:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "请填写语音名称")

    # 先校验业务条件，再保存文件，减少无效落盘
    saved = await save_audio(file)

    # 同一时刻只允许一条启用的引导语音：新引导启用时自动停用旧的
    if audio_type == AudioType.hall_guide and status_value == 1:
        db.query(Audio).filter(
            Audio.audio_type == AudioType.hall_guide, Audio.status == 1
        ).update({Audio.status: 0}, synchronize_session=False)

    audio = Audio(
        name=name,
        audio_type=audio_type,
        file_path=saved["path"],
        duration_sec=saved["duration_sec"],
        file_size_bytes=saved["size_bytes"],
        mime_type=saved["mime_type"],
        status=status_value,
    )
    db.add(audio)
    db.commit()
    db.refresh(audio)
    return ok(_admin_audio_out(db, audio), "语音上传成功")


@router.put("/{audio_id}")
def update_audio(
    audio_id: int,
    payload: AudioUpdate,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    audio = _get_or_404(db, audio_id)
    if payload.name is not None:
        name = payload.name.strip()
        if not name:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "语音名称不能为空")
        audio.name = name

    target_type = payload.audio_type or audio.audio_type
    target_status = payload.status if payload.status is not None else audio.status

    if target_type != audio.audio_type:
        if audio.audio_type == AudioType.hall_guide:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "展厅引导语音不能改为文物讲解类型")
        if _referenced_count(db, audio.id) > 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "该语音已被文物引用，不能修改类型")
        audio.audio_type = target_type

    if target_type == AudioType.hall_guide and target_status == 1:
        db.query(Audio).filter(
            Audio.audio_type == AudioType.hall_guide,
            Audio.status == 1,
            Audio.id != audio.id,
        ).update({Audio.status: 0}, synchronize_session=False)

    audio.status = target_status
    db.commit()
    db.refresh(audio)
    return ok(_admin_audio_out(db, audio), "语音信息已更新")


@router.delete("/{audio_id}")
def delete_audio(
    audio_id: int,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    audio = _get_or_404(db, audio_id)
    refs = _referenced_count(db, audio.id)
    if refs > 0:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"该语音正被 {refs} 件文物引用，无法删除。请先在文物管理中解除绑定。",
        )
    active_guide = scene_service.get_active_hall_guide(db)
    if active_guide is not None and active_guide.id == audio.id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "该语音是当前展厅正在使用的引导语音，无法删除。请先上传并启用新的引导语音，或将其停用。",
        )
    db.delete(audio)
    db.commit()
    return ok({"id": audio_id}, "语音已删除（静态文件保留在磁盘）")
