#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""BlenderMCP 直连客户端（JSON-over-TCP，默认 127.0.0.1:9876）。

用途
----
不经过 Unity 桥接，直接与正在运行的 Blender 中已启用的 BlenderMCP 插件
（addons/blender_mcp.py）对话。插件的接收端把每条请求当作一个完整 JSON：
    {"type": "<命令>", "params": {...}}
执行后原样返回 JSON：{"status": "success", "result": ...} 或
{"status": "error", "message": "..."}。

常用命令
--------
  python tools/blender/mcp_client.py ping
  python tools/blender/mcp_client.py scene
  python tools/blender/mcp_client.py items --query relic --limit 20
  python tools/blender/mcp_client.py info Cube
  python tools/blender/mcp_client.py run -c "import bpy; print(bpy.app.version_string)"
  python tools/blender/mcp_client.py run --file tools/blender/build_relic_core.py
  python tools/blender/mcp_client.py shot assets/tmp/shot.png --max-size 1024
  python tools/blender/mcp_client.py export assets/tmp/out.glb --objects Cube
  python tools/blender/mcp_client.py call get_addon_info
  python tools/blender/mcp_client.py raw '{"type": "ping"}'

全局参数：--host（默认 127.0.0.1）、--port（默认 9876）、--timeout 秒（默认 120）、
--json（输出原始 JSON，便于脚本消费）。

作为模块使用：
    from tools.blender.mcp_client import BlenderMCP
    client = BlenderMCP()
    client.run("import bpy; print(len(bpy.data.objects))")
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
from pathlib import Path
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 9876
DEFAULT_TIMEOUT = 120.0
# 单次 recv 的块大小：响应可能比较大（场景信息、逐对象详情），够用即可
RECV_CHUNK = 65536

# 约定退出码：0 成功；1 Blender 返回 error；2 无法连接或协议异常
EXIT_OK = 0
EXIT_REMOTE_ERROR = 1
EXIT_TRANSPORT_ERROR = 2


class BlenderMCPError(RuntimeError):
    """Blender 侧返回 error 状态，或连接/协议层出错。"""


class BlenderMCP:
    """到 BlenderMCP 插件的最小同步客户端。每次调用新建一条短连接。"""

    def __init__(
        self,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout

    # ------------------------------------------------------------------ 底层
    def call(self, cmd_type: str, **params: Any) -> Any:
        """发送一条命令并返回 result；status=error 时抛出 BlenderMCPError。"""
        raw = self._request({"type": cmd_type, "params": params})
        payload = json.loads(raw)
        if payload.get("status") != "success":
            message = payload.get("message") or payload.get("error") or raw
            raise BlenderMCPError(f"{cmd_type}: {message}")
        return payload.get("result")

    def _request(self, message: dict[str, Any]) -> str:
        """把请求写入 socket，并累积读取直到得到一段完整 JSON 文本。"""
        data = json.dumps(message, ensure_ascii=False).encode("utf-8")
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout) as sock:
                sock.settimeout(self.timeout)
                sock.sendall(data)

                buffer = b""
                while True:
                    try:
                        chunk = sock.recv(RECV_CHUNK)
                    except socket.timeout as exc:
                        raise BlenderMCPError(
                            f"等待 Blender 响应超时（{self.timeout:g}s）；"
                            "若脚本耗时较长，可调大 --timeout"
                        ) from exc
                    if not chunk:
                        break
                    buffer += chunk
                    try:
                        # 插件可能分多次 send，必须等整段 JSON 闭合后再解析
                        json.loads(buffer.decode("utf-8"))
                        return buffer.decode("utf-8")
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        # 半包（含多字节字符被切分），继续读
                        continue
        except BlenderMCPError:
            raise
        except OSError as exc:
            raise BlenderMCPError(
                f"无法连接 BlenderMCP（{self.host}:{self.port}）：{exc}"
                " 请确认 Blender 正在运行，且在 3D 视图侧栏的 MCP 面板中已开启服务。"
            ) from exc

        raise BlenderMCPError("连接已关闭但未收到完整 JSON 响应")

    # ------------------------------------------------------------ 便捷封装
    def ping(self) -> Any:
        return self.call("ping")

    def scene_info(self) -> dict[str, Any]:
        return self.call("get_scene_info")

    def object_info(self, name: str) -> dict[str, Any]:
        return self.call("get_object_info", name=name)

    def list_items(self, query: str = "", limit: int = 30) -> Any:
        return self.call("list_scene_items", query=query, limit=limit)

    def run(self, code: str) -> str:
        """在 Blender 主线程执行一段 Python，返回其 stdout。"""
        result = self.call("execute_code", code=code)
        if isinstance(result, dict):
            return result.get("result", "")
        return str(result)

    def screenshot(self, filepath: str | Path, max_size: int = 1024) -> dict[str, Any]:
        """把当前 3D 视口渲染为图片写到本地（Blender 5.2 用离屏 GPU 渲染）。"""
        target = Path(filepath).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        return self.call(
            "get_viewport_screenshot",
            max_size=max_size,
            filepath=target.as_posix(),
            format=target.suffix.lstrip(".").lower() or "png",
        )

    def export(
        self,
        filepath: str | Path,
        fmt: str = "glb",
        objects: list[str] | None = None,
        selection_only: bool = False,
    ) -> Any:
        target = Path(filepath).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        return self.call(
            "export_scene",
            filepath=target.as_posix(),
            format=fmt,
            object_names=objects or [],
            selection_only=selection_only,
        )


