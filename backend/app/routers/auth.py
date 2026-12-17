"""认证相关接口：注册、登录、当前用户、修改密码。"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user
from ..models import User, UserRole
from ..responses import ok
from ..schemas import LoginRequest, PasswordUpdate, RegisterRequest
from ..security import create_access_token, hash_password, verify_password
from ..serializers import user_out

router = APIRouter(prefix="/auth", tags=["认证"])


@router.get("/config")
def auth_config():
    """登录页读取：是否开放注册等公开配置。"""
    return ok({"allow_register": settings.allow_register, "app_name": settings.app_name})


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if not settings.allow_register:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "管理员已关闭自助注册")

    exists = db.scalar(select(User).where(User.username == payload.username))
    if exists is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "用户名已被占用，请更换一个")

    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        nickname=payload.nickname or payload.username,
        role=UserRole.user,  # 自助注册只能是普通用户
        status=1,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return ok(user_out(user), "注册成功")


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == payload.username))
    # 用户名与密码错误统一提示，避免枚举账号
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "用户名或密码错误")
    if user.status != 1:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "账号已被禁用，请联系管理员")

    user.last_login_at = datetime.now()
    db.commit()
    db.refresh(user)

    token, expires_in = create_access_token(user.id, user.role.value)
    return ok(
        {
            "access_token": token,
            "token_type": "bearer",
            "expires_in": expires_in,
            "user": user_out(user),
        },
        "登录成功",
    )


@router.get("/me")
def me(current: User = Depends(get_current_user)):
    return ok(user_out(current))


@router.put("/password")
def change_password(
    payload: PasswordUpdate,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.old_password, current.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "原密码不正确")
    if payload.old_password == payload.new_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "新密码不能与原密码相同")
    current.password_hash = hash_password(payload.new_password)
    db.commit()
    return ok(None, "密码修改成功，请重新登录")
