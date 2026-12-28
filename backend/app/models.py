"""ORM 模型：users / audios / artifacts 三张表。

设计原则：数据库只保存静态资源路径、文字信息与展示参数；
GLB、MP3、封面图本体放在 backend/static 下，由 Web 服务器直接提供。
"""
from __future__ import annotations

import enum
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class UserRole(str, enum.Enum):
    user = "user"
    admin = "admin"


class AudioType(str, enum.Enum):
    hall_guide = "hall_guide"  # 展厅引导语音
    artifact = "artifact"  # 文物讲解语音


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    nickname: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    email: Mapped[str | None] = mapped_column(String(120), nullable=True, unique=True)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", native_enum=False, length=20),
        nullable=False,
        default=UserRole.user,
    )
    status: Mapped[int] = mapped_column(Integer, nullable=False, default=1)  # 1 启用 / 0 禁用
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    artifacts: Mapped[list[Artifact]] = relationship(back_populates="creator")


class Audio(Base, TimestampMixin):
    __tablename__ = "audios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    audio_type: Mapped[AudioType] = mapped_column(
        Enum(AudioType, name="audio_type", native_enum=False, length=20),
        nullable=False,
        default=AudioType.artifact,
        index=True,
    )
    file_path: Mapped[str] = mapped_column(String(255), nullable=False)
    duration_sec: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False, default=0)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mime_type: Mapped[str] = mapped_column(String(50), nullable=False, default="audio/mpeg")
    status: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    artifacts: Mapped[list[Artifact]] = relationship(back_populates="audio")


class Artifact(Base, TimestampMixin):
    __tablename__ = "artifacts"
    __table_args__ = (
        Index("idx_artifacts_status_sort", "status", "sort_order"),
        Index("idx_artifacts_category", "category"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    era: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    summary: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")

    cover_image_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    model_path: Mapped[str] = mapped_column(String(255), nullable=False)
    fragment_model_path: Mapped[str | None] = mapped_column(String(255), nullable=True)

    audio_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("audios.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # 初始变换（米 / 度 / 倍）
    position_x: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False, default=0)
    position_y: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False, default=1.2)
    position_z: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False, default=0)
    rotation_x: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=0)
    rotation_y: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=0)
    rotation_z: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=0)
    scale: Mapped[Decimal] = mapped_column(Numeric(8, 3), nullable=False, default=1)

    # {"size":[x,y,z], "offset":[x,y,z]}；为空时前端按模型包围盒自动生成
    collider_config: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # {"pickable":true,"fracturable":true,"explodable":true,"movable":true,"click_distance":5}
    interact_config: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    status: Mapped[int] = mapped_column(Integer, nullable=False, default=1)  # 1 上架 / 0 下架
    # 逻辑删除时间：非空表示已被管理员删除（后台默认列表不再展示，静态文件与记录保留）
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    audio: Mapped[Audio | None] = relationship(back_populates="artifacts")
    creator: Mapped[User | None] = relationship(back_populates="artifacts")