# ---------------------------------------------------------------------- CLI
def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="直连 BlenderMCP 插件（127.0.0.1:9876）执行命令、跑脚本、截图与导出。"
    )
    parser.add_argument("--host", default=DEFAULT_HOST, help="Blender 主机（默认 127.0.0.1）")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="BlenderMCP 端口（默认 9876）")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="单次调用超时秒数")
    parser.add_argument("--json", action="store_true", help="输出原始 JSON 而不是格式化文本")

    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ping", help="存活探测")
    sub.add_parser("scene", help="当前场景概览")
    sub.add_parser("addon", help="插件版本与能力信息")

    p_items = sub.add_parser("items", help="列出场景对象（可按名称过滤）")
    p_items.add_argument("--query", default="", help="名称关键字")
    p_items.add_argument("--limit", type=int, default=30, help="最多返回条数")

    p_info = sub.add_parser("info", help="查看单个对象详情")
    p_info.add_argument("name", help="对象名称")

    p_run = sub.add_parser("run", help="在 Blender 内执行 Python")
    group = p_run.add_mutually_exclusive_group(required=True)
    group.add_argument("-c", "--code", help="直接给出代码字符串")
    group.add_argument("--file", help="读取 .py 文件内容后执行")

    p_shot = sub.add_parser("shot", help="截取 3D 视口到图片")
    p_shot.add_argument("out", help="输出图片路径（png/jpg）")
    p_shot.add_argument("--max-size", type=int, default=1024, help="最长边像素上限")

    p_export = sub.add_parser("export", help="导出当前场景/指定对象为 GLB 或 FBX")
    p_export.add_argument("out", help="输出文件路径")
    p_export.add_argument("--format", choices=["glb", "fbx"], default="glb")
    p_export.add_argument("--objects", default="", help="逗号分隔的对象名（连同子对象导出）")
    p_export.add_argument("--selection", action="store_true", help="仅导出当前选中的对象")

    p_call = sub.add_parser("call", help="调用任意命令（result 以 JSON 打印）")
    p_call.add_argument("type", help="命令名，如 get_addon_info")
    p_call.add_argument("--params", default="{}", help="命令参数 JSON")

    p_raw = sub.add_parser("raw", help="发送原始 JSON 请求文本")
    p_raw.add_argument("payload", nargs="?", help="JSON 文本；省略则从标准输入读取")

    return parser


def _print_json(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    # Windows 控制台默认 GBK，统一成 UTF-8 避免中文输出乱码
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:
            pass

    args = _build_parser().parse_args(argv)
    client = BlenderMCP(host=args.host, port=args.port, timeout=args.timeout)

    try:
        if args.command == "raw":
            text = args.payload if args.payload is not None else sys.stdin.read()
            raw = client._request(json.loads(text))
            print(raw if args.json else json.dumps(json.loads(raw), ensure_ascii=False, indent=2))
            return EXIT_OK

        if args.command == "ping":
            result = client.ping()
        elif args.command == "scene":
            result = client.scene_info()
        elif args.command == "addon":
            result = client.call("get_addon_info")
        elif args.command == "items":
            result = client.list_items(query=args.query, limit=args.limit)
        elif args.command == "info":
            result = client.object_info(args.name)
        elif args.command == "run":
            result = client.run(args.code if args.code is not None else Path(args.file).read_text(encoding="utf-8"))
        elif args.command == "shot":
            result = client.screenshot(args.out, max_size=args.max_size)
        elif args.command == "export":
            names = [n.strip() for n in args.objects.split(",") if n.strip()]
            result = client.export(args.out, fmt=args.format, objects=names, selection_only=args.selection)
        elif args.command == "call":
            result = client.call(args.type, **json.loads(args.params))
        else:  # pragma: no cover - argparse 已限制
            raise BlenderMCPError(f"未知命令：{args.command}")
    except BlenderMCPError as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        # 连接/协议问题用 2，Blender 返回 error 用 1
        return EXIT_TRANSPORT_ERROR if "无法连接" in str(exc) or "超时" in str(exc) or "关闭" in str(exc) else EXIT_REMOTE_ERROR

    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    elif args.command == "run":
        # execute_code 的 result 是脚本 stdout，直接原样输出
        print(result, end="" if result.endswith("\n") else "\n")
    elif args.command in ("items",) and isinstance(result, dict):
        # list_scene_items 可能带过滤元信息，单独折叠成更易读的列表
        items = result.get("items") or result.get("objects") or []
        print(f"匹配 {len(items)} 项" + (f"（共 {result.get('total')} 项）" if result.get("total") is not None else ""))
        for item in items:
            if isinstance(item, dict):
                print("  - " + json.dumps(item, ensure_ascii=False))
            else:
                print(f"  - {item}")
        extras = {k: v for k, v in result.items() if k not in ("items", "objects")}
        if extras:
            print(json.dumps(extras, ensure_ascii=False))
    else:
        _print_json(result)
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
