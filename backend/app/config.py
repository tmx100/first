"""应用配置：全部可通过 backend/.env 或系统环境变量覆盖。"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "星骸馆 · 线上科幻文物展览馆 API"
    api_prefix: str = "/api/v1"

    # 数据库：默认 MySQL；测试可用 SQLite
    database_url: str = "mysql+pymysql://root:123456@127.0.0.1:3306/scifi_museum?charset=utf8mb4"

    # 鉴权
    jwt_secret_key: str = "dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 720
    allow_register: bool = True

    # 初始化
    auto_seed: bool = True
    seed_admin_username: str = "admin"
    seed_admin_password: str = "admin123"
    seed_user_username: str = "visitor"
    seed_user_password: str = "user123"

    # 静态资源
    static_dir: Path = BASE_DIR / "static"
    seed_manifest: Path = BASE_DIR / "seed" / "manifest.json"

    # 上传大小限制（MB）
    max_model_mb: int = 100
    max_audio_mb: int = 20
    max_image_mb: int = 5

    # 跨域：逗号分隔
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
