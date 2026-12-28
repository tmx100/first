"""一键启动脚本：检查环境 → 准备数据库与种子 → 启动 FastAPI(8000) 与 Vite(5173) → 打开浏览器。

只依赖 Python 标准库（用系统的 python 执行即可），适用于 Windows / macOS / Linux：
    python scripts/start.py              # 开发模式：后端 8000 + 前端 5173（热更新）
    python scripts/start.py --prod       # 生产模式：构建 frontend/dist，仅由后端 8000 托管
    python scripts/start.py --no-open    # 不自动打开浏览器
    python scripts/start.py --reinstall  # 忽略已有环境，强制重装后端依赖与前端依赖

Windows 用户可直接双击根目录的 start.bat。
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
IS_WIN = os.name == "nt"

BACKEND_PORT = 8000
FRONTEND_PORT = 5173
HEALTH_URL = f"http://127.0.0.1:{BACKEND_PORT}/api/v1/health"
PREFERRED_PY = Path("D:/anconda/python.exe")
PIP_INDEX = "https://pypi.tuna.tsinghua.edu.cn/simple"
NPM_REGISTRY = "https://registry.npmmirror.com"


def say(text: str = "") -> None:
    """统一输出（assumes stdout 已配置为 UTF-8，避免中文在 GBK 控制台乱码）。"""
    print(text, flush=True)


def step(title: str) -> None:
    say(f"\n==> {title}")


def venv_python() -> Path:
    return BACKEND / ".venv" / ("Scripts/python.exe" if IS_WIN else "bin/python")


def port_open(port: int) -> bool:
    """端口是否已有服务在监听（127.0.0.1）。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def http_ok(url: str, timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return 200 <= resp.status < 400
    except (urllib.error.URLError, OSError, ValueError):
        return False


def wait_port(port: int, timeout: float, proc: subprocess.Popen | None = None, name: str = "") -> bool:
    """等待端口就绪；若子进程提前退出则立即失败。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc is not None and proc.poll() is not None:
            say(f"[错误] {name} 进程提前退出（退出码 {proc.returncode}），请查看上方日志。")
            return False
        if port_open(port):
            return True
        time.sleep(0.4)
    say(f"[错误] 等待 {name} 监听端口 {port} 超时（{int(timeout)} 秒）。")
    return False


def run(cmd: list[str], cwd: Path, desc: str, env: dict[str, str] | None = None) -> None:
    """同步执行一条命令，失败时抛出 SystemExit 并提示。"""
    say(f"    $ {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=str(cwd), env=env)
    if result.returncode != 0:
        say(f"[错误] {desc} 失败（退出码 {result.returncode}）。")
        raise SystemExit(result.returncode)


def npm_cmd(*args: str) -> list[str]:
    """Windows 下 npm 是 .cmd，经 cmd /c 调用最稳妥。"""
    npm = shutil.which("npm.cmd" if IS_WIN else "npm") or ("npm.cmd" if IS_WIN else "npm")
    if IS_WIN:
        return ["cmd", "/c", npm, *args]
    return [npm, *args]


# ---------------------------------------------------------------------------
# 环境准备
# ---------------------------------------------------------------------------
def ensure_env_file() -> None:
    step("检查后端配置文件 backend/.env")
    env_file = BACKEND / ".env"
    if env_file.exists():
        say("    已存在 backend/.env，直接使用。")
        return
    example = BACKEND / ".env.example"
    if not example.exists():
        say("[错误] 缺少 backend/.env 与 backend/.env.example。")
        raise SystemExit(1)
    shutil.copyfile(example, env_file)
    say("    已由 .env.example 生成 backend/.env（如需改数据库账号请编辑该文件后重跑）。")


def ensure_venv_and_deps(reinstall: bool = False) -> Path:
    step("检查后端 Python 虚拟环境与依赖")
    # 优先复用本机已装好依赖的 Python，避免首次启动时创建虚拟环境并走默认 PyPI 下载
    if PREFERRED_PY.is_file() and not reinstall:
        probe = subprocess.run(
            [str(PREFERRED_PY), "-c", "import fastapi, uvicorn, sqlalchemy, pymysql, jwt, bcrypt, PIL, mutagen"],
            cwd=str(BACKEND),
            capture_output=True,
        )
        if probe.returncode == 0:
            say(f"    依赖就绪，复用现有环境：{PREFERRED_PY}")
            return PREFERRED_PY
    py = venv_python()
    if reinstall and py.exists():
        py.unlink()  # 仅删除入口以触发重建判断，不递归删除目录
    if not py.exists():
        if (BACKEND / ".venv").exists():
            # 目录在但入口缺失（例如换平台/安装中断），删除后重建
            shutil.rmtree(BACKEND / ".venv", ignore_errors=True)
        say("    未发现 backend/.venv，正在创建虚拟环境并安装依赖（首次约 1~3 分钟）…")
        run([sys.executable, "-m", "venv", str(BACKEND / ".venv")], ROOT, "创建 Python 虚拟环境")
        run([str(py), "-m", "pip", "install", "-i", PIP_INDEX, "-r", str(BACKEND / "requirements.txt")], BACKEND, "安装后端依赖")

    # 依赖自检：缺少任一核心包则补装
    probe = subprocess.run(
        [str(py), "-c", "import fastapi, uvicorn, sqlalchemy, pymysql, jwt, bcrypt, PIL, mutagen"],
        cwd=str(BACKEND),
        capture_output=True,
    )
    if probe.returncode != 0 or reinstall:
        say("    缺少后端依赖，正在安装 requirements.txt …")
        run([str(py), "-m", "pip", "install", "-i", PIP_INDEX, "-r", str(BACKEND / "requirements.txt")], BACKEND, "安装后端依赖")
    else:
        say("    虚拟环境与后端依赖就绪。")
    return py


def ensure_database(py: Path) -> None:
    """按 backend/.env 的 DATABASE_URL 连接 MySQL 并确保目标库存在（SQLite 直接跳过）。"""
    step("检查数据库")
    code = r"""
import sys
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from app.config import settings

url = make_url(settings.database_url)
if url.get_backend_name() != "mysql":
    print("    非 MySQL 数据源（%s），跳过建库。" % url.get_backend_name())
    sys.exit(0)
name = url.database
if not name:
    print("[错误] DATABASE_URL 未指定数据库名。")
    sys.exit(2)
admin = url.set(database=None)
engine = create_engine(admin.render_as_string(hide_password=False), isolation_level="AUTOCOMMIT")
with engine.connect() as conn:
    conn.execute(text(
        "CREATE DATABASE IF NOT EXISTS `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci" % name.replace("`", "")
    ))
engine.dispose()
print("    MySQL 数据库 `%s` 已就绪。" % name)
"""
    result = subprocess.run([str(py), "-c", code], cwd=str(BACKEND))
    if result.returncode != 0:
        say("[错误] 无法连接 MySQL 或创建数据库。请确认 MySQL 已启动，且 backend/.env 的 DATABASE_URL 正确。")
        raise SystemExit(result.returncode or 1)


def ensure_schema_and_seed(py: Path) -> None:
    step("建表并写入种子数据（幂等，已有数据会自动跳过）")
    result = subprocess.run([str(py), "-m", "app.seed"], cwd=str(BACKEND))
    if result.returncode != 0:
        say("[错误] 初始化种子数据失败，请查看上方报错（常见原因：MySQL 未启动或账号密码不对）。")
        raise SystemExit(result.returncode or 1)


def ensure_frontend_deps(reinstall: bool = False) -> None:
    step("检查前端 Node 依赖")
    if not shutil.which("npm") and not shutil.which("npm.cmd"):
        say("[错误] 未找到 npm，请先安装 Node.js 18+（建议 20+）。")
        raise SystemExit(1)
    node_modules = FRONTEND / "node_modules"
    vite_bin = node_modules / ".bin" / ("vite.cmd" if IS_WIN else "vite")
    if reinstall or not vite_bin.exists():
        say("    正在安装前端依赖（npm install，首次约 1~2 分钟）…")
        run(npm_cmd("install", f"--registry={NPM_REGISTRY}"), FRONTEND, "安装前端依赖")
    else:
        say("    node_modules 已存在，跳过 npm install。")


# ---------------------------------------------------------------------------
# 进程启动
# ---------------------------------------------------------------------------
def spawn(cmd: list[str], cwd: Path, title: str) -> subprocess.Popen:
    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("FORCE_COLOR", "1")
    say(f"    启动 {title}: {' '.join(cmd)}")
    return subprocess.Popen(cmd, cwd=str(cwd), env=env)


def stop_proc(proc: subprocess.Popen | None, name: str) -> None:
    if proc is None or proc.poll() is not None:
        return
    say(f"    正在停止 {name}（PID {proc.pid}）…")
    try:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
    except OSError:
        pass


def main() -> int:
    # 防中文在 GBK 控制台报编码错误
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(description="一键启动「沉船遗珍 · 水下考古文物展」")
    parser.add_argument("--prod", action="store_true", help="生产模式：构建前端并由后端 8000 单端口托管")
    parser.add_argument("--no-open", action="store_true", help="启动完成后不自动打开浏览器")
    parser.add_argument("--reinstall", action="store_true", help="强制重装后端 pip 与前端 npm 依赖")
    args = parser.parse_args()

    say("============================================================")
    say("  沉船遗珍 · 水下考古文物展 一键启动")
    say(f"  项目目录：{ROOT}")
    say(f"  启动模式：{'生产（8000 单端口）' if args.prod else '开发（后端 8000 + 前端 5173）'}")
    say("============================================================")

    ensure_env_file()
    py = ensure_venv_and_deps(reinstall=args.reinstall)
    ensure_database(py)
    ensure_schema_and_seed(py)

    if not args.prod:
        ensure_frontend_deps(reinstall=args.reinstall)
    else:
        step("构建前端生产包（npm run build）")
        ensure_frontend_deps(reinstall=args.reinstall)
        run(npm_cmd("run", "build"), FRONTEND, "构建前端生产包")

    backend_proc: subprocess.Popen | None = None
    frontend_proc: subprocess.Popen | None = None

    try:
        # ---------- 后端 8000 ----------
        step("启动后端 FastAPI（127.0.0.1:8000）")
        if port_open(BACKEND_PORT):
            if http_ok(HEALTH_URL):
                say("    检测到 8000 已有后端在运行，直接复用（不会重复启动）。")
            else:
                say(f"[错误] 端口 {BACKEND_PORT} 被其他程序占用，请先关闭占用进程或修改端口。")
                return 1
        else:
            backend_proc = spawn(
                [str(py), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(BACKEND_PORT)],
                BACKEND,
                "后端",
            )
            if not wait_port(BACKEND_PORT, 40, backend_proc, "后端"):
                stop_proc(backend_proc, "后端")
                return 1
            say("    后端已就绪：http://127.0.0.1:8000 （接口文档 /docs）")

        # ---------- 前端（仅开发模式） ----------
        url = f"http://127.0.0.1:{BACKEND_PORT}"
        if not args.prod:
            step("启动前端 Vite 开发服务器（127.0.0.1:5173）")
            if port_open(FRONTEND_PORT):
                if http_ok(f"http://127.0.0.1:{FRONTEND_PORT}/"):
                    say("    检测到 5173 已有前端在运行，直接复用（不会重复启动）。")
                else:
                    say(f"[错误] 端口 {FRONTEND_PORT} 被其他程序占用，请先关闭占用进程。")
                    return 1
            else:
                frontend_proc = spawn(npm_cmd("run", "dev"), FRONTEND, "前端")
                if not wait_port(FRONTEND_PORT, 60, frontend_proc, "前端"):
                    stop_proc(frontend_proc, "前端")
                    return 1
                say("    前端已就绪：http://127.0.0.1:5173")
            url = f"http://127.0.0.1:{FRONTEND_PORT}"

        say("\n============================================================")
        say(f"  启动完成，请访问：{url}")
        say("  演示账号：管理员 admin / admin123    普通用户 visitor / user123")
        say("  按 Ctrl+C 可停止本脚本启动的服务（复用已有服务不会受影响）")
        say("============================================================")

        if not args.no_open:
            try:
                webbrowser.open(url)
            except Exception:  # noqa: BLE001 - 打不开浏览器不影响服务运行
                say("    （自动打开浏览器失败，请手动访问上面的地址）")

        # ---------- 守护：等待 Ctrl+C，或子进程异常退出 ----------
        while True:
            time.sleep(0.5)
            for proc, name in ((backend_proc, "后端"), (frontend_proc, "前端")):
                if proc is not None and proc.poll() is not None:
                    say(f"\n[错误] {name} 进程意外退出（退出码 {proc.returncode}），正在停止其余服务…")
                    stop_proc(backend_proc, "后端")
                    stop_proc(frontend_proc, "前端")
                    return 1
    except KeyboardInterrupt:
        say("\n收到 Ctrl+C，正在关闭本次启动的服务…")
        stop_proc(frontend_proc, "前端")
        stop_proc(backend_proc, "后端")
        say("已停止。")
        return 0
    finally:
        stop_proc(frontend_proc, "前端")
        stop_proc(backend_proc, "后端")


if __name__ == "__main__":
    raise SystemExit(main())
