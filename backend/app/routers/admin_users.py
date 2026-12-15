"""管理员：用户管理（列表、启用禁用、角色调整）与数据概览。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_admin
from ..models import Artifact, Audio, User, UserRole
from ..responses import ok
from ..schemas import UserRoleUpdate, UserStatusUpdate
from ..serializers import user_out

router = APIRouter(prefix="/admin", tags=["管理后台 · 用户与概览"])


def _enabled_admin_count(db: Session, exclude_id: int | None = None) -> int:
    stmt = select(func.count()).select_from(User).where(
        User.role == UserRole.admin, User.status == 1
    )
    if exclude_id is not None:
        stmt = stmt.where(User.id != exclude_id)
    return db.scalar(stmt) or 0


@router.get("/users")
def list_users(
    keyword: str | None = Query(default=None, max_length=100),
    role: UserRole | None = Query(default=None),
    status_filter: int | None = Query(default=None, alias="status", ge=0, le=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    conditions = []
    if keyword:
        like = f"%{keyword}%"
        conditions.append(or_(User.username.like(like), User.nickname.like(like)))
    if role is not None:
        conditions.append(User.role == role)
    if status_filter is not None:
        conditions.append(User.status == status_filter)

    total = db.scalar(select(func.count()).select_from(User).where(*conditions)) or 0
    users = db.scalars(
        select(User)
        .where(*conditions)
        .order_by(User.created_at.desc(), User.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return ok({"items": [user_out(u) for u in users], "total": total, "page": page, "page_size": page_size})


@router.patch("/users/{user_id}/status")
def update_user_status(
    user_id: int,
    payload: UserStatusUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "用户不存在")
    if user.id == admin.id and payload.status == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "不能禁用当前登录的管理员账号")
    if user.role == UserRole.admin and user.status == 1 and payload.status == 0:
        if _enabled_admin_count(db, exclude_id=user.id) < 1:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "系统至少需要保留一名启用的管理员")
    user.status = payload.status
    db.commit()
    return ok(user_out(user), "用户状态已更新")


@router.patch("/users/{user_id}/role")
def update_user_role(
    user_id: int,
    payload: UserRoleUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "用户不存在")
    new_role = UserRole(payload.role)
    if user.id == admin.id and new_role != UserRole.admin:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "不能降级当前登录的管理员账号")
    if user.role == UserRole.admin and user.status == 1 and new_role != UserRole.admin:
        if _enabled_admin_count(db, exclude_id=user.id) < 1:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "系统至少需要保留一名启用的管理员")
    user.role = new_role
    db.commit()
    return ok(user_out(user), "用户角色已更新")


@router.get("/stats")
def stats(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    alive = Artifact.deleted_at.is_(None)
    artifact_total = db.scalar(select(func.count()).select_from(Artifact).where(alive)) or 0
    artifact_online = db.scalar(
        select(func.count()).select_from(Artifact).where(alive, Artifact.status == 1)
    ) or 0
    audio_total = db.scalar(select(func.count()).select_from(Audio)) or 0
    user_total = db.scalar(select(func.count()).select_from(User)) or 0
    categories = [
        c
        for c in db.scalars(
            select(Artifact.category).where(alive).distinct().order_by(Artifact.category)
        ).all()
        if c
    ]
    recent = db.scalars(
        select(Artifact).where(alive).order_by(Artifact.updated_at.desc(), Artifact.id.desc()).limit(5)
    ).all()
    return ok(
        {
            "artifact_total": artifact_total,
            "artifact_online": artifact_online,
            "audio_total": audio_total,
            "user_total": user_total,
            "categories": categories,
            "recent_artifacts": [
                {
                    "id": a.id,
                    "code": a.code,
                    "name": a.name,
                    "category": a.category,
                    "status": a.status,
                    "updated_at": a.updated_at.isoformat(timespec="seconds") if a.updated_at else None,
                }
                for a in recent
            ],
        }
    )
