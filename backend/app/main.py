"""FastAPI 应用入口：中间件、异常处理、路由注册、静态资源与前端托管。"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import settings
from .database import Base, engine
from .routers import (
    admin_artifacts,
    admin_audios,
    admin_uploads,
    admin_users,
    auth,
    exhibition,
)
from .seed import seed_database

logger = logging.getLogger("uvicorn.error")

FRONTEND_DIST: Path = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.static_dir.mkdir(parents=True, exist_ok=True)
    try:
        Base.metadata.create_all(bind=engine)
        if settings.auto_seed:
            seed_database()
    except Exception as exc:  # 给出可操作的错误提示，方便排查数据库配置
        logger.exception("数据库初始化失败")
        raise RuntimeError(
            "数据库初始化失败：请检查 backend/.env 中 DATABASE_URL 配置（SQLite 需保证目录可写），MySQL 需确认服务已启动且库已创建。"
        ) from exc
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="线上科幻文物展览馆后端：JWT 鉴权、文物 CRUD、语音管理、上传与展厅场景组装。",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


# ---------------------------- 统一错误响应 ----------------------------
@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_: Request, exc: StarletteHTTPException):
    detail = exc.detail if isinstance(exc.detail, str) else "请求失败"
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.status_code, "message": detail, "data": None},
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(x) for x in first.get("loc", []) if x not in ("body", "query", "path"))
    msg = first.get("msg", "参数不合法")
    if "Value error, " in msg:
        msg = msg.split("Value error, ", 1)[1]
    text = f"参数校验失败：{loc + ' ' if loc else ''}{msg}"
    return JSONResponse(status_code=422, content={"code": 42200, "message": text, "data": None})


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception):
    logger.exception("未处理的服务器异常: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"code": 50000, "message": "服务器内部错误，请稍后重试", "data": None},
    )


# ---------------------------- 业务路由 ----------------------------
api = settings.api_prefix
app.include_router(auth.router, prefix=api)
app.include_router(exhibition.router, prefix=api)
app.include_router(admin_artifacts.router, prefix=api)
app.include_router(admin_audios.router, prefix=api)
app.include_router(admin_users.router, prefix=api)
app.include_router(admin_uploads.router, prefix=api)


@app.get(f"{api}/health", tags=["系统"])
def health():
    return {"code": 0, "message": "ok", "data": {"status": "ok"}}


# ---------------------------- 静态资源 ----------------------------
settings.static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(settings.static_dir)), name="static")


# ---------------------------- 404 与前端 SPA 托管 ----------------------------
@app.api_route(
    "/api/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    include_in_schema=False,
)
async def api_not_found(path: str):
    raise HTTPException(status.HTTP_404_NOT_FOUND, "接口不存在")


if FRONTEND_DIST.is_dir():
    # 执行 npm run build 后，后端可直接托管打包好的前端（单端口 8000 预览）
    dist_root = FRONTEND_DIST.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        candidate = (dist_root / full_path).resolve()
        if dist_root in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(dist_root / "index.html")
else:

    @app.get("/", include_in_schema=False)
    async def root_info():
        return {
            "code": 0,
            "message": "星骸馆 API 正在运行",
            "data": {"docs": "/docs", "api_prefix": api},
        }
