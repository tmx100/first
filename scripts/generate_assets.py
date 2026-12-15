"""素材打包脚本：把 Blender 产出与语音合成结果整理进 backend/static，并生成 seed/manifest.json。

用法（在仓库根目录执行，使用后端虚拟环境的 Python）：
    backend/.venv/Scripts/python.exe scripts/generate_assets.py            # 缺失的语音才合成
    backend/.venv/Scripts/python.exe scripts/generate_assets.py --force-tts  # 强制重新合成全部语音

流程：
    1. 模型：assets/exports/*.glb → backend/static/models/
    2. 封面：assets/review 预览图 → 裁切 4:3、1280px 宽 → WebP → backend/static/images/covers/
    3. 语音：edge-tts（晓晓）合成 MP3 → backend/static/audio/；失败时降级到本机 Windows SAPI（Huihui）+ ffmpeg
    4. 读取音频时长 / 大小，按展台位置生成 backend/seed/manifest.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageOps
from mutagen.mp3 import MP3

ROOT = Path(__file__).resolve().parents[1]
BACKEND_STATIC = ROOT / "backend" / "static"
MODELS_DIR = BACKEND_STATIC / "models"
COVERS_DIR = BACKEND_STATIC / "images" / "covers"
AUDIO_DIR = BACKEND_STATIC / "audio"
MANIFEST_PATH = ROOT / "backend" / "seed" / "manifest.json"

EXPORT_DIR = ROOT / "assets" / "exports"
REVIEW_DIR = ROOT / "assets" / "review"
STATS_BATCH = ROOT / "assets" / "tmp" / "artifacts_stats.json"
STATS_CORE = ROOT / "assets" / "tmp" / "relic_stats.json"

FFMPEG_CANDIDATES = [
    r"C:\Users\tml15\AppData\Local\Programs\StellarPlayer\ffmpeg.exe",
    "ffmpeg",
]

# ---------------------------------------------------------------------------
# 展厅引导语音
# ---------------------------------------------------------------------------
GUIDE_TEXT = (
    "欢迎来到星骸馆。这座漂流在轨道上的线上博物馆，收藏着五件从星海深处打捞上来的遗落造物。"
    "中央展台上悬浮着的，是镇馆之宝零点核心；四座分展台分别陈列着环启星盘、曲率仪、棱镜碑与引力锚。"
    "现在，请使用键盘上的方向键自由漫游，移动鼠标环顾四周。"
    "走近并点击任意一件文物，就能查看它的资料，并聆听讲解。"
    "如果想更近距离地观察，可以按 F 键将它拾起，用鼠标拖动；按下破坏按钮，还能看到它碎裂的样子，再点击重置即可恢复如初。"
    "祝你参观愉快。"
)
GUIDE_VOICE = "zh-CN-XiaoxiaoNeural"

# ---------------------------------------------------------------------------
# 五件文物：文案 + 模型/封面来源 + 摆放参数
# 展台（由 build_hall.py 生成）：CENTER(0,1.24,-2.5) L1(-5.2,0.95,2.7) R1(5.2,0.95,2.7) L2(-5.2,0.95,-7.7) R2(5.2,0.95,-7.7)
# ---------------------------------------------------------------------------
ARTIFACTS = [
    {
        "key": "R01",
        "code": "R01_ZERO_POINT_CORE",
        "name": "零点核心",
        "category": "核心装置",
        "era": "星历 2187",
        "summary": "悬浮于中央展台的晶体能量核心，据传是整座轨道站的动力起点。",
        "description": (
            "零点核心是星骸馆的镇馆之宝，也是目前已知唯一一件能在真空中自行维持能量脉动的遗物。\n\n"
            "它的外壳由一种尚未命名的半透明晶体构成，内部仿佛封存着一小片缓慢旋转的星云。"
            "观测记录显示，核心每十一秒会完成一次轻微的明暗呼吸，与轨道站生命维持系统的节拍完全一致。\n\n"
            "在深空探测队的原始日志里，它被描述为“一处尚未被命名的零点”——第一支发现它的小队正是以此为其命名。"
        ),
        "narration": (
            "零点核心，星历二一八七年出土于轨道站最深处。它半透明的晶体外壳里，封存着一小片缓慢旋转的星云。"
            "每一次明暗呼吸，都与整座空间站的节拍同步。有人说，它就是这座星骸馆的心跳。"
        ),
        "voice": "zh-CN-XiaoxiaoNeural",
        "model_src": "S1_zero_point_core.glb",
        "fragment_src": "S1_zero_point_core_fragments.glb",
        "cover_src": REVIEW_DIR / "S1" / "01_relic_whole.png",
        "audio_file": "R01_zero_point_core.mp3",
        "model_file": "R01_zero_point_core.glb",
        "pedestal": (0.0, 1.24, -2.5),
        "yaw": 0.0,
        "scale": 1.0,
        "click_distance": 6.0,
        "sort_order": 1,
        "extra_height": 0.0,
    },
    {
        "key": "R02",
        "code": "R02_HALO_ARCHIVE",
        "name": "环启星盘",
        "category": "观测仪器",
        "era": "星历 2140",
        "summary": "青铜与精钢铸成的星图罗盘，据说能指出“尚未被看见的星辰”所在的方向。",
        "description": (
            "环启星盘由外层的青铜刻度环、内层的精钢辐环和正中的琥珀色星图核心组成。"
            "八根辐条对应八个古老航向，四枚刻度块则标记着空间站的四条主轨道。\n\n"
            "传说在星历 2140 年的一次深空跃迁中，星盘的核心曾自行亮起，为迷失的船队指出了一条不存在于任何星图上的航道。\n\n"
            "如今它只是安静地悬在展台上方，但每当有人靠近，琥珀色核心总会比平时更亮一些。"
        ),
        "narration": (
            "环启星盘。青铜刻度环、精钢辐环，以及正中的琥珀色星图核心，组成了这件古老的观测仪器。"
            "八根辐条对应八个古老航向。传说在一次深空跃迁中，它的核心曾自行亮起，为迷失的船队指出一条不在任何星图上的航道。"
        ),
        "voice": "zh-CN-XiaoxiaoNeural",
        "model_src": "R02_halo_archive.glb",
        "fragment_src": "R02_halo_archive_fragments.glb",
        "cover_src": REVIEW_DIR / "artifacts" / "R02_halo_archive_whole.png",
        "audio_file": "R02_halo_archive.mp3",
        "model_file": "R02_halo_archive.glb",
        "pedestal": (5.2, 0.95, 2.7),
        "yaw": 0.0,
        "scale": 1.0,
        "click_distance": 5.0,
        "sort_order": 2,
        "extra_height": 0.0,
    },
    {
        "key": "R03",
        "code": "R03_CURVATURE_GYRO",
        "name": "曲率仪·三环",
        "category": "导航仪器",
        "era": "星历 2205",
        "summary": "由三只互相嵌套的钛环与紫晶核心组成的陀螺仪，用于校准曲率航行的方向。",
        "description": (
            "曲率仪的三只环分别对应航向、俯仰与时间偏移三个维度，彼此以不同的倾角嵌套，中心悬浮着一枚紫罗兰色的多面晶核。\n\n"
            "在曲率航行时代，领航员依靠它来判断飞船是否偏离了预定航线；当三环的缺口在某一刻对齐，意味着跃迁窗口已经打开。\n\n"
            "陈列于此的这台仪器，是最后一艘退役民用跃迁船“长夜号”留下的导航核心。"
        ),
        "narration": (
            "曲率仪，三环。三只钛环对应航向、俯仰与时间偏移，彼此嵌套，围绕着一枚紫色的晶核缓缓旋转。"
            "在曲率航行时代，领航员依靠它判断飞船是否偏离航线。当三环的缺口在某刻对齐，就意味着一扇跃迁窗口已经打开。"
        ),
        "voice": "zh-CN-YunxiNeural",
        "model_src": "R03_curvature_gyro.glb",
        "fragment_src": "R03_curvature_gyro_fragments.glb",
        "cover_src": REVIEW_DIR / "artifacts" / "R03_curvature_gyro_whole.png",
        "audio_file": "R03_curvature_gyro.mp3",
        "model_file": "R03_curvature_gyro.glb",
        "pedestal": (-5.2, 0.95, 2.7),
        "yaw": 15.0,
        "scale": 1.0,
        "click_distance": 5.0,
        "sort_order": 3,
        "extra_height": 0.0,
    },
    {
        "key": "R04",
        "code": "R04_PRISM_OBELISK",
        "name": "棱镜碑",
        "category": "能源遗物",
        "era": "星历 2096",
        "summary": "六棱紫晶方尖碑，会将照到碑身上的光重新折射成七种颜色的能量流。",
        "description": (
            "棱镜碑的碑身是一整块六棱紫晶，基座与束带由耐高温的青铜合金包覆，碑身上嵌着一枚发光的符文晶片，与三枚悬浮碎晶形成了某种尚未破解的共振。\n\n"
            "实验记录表明，当强光照射碑体时，晶体内部会依次亮起七种颜色，并以极低的热损耗输出能量。\n\n"
            "没人知道它是用什么工艺雕琢出来的——这种晶体在已知的任何星球上都未曾被发现。"
        ),
        "narration": (
            "棱镜碑。一整块六棱紫晶，被青铜基座稳稳托起，碑身周围悬浮着三枚碎晶。"
            "当强光照射碑体，晶体内部会依次亮起七种颜色，并以极低的热损耗输出能量。至今没有人知道，这种晶体来自哪一颗星球。"
        ),
        "voice": "zh-CN-XiaoyiNeural",
        "model_src": "R04_prism_obelisk.glb",
        "fragment_src": "R04_prism_obelisk_fragments.glb",
        "cover_src": REVIEW_DIR / "artifacts" / "R04_prism_obelisk_whole.png",
        "audio_file": "R04_prism_obelisk.mp3",
        "model_file": "R04_prism_obelisk.glb",
        "pedestal": (-5.2, 0.95, -7.7),
        "yaw": 0.0,
        "scale": 1.0,
        "click_distance": 5.5,
        "sort_order": 4,
        "extra_height": 0.0,
    },
    {
        "key": "R05",
        "code": "R05_GRAVITY_ANCHOR",
        "name": "引力锚",
        "category": "轨道构件",
        "era": "星历 2231",
        "summary": "沉铁铸就的环形锚具，曾用于固定整座空间站，使其悬停在引力井的边缘。",
        "description": (
            "引力锚主体是一只厚重的沉铁环，四只黄铜夹块均匀分布在环身，中轴悬垂着一枚翡翠色的能量核。\n\n"
            "星历 2231 年，第一批轨道站建设者将它沉入一颗气态巨行星的引力井边缘，用以稳住尚未合拢的站体结构。\n\n"
            "任务结束之后，引力锚被回收并送入星骸馆保存。即使已经过去了近百年，它的能量核依然保持着稳定的微光。"
        ),
        "narration": (
            "引力锚。厚重的沉铁环，四只黄铜夹块，以及悬垂在中轴上的一枚翡翠色能量核。"
            "星历二二三一年，建设者们把它沉入一颗气态巨行星的引力井边缘，用来稳住尚未合拢的空间站结构。"
            "近百年过去，它的能量核依然亮着微光。"
        ),
        "voice": "zh-CN-YunxiNeural",
        "model_src": "R05_gravity_anchor.glb",
        "fragment_src": "R05_gravity_anchor_fragments.glb",
        "cover_src": REVIEW_DIR / "artifacts" / "R05_gravity_anchor_whole.png",
        "audio_file": "R05_gravity_anchor.mp3",
        "model_file": "R05_gravity_anchor.glb",
        "pedestal": (5.2, 0.95, -7.7),
        "yaw": 0.0,
        "scale": 1.0,
        "click_distance": 5.5,
        "sort_order": 5,
        "extra_height": 0.0,
    },
]


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
def log(msg: str) -> None:
    print(f"[assets] {msg}", flush=True)


def find_ffmpeg() -> str | None:
    for cand in FFMPEG_CANDIDATES:
        if Path(cand).is_file():
            return cand
        found = shutil.which(cand)
        if found:
            return found
    return None


async def _edge_tts_save(text: str, voice: str, out_path: Path) -> None:
    import edge_tts  # 延迟导入：未安装时仍可走 SAPI 降级

    communicate = edge_tts.Communicate(text, voice, rate="+4%")
    await communicate.save(str(out_path))


def tts_edge(text: str, voice: str, out_path: Path, timeout: float = 75.0) -> bool:
    """在线神经语音（edge-tts）。失败返回 False。"""
    try:
        asyncio.run(asyncio.wait_for(_edge_tts_save(text, voice, out_path), timeout=timeout))
    except Exception as exc:  # noqa: BLE001
        log(f"edge-tts 失败（{voice}）：{exc}")
        return False
    ok = out_path.is_file() and out_path.stat().st_size > 1500
    if not ok:
        log("edge-tts 返回的文件为空")
    return ok


def tts_sapi(text: str, out_path: Path, rate: int = 178) -> bool:
    """离线降级：Windows 自带 SAPI（中文语音 Huihui）输出 WAV，再用 ffmpeg 转 MP3。"""
    import pyttsx3

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        log("未找到 ffmpeg，无法把 WAV 转为 MP3")
        return False
    try:
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "sapi.wav"
            engine = pyttsx3.init()
            # 优先选择中文语音（Huihui）
            for v in engine.getProperty("voices"):
                if "zh" in str(getattr(v, "id", "")).lower() or "huihui" in v.name.lower():
                    engine.setProperty("voice", v.id)
                    break
            engine.setProperty("rate", rate)
            engine.setProperty("volume", 1.0)
            engine.save_to_file(text, str(wav))
            engine.runAndWait()
            if not wav.is_file() or wav.stat().st_size < 1000:
                log("SAPI 未生成有效 WAV")
                return False
            proc = subprocess.run(
                [ffmpeg, "-y", "-loglevel", "error", "-i", str(wav), "-codec:a", "libmp3lame", "-b:a", "96k", "-ar", "24000", "-ac", "1", str(out_path)],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                log(f"ffmpeg 转码失败：{proc.stderr[:200]}")
                return False
            return out_path.is_file() and out_path.stat().st_size > 1500
    except Exception as exc:  # noqa: BLE001
        log(f"SAPI 合成失败：{exc}")
        return False


def ensure_audio(key: str, text: str, voice: str, out_path: Path, force: bool) -> None:
    if out_path.is_file() and out_path.stat().st_size > 1500 and not force:
        log(f"语音已存在，跳过：{out_path.name}")
        return
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp.mp3")
    if tmp.exists():
        tmp.unlink()

    # 1. 首选 edge-tts（最多 3 次）
    for attempt in range(1, 11):
        if tts_edge(text, voice, tmp):
            tmp.replace(out_path)
            log(f"edge-tts 合成成功：{out_path.name}（{out_path.stat().st_size} bytes）")
            return
        log(f"第 {attempt} 次 edge-tts 尝试失败，稍后重试…")
        import time

        time.sleep(1.5)

    # 2. 降级 SAPI
    tmp.unlink(missing_ok=True)
    if tts_sapi(text, out_path):
        log(f"SAPI 降级合成成功：{out_path.name}（{out_path.stat().st_size} bytes）")
        return
    raise RuntimeError(f"语音合成失败：{key}")


def probe_mp3(path: Path) -> tuple[float, int]:
    """返回（时长秒，文件字节数）"""
    try:
        duration = float(MP3(str(path)).info.length)
    except Exception:  # noqa: BLE001
        duration = 0.0
    return round(duration, 2), path.stat().st_size


def build_cover(src: Path, dst: Path, width: int = 1280, height: int = 960) -> None:
    if not src.is_file():
        raise FileNotFoundError(f"封面来源图不存在：{src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = im.convert("RGB")
        # 居中裁切到 4:3，再缩放到 1280×960
        im = ImageOps.fit(im, (width, height), method=Image.LANCZOS, centering=(0.5, 0.5))
        im.save(dst, "WEBP", quality=88, method=6)
    log(f"封面已生成：{dst.name}（{dst.stat().st_size} bytes）")


def load_sizes() -> dict[str, tuple[float, float, float]]:
    """读取各文物包围盒尺寸（宽、深、高，y-up 坐标系）"""
    sizes: dict[str, tuple[float, float, float]] = {}
    if STATS_BATCH.is_file():
        batch = json.loads(STATS_BATCH.read_text(encoding="utf-8"))
        for code, item in batch.items():
            s = item.get("size") or [0, 0, 0]
            # 统计键为 R02_halo_archive 这类完整编码，这里按 R02 前缀索引
            prefix = code.split("_", 1)[0]
            # Blender 尺寸为 (x, y, z=高)；three.js 中 y 朝上
            sizes[prefix] = (float(s[0]), float(s[1]), float(s[2]))
    if STATS_CORE.is_file():
        core = json.loads(STATS_CORE.read_text(encoding="utf-8"))
        bb = core.get("whole", {}).get("bbox")
        if bb:
            mn, mx = bb["min"], bb["max"]
            sizes["R01"] = (mx[0] - mn[0], mx[1] - mn[1], mx[2] - mn[2])
    return sizes


def main() -> int:
    parser = argparse.ArgumentParser(description="打包静态素材并写入种子清单")
    parser.add_argument("--force-tts", action="store_true", help="强制重新合成全部语音")
    parser.add_argument("--only", default="", help="只重新合成指定语音（逗号分隔：guide,R01,R02）")
    args = parser.parse_args()
    only = {x.strip() for x in args.only.split(",") if x.strip()}

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)

    # 1. 展厅模型
    hall_src = EXPORT_DIR / "S1_hall.glb"
    if not hall_src.is_file():
        raise FileNotFoundError(f"缺少展厅模型：{hall_src}")
    shutil.copy2(hall_src, MODELS_DIR / "hall.glb")
    log(f"展厅模型：{hall_src.name} → models/hall.glb（{hall_src.stat().st_size} bytes）")

    # 2. 展厅引导语音
    guide_file = "hall_guide.mp3"
    ensure_audio("guide", GUIDE_TEXT, GUIDE_VOICE, AUDIO_DIR / guide_file, args.force_tts or "guide" in only)
    guide_dur, guide_size = probe_mp3(AUDIO_DIR / guide_file)

    # 3. 文物：模型 / 碎片 / 封面 / 语音
    sizes = load_sizes()
    audios: list[dict] = [
        {
            "key": "guide",
            "name": "星骸馆·展厅引导语音",
            "audio_type": "hall_guide",
            "file_path": f"/static/audio/{guide_file}",
            "duration_sec": guide_dur,
            "file_size_bytes": guide_size,
            "status": 1,
        }
    ]
    artifacts: list[dict] = []

    for item in ARTIFACTS:
        key = item["key"]
        code = item["code"]

        # 模型文件
        model_src = EXPORT_DIR / item["model_src"]
        frag_src = EXPORT_DIR / item["fragment_src"]
        model_dst = MODELS_DIR / item["model_file"]
        frag_dst = MODELS_DIR / item["model_file"].replace(".glb", "_fragments.glb")
        if not model_src.is_file():
            raise FileNotFoundError(f"缺少文物模型：{model_src}")
        shutil.copy2(model_src, model_dst)
        shutil.copy2(frag_src, frag_dst)
        log(f"{code}：模型 {model_dst.name}（{model_dst.stat().st_size} B），碎片 {frag_dst.name}（{frag_dst.stat().st_size} B）")

        # 封面
        cover_dst = COVERS_DIR / item["model_file"].replace(".glb", ".webp")
        build_cover(item["cover_src"], cover_dst)

        # 讲解语音
        audio_key = f"audio_{key}"
        ensure_audio(key, item["narration"], item.get("voice", "zh-CN-XiaoxiaoNeural"), AUDIO_DIR / item["audio_file"], args.force_tts or key in only)
        dur, size = probe_mp3(AUDIO_DIR / item["audio_file"])
        audios.append(
            {
                "key": audio_key,
                "name": f"{item['name']}·讲解语音",
                "audio_type": "artifact",
                "file_path": f"/static/audio/{item['audio_file']}",
                "duration_sec": dur,
                "file_size_bytes": size,
                "status": 1,
            }
        )

        # 摆放：模型原点为几何中心 → y = 展台顶面高度 + 模型高度的一半 × 缩放 + 额外悬浮
        w, d, h = sizes.get(key, (0.8, 0.8, 0.8))
        scale = float(item["scale"])
        px, top, pz = item["pedestal"]
        pos_y = round(top + (h * scale) / 2 + float(item.get("extra_height", 0.0)) + 0.01, 4)
        collider = {
            "size": [round(w * scale * 0.88, 3), round(h * scale * 0.92, 3), round(d * scale * 0.88, 3)],
            "offset": [0.0, 0.0, 0.0],
        }
        artifacts.append(
            {
                "code": code,
                "name": item["name"],
                "category": item["category"],
                "era": item["era"],
                "summary": item["summary"],
                "description": item["description"],
                "cover_image_path": f"/static/images/covers/{cover_dst.name}",
                "model_path": f"/static/models/{model_dst.name}",
                "fragment_model_path": f"/static/models/{frag_dst.name}",
                "audio_key": audio_key,
                "transform": {
                    "position": [float(px), pos_y, float(pz)],
                    "rotation": [0.0, float(item["yaw"]), 0.0],
                    "scale": scale,
                },
                "collider": collider,
                "interact": {
                    "pickable": True,
                    "fracturable": True,
                    "click_distance": float(item["click_distance"]),
                },
                "status": 1,
                "sort_order": int(item["sort_order"]),
            }
        )
        log(f"{code}：摆放在 ({px}, {pos_y}, {pz})，模型高 {h:.3f}m")

    manifest = {
        "hall": {"model_url": "/static/models/hall.glb", "spawn": [0.0, 0.0, 7.2]},
        "audios": audios,
        "artifacts": artifacts,
    }
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"种子清单已写入：{MANIFEST_PATH.relative_to(ROOT)}")
    log("全部完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
