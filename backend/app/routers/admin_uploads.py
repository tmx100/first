"""管理员：文件上传（GLB 模型、封面图）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile

from ..deps import require_admin
from ..models import User
from ..responses import ok
from ..services.files import save_image, save_model

router = APIRouter(prefix="/admin/uploads", tags=["管理后台 · 上传"])


@router.post("/model")
async def upload_model(file: UploadFile = File(..., description="GLB 模型，≤100MB"), _: User = Depends(require_admin)):
    result = await save_model(file)
    return ok(result, "模型上传成功")


@router.post("/image")
async def upload_image(file: UploadFile = File(..., description="封面图，≤5MB"), _: User = Depends(require_admin)):
    result = await save_image(file)
    return ok(result, "图片上传成功")
