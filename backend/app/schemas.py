"""Pydantic 请求体 / 校验模型。"""
from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models import AudioType


def _check_vec3(value: list[float], name: str) -> list[float]:
    if len(value) != 3:
        raise ValueError(f"{name} 必须包含 3 个数字")
    if not all(math.isfinite(v) for v in value):
        raise ValueError(f"{name} 不能包含 NaN 或无穷大")
    return [float(v) for v in value]


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    password: str = Field(min_length=6, max_length=64)
    nickname: str = Field(default="", max_length=32)

    @field_validator("username")
    @classmethod
    def lower_username(cls, v: str) -> str:
        return v.strip()

    @field_validator("nickname")
    @classmethod
    def strip_nickname(cls, v: str) -> str:
        return v.strip()


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=64)

    @field_validator("username")
    @classmethod
    def strip_username(cls, v: str) -> str:
        return v.strip()


class PasswordUpdate(BaseModel):
    old_password: str = Field(min_length=1, max_length=64)
    new_password: str = Field(min_length=6, max_length=64)


class TransformIn(BaseModel):
    position: list[float] = Field(default_factory=lambda: [0.0, 1.2, 0.0])
    rotation: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    scale: float = Field(default=1.0, ge=0.05, le=20.0)

    @field_validator("position")
    @classmethod
    def check_position(cls, v: list[float]) -> list[float]:
        return _check_vec3(v, "position")

    @field_validator("rotation")
    @classmethod
    def check_rotation(cls, v: list[float]) -> list[float]:
        return _check_vec3(v, "rotation")


class ColliderIn(BaseModel):
    size: list[float] = Field(default_factory=lambda: [1.0, 1.0, 1.0])
    offset: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])

    @field_validator("size")
    @classmethod
    def check_size(cls, v: list[float]) -> list[float]:
        v = _check_vec3(v, "size")
        if any(x <= 0 or x > 50 for x in v):
            raise ValueError("size 每个分量必须在 0–50 之间")
        return v

    @field_validator("offset")
    @classmethod
    def check_offset(cls, v: list[float]) -> list[float]:
        return _check_vec3(v, "offset")


class InteractIn(BaseModel):
    pickable: bool = True
    fracturable: bool = True
    # 是否允许在展厅内做结构分解（E 键 / 信息面板「分解」按钮）；单部件整体文物可设为 False
    explodable: bool = True
    # 是否允许按 F 拾取移动；固定在展台 / 厅心潮池中的大型展品设为 False（仍可点选查看）
    movable: bool = True
    click_distance: float = Field(default=5.0, ge=1.0, le=15.0)


class ArtifactWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    code: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_\-]+$")
    name: str = Field(min_length=1, max_length=100)
    category: str = Field(default="", max_length=50)
    era: str = Field(default="", max_length=50)
    summary: str = Field(default="", max_length=500)
    description: str = Field(default="", max_length=5000)

    cover_image_path: str | None = Field(default=None, max_length=255)
    model_path: str = Field(min_length=1, max_length=255)
    fragment_model_path: str | None = Field(default=None, max_length=255)
    audio_id: int | None = None

    transform: TransformIn = Field(default_factory=TransformIn)
    collider: ColliderIn | None = None
    interact: InteractIn = Field(default_factory=InteractIn)

    status: Literal[0, 1] = 1
    sort_order: int = Field(default=0, ge=0, le=9999)

    @field_validator("cover_image_path", "fragment_model_path")
    @classmethod
    def empty_to_none(cls, v: str | None) -> str | None:
        return v or None


class ArtifactStatusUpdate(BaseModel):
    status: Literal[0, 1]


class AudioUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    audio_type: AudioType | None = None
    status: Literal[0, 1] | None = None


class UserStatusUpdate(BaseModel):
    status: Literal[0, 1]


class UserRoleUpdate(BaseModel):
    role: Literal["user", "admin"]
