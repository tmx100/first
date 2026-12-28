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
STATS_FOU = ROOT / "assets" / "tmp" / "fou_stats.json"
STATS_LEAF = ROOT / "assets" / "tmp" / "leaf_stats.json"
STATS_CRANE = ROOT / "assets" / "tmp" / "crane_stats.json"
STATS_SHIP = ROOT / "assets" / "tmp" / "ship_stats.json"

FFMPEG_CANDIDATES = [
    r"C:\Users\tml15\AppData\Local\Programs\StellarPlayer\ffmpeg.exe",
    "ffmpeg",
]

# ---------------------------------------------------------------------------
# 展厅引导语音
# ---------------------------------------------------------------------------
GUIDE_TEXT = (
    "欢迎来到港通天下·海洋文明叙事展厅。这座环形展厅以砂岩浮雕长墙，讲述中国港口从先民泛舟到现代航运的故事。"
    "序厅里，七千年前的独木舟与战国羽人划船纹青铜缶，带我们回到舟楫初兴的年代。"
    "第一篇章，唐宋明州港千帆云集，罗盘、金叶子、梅瓶与铜镜，见证海上丝路的繁华。"
    "第二篇章，元明巨舰远航，郑和船队扬帆四海。第三篇章，清代洋货东来，海上贸易留下余韵。"
    "终章，一九五八年世界第一台岸边集装箱装卸岸桥，把中国港口推向现代。"
    "请使用键盘上的方向键或 WASD 自由漫游，移动鼠标环顾四周。"
    "走近展台并点击文物，就能查看它的资料，并聆听讲解。"
    "按 F 键可以拾取文物，近距离细看。祝你参观愉快。"
)
GUIDE_VOICE = "zh-CN-XiaoxiaoNeural"

# ---------------------------------------------------------------------------
# 在展文物（当前 4 件），摆放参数取自展厅布局 assets/tmp/hall_layout.json：
# 参观动线：入口右转沿 θ 递增依次 序厅(Z1) → 第一~第三篇章 → 终章(Z5)
#   CN01 青铜缶：序厅 Z1-2，θ=332.4°、台面高 0.90，three 坐标 (7.7986, 0.90, 4.077)；yaw=-117.6°（θ-450°）
#   SS02 金叶子：第一篇章 Z2-2，θ=378.2°、台面高 0.90，three 坐标 (8.3598, 0.90, -2.7485)；yaw=-71.8°
#   MOD01 岸桥：终章 Z5-1，θ=219.6°、台面高 0.90，three 坐标 (-6.7805, 0.90, 5.6093)；yaw=-230.4°（=129.6°）
#   SH01 神舟：展厅正中央（厅心潮池，池面椭圆 rx=6.95、rz=2.78），船体长轴沿 X 轴（yaw=0），
#              剑底以下没入池面：position y = center_pre_z − pool_sink（模型导出时已按包围盒中心居中）
# yaw 单位度，使文物正面朝向厅心；模型原点为包围盒中心 → position y = 台面高 + 模型高/2 + 0.01
# 注：MOD01 为 1:40 展示模型，XY 原点在门架中心（不是包围盒中心），position 直接落在展台中心
# 注：interact 除 pickable / fracturable / click_distance 外，另支持 explodable（结构分解）与 movable（可拾取移动）
# ---------------------------------------------------------------------------
ARTIFACTS = [
    {
        "key": "CN01",
        "code": "CN01_FEATHER_BOAT_FOU",
        "name": "战国·羽人划船纹青铜缶",
        "category": "青铜礼器",
        "era": "战国",
        "summary": "战国青铜盛酒礼器，鼓腹带盖、圈足外撇，腹部环饰四组羽人划船纹与鱼纹。",
        "description": (
            "青铜缶是战国时期流行的盛酒礼器，也常作宴飨时的击节乐器。此缶通高 37.8 厘米，口径 23.6 厘米，腹径 50.5 厘米，底径 25.5 厘米。"
            "器身圆盖居中，盖上立环钮；鼓腹饱满，两侧对称铸有铺首衔环耳，圈足外撇，线条自上而下收放有致。\n\n"
            "腹部最醒目的是环体一周的四组羽人划船纹：舟船狭长，首尾翘起，头戴羽饰的划手列坐其间，姿态整齐；舟间以鱼纹相隔，上下界以数道弦纹。"
            "这类纹饰在战国青铜器上多见于南方水泽地区，被认为与祭祀竞渡、水上劳作等场景相关。\n\n"
            "本件文物以 Blender 参数化建模：器身、器盖、盖钮与铺首衔环为实体几何，纹饰则通过底色贴图与法线贴图呈现，以便在 Web 端保持轻量。"
        ),
        "narration": (
            "战国，羽人划船纹青铜缶。它是古人盛酒的礼器，通高三十七点八厘米，鼓腹带盖，两侧铺首衔环，圈足外撇。"
            "腹部一周环绕着四组羽人划船纹：狭长的舟船上，头戴羽饰的划手们列坐其间，舟与舟之间以鱼纹相隔。"
            "这些纹饰被认为与南方水泽地区的祭祀竞渡有关，也让我们得以窥见两千多年前的水上生活。"
        ),
        "voice": "zh-CN-XiaoxiaoNeural",
        "model_src": "CN01_FEATHER_BOAT_FOU.glb",
        "fragment_src": None,
        "cover_src": REVIEW_DIR / "artifacts" / "CN01_FEATHER_BOAT_FOU_whole.png",
        "audio_file": "CN01_feather_boat_fou.mp3",
        "model_file": "CN01_feather_boat_fou.glb",
        "pedestal": (7.7986, 0.90, 4.077),
        "yaw": -117.6,
        "scale": 1.0,
        "click_distance": 6.0,
        "sort_order": 1,
        "extra_height": 0.0,
    },
    {
        "key": "SS02",
        "code": "SS02_GOLD_LEAF",
        "name": "南宋·金叶子",
        "category": "金银货币",
        "era": "南宋",
        "summary": "南宋黄金货币，薄金片折叠成长条、五片错落叠放，表面满布褶皱并钤「陈二郎十分金」戳记。",
        "description": (
            "金叶子是南宋时期通行的一种黄金货币。它由极薄的金片折叠成长条，多片错落叠放；"
            "单片长 10.40 厘米、宽 2.52 厘米，折叠多层后厚约 0.09 厘米。\n\n"
            "金片正面满布锤揲与揉折留下的细密褶皱，顶角折向背面形成折角，左侧留有一道折边缝；"
            "片上钤盖竖排戳记「陈二郎十分金」，标明金银铺号与成色。金叶子便于随身携带与分割支付，"
            "多用于大宗贸易和远途结算，是南宋海外贸易繁荣的实物见证。\n\n"
            "本件文物以 Blender 参数化建模：五片薄壳网格承担错落叠放与折角，褶皱、戳记与折边缝由 "
            "2048×2048 五列贴图图集（底色 / 法线 / 粗糙金属度）呈现，以便在 Web 端保持轻量。"
        ),
        "narration": (
            "南宋金叶子，是南宋时期通行的一种黄金货币。极薄的金片被折叠成长条，多片错落叠放。"
            "单片长约十厘米，宽约二点五厘米，表面布满锤揲留下的细密褶皱，顶角还折向背面。"
            "片上钤盖着竖排戳记，陈二郎十分金，标明了金银铺号与成色。"
            "金叶子便于携带和分割，多用于大宗贸易与远途结算，是南宋海外贸易繁荣的实物见证。"
        ),
        "voice": "zh-CN-XiaoxiaoNeural",
        "model_src": "SS02_GOLD_LEAF.glb",
        "fragment_src": None,
        "cover_src": REVIEW_DIR / "artifacts" / "SS02_GOLD_LEAF_whole.png",
        "audio_file": "SS02_gold_leaf.mp3",
        "model_file": "SS02_gold_leaf.glb",
        "pedestal": (8.3598, 0.90, -2.7485),
        "yaw": -71.8,
        "scale": 1.0,
        "click_distance": 6.0,
        "sort_order": 2,
        "extra_height": 0.0,
    },
    {
        "key": "MOD01",
        "code": "MOD01_CONTAINER_CRANE",
        "name": "1958·世界第一台岸边集装箱装卸岸桥",
        "category": "港口机械",
        "era": "1958",
        "summary": "1958 年问世的岸边集装箱装卸岸桥（1:40 模型）：蓝色 A 型门式钢架、54 m 海侧悬臂与白色机房。",
        "description": (
            "岸边集装箱装卸岸桥（Ship-to-Shore Gantry Crane，简称岸桥）是集装箱码头前沿的主力装卸设备。"
            "1958 年，世界第一台岸桥投入使用，集装箱运输从此由码头岸壁走向规模化；宁波中国港口博物馆藏有其实物。\n\n"
            "本件按 1:40 制作：蓝色 A 型箱形门式钢架总高 40 米、大车轨距 10.5 米、门架轮距 11.4 米；"
            "箱形桁架臂架自铰点向海侧前伸 54 米、陆侧后伸 9 米，由塔顶滑轮组经拉杆与背拉杆悬吊。"
            "白色机房长侧面书「CHINA PORT MUSEUM」并饰港口博物馆馆徽；黄色小车沿臂架运行，"
            "四根钢丝绳吊挂 12.2 × 2.44 米的集装箱吊具；后支腿外侧设斜梯与三层休息平台，臂架两侧设走道与栏杆。\n\n"
            "模型以 Blender 参数化建模：门架、臂架、机房、梯道与大车台车为实体几何，"
            "漆面由可平铺贴图（底色 / 法线 / 粗糙金属度）与机房馆名贴图呈现，全部内嵌于 GLB，便于 Web 端轻量展示。"
        ),
        "narration": (
            "一九五八年，世界第一台岸边集装箱装卸岸桥投入使用，集装箱运输由此走上规模化。"
            "这件模型按一比四十制作：蓝色 A 型门式钢架高四十米，大车轨距十点五米；"
            "箱形桁架臂架向海侧前伸五十四米，由塔顶滑轮组和拉杆吊起。"
            "白色机房侧面写着中国港口博物馆的英文馆名；黄色小车沿臂架运行，用四根钢丝绳吊起集装箱吊具。"
            "从木舟到岸桥，港口装卸的变迁，正是港通天下的缩影。"
        ),
        "voice": "zh-CN-XiaoxiaoNeural",
        "model_src": "MOD01_CONTAINER_CRANE.glb",
        "fragment_src": None,
        "cover_src": REVIEW_DIR / "artifacts" / "MOD01_CONTAINER_CRANE_whole.png",
        "audio_file": "MOD01_container_crane.mp3",
        "model_file": "MOD01_container_crane.glb",
        "pedestal": (-6.7805, 0.90, 5.6093),
        "yaw": -230.4,
        "scale": 1.0,
        "click_distance": 6.0,
        "sort_order": 3,
        "extra_height": 0.0,
    },
    {
        "key": "SH01",
        "code": "SH01_SONG_SHENZHOU",
        "name": "北宋·明州神舟",
        "category": "古船复原模型",
        "era": "北宋",
        "summary": "北宋明州建造的远洋使船「神舟」复原船模：尖底宽体、首尾高昂，三桅竹篾硬帆，多层甲板与艉楼舱室，见证宋代明州造船业与海上丝绸之路的繁盛。",
        "description": (
            "北宋元丰元年（1078 年）与宣和五年（1123 年），朝廷两次在明州（今宁波）建造出使高丽的「神舟」。"
            "宣和五年的使团由两艘神舟与六艘客舟组成，自明州港启航。宋代明州是全国重要的对外贸易港与造船中心，"
            "明州船场还承担官船建造，造船规模宏大。\n\n"
            "本件为神舟复原船模（船长 13.04 米、最大船宽 3.45 米、总高 7.54 米），参照文献记载与宋代海船考古材料复原："
            "尖底 V 形横剖面、宽体、首尾高昂；船体以 10 道肋板与 5 道水密舱壁构成骨架，外覆木板船壳；"
            "三桅（首桅、主桅、尾桅）悬挂竹篾硬帆，帆面设横向竹撑道，可升降、可转动受风；"
            "主甲板随首尾起翘，下设底舱甲板；艉部高起三层艉楼舱室，重檐翘角、檐角悬灯笼，伸出大舵柄操纵艉部大舵；"
            "舷侧通长设栏杆，甲板置绞缆盘、货舱口格栅、艉部小艇与船首双石锚。\n\n"
            "模型以 Blender 参数化建造，共 22 个命名部件（左右舷船壳、艉封板、龙骨、肋板与水密舱壁、底舱与主甲板、"
            "艉楼、艏楼、栏杆、三桅三帆、大舵、锚、小艇等），深棕旧木贴图为 1024×1024 可平铺底色 / 法线 / 粗糙金属度贴图，"
            "全部内嵌于 GLB。展陈于展厅正中央的椭圆形潮池中，龙骨以下没入池面；选中后按 E 可展开结构分解，逐层查看船壳、骨架、甲板、舱室与桅帆。"
        ),
        "narration": (
            "北宋元丰元年和宣和五年，朝廷两次在明州，也就是今天的宁波，建造出使高丽的神舟。"
            "宣和五年，两艘神舟与六艘客舟从明州港启航。"
            "这件复原船模长十三米，尖底宽体，首尾高昂；三根桅杆悬挂竹篾硬帆，帆面上有一道道横向竹撑。"
            "船身以十道肋板和五道水密舱壁为骨架，高起的艉楼里伸出大舵柄，操纵艉部的巨舵。"
            "巨大的船体与成熟的造船技术，见证了宋代明州作为造船中心与海上丝绸之路重要港口的繁盛。"
            "选中后按 E 键，还可以展开它的结构分解。"
        ),
        "voice": "zh-CN-XiaoxiaoNeural",
        "model_src": "SH01_SONG_SHENZHOU.glb",
        "fragment_src": None,
        "cover_src": REVIEW_DIR / "artifacts" / "SH01_SONG_SHENZHOU_whole.png",
        "audio_file": "SH01_song_shenzhou.mp3",
        "model_file": "SH01_song_shenzhou.glb",
        # 展厅正中央：船体长轴沿 X 轴，水线（龙骨以上 1.20 m）略高于池面；pool_sink 为龙骨线相对池面下沉的展示深度（米）
        "pedestal": (0.0, 0.0, 0.0),
        "pool_sink": 0.38,
        "yaw": 0.0,
        "scale": 1.0,
        "click_distance": 15.0,
        "sort_order": 4,
        "extra_height": 0.0,
        # 厅心神舟：固定在潮池中不可拾取；22 个命名部件逐件可拆，但单件碎裂只会切到第一块网格，故不开放破坏
        "movable": False,
        "fracturable": False,
        "explodable": True,
        "hull_length": 12.08,
        "hull_beam": 3.44,
        "draft": 1.2,
        "mast_top": 5.85,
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
    if STATS_FOU.is_file():
        fou = json.loads(STATS_FOU.read_text(encoding="utf-8"))
        m = fou.get("measured_cm") or {}
        if m:
            # (宽=含双耳, 深=腹径, 高)
            sizes["CN01"] = (m["width_with_ears_cm"] / 100, m["depth_cm"] / 100, m["height_cm"] / 100)
    if STATS_LEAF.is_file():
        leaf = json.loads(STATS_LEAF.read_text(encoding="utf-8"))
        m = leaf.get("measured_cm") or {}
        if m:
            # (宽=叠放总宽, 深=叠放总进深, 高=整体高)
            sizes["SS02"] = (m["total_width_cm"] / 100, m["total_depth_cm"] / 100, m["total_height_cm"] / 100)
    if STATS_CRANE.is_file():
        crane = json.loads(STATS_CRANE.read_text(encoding="utf-8"))
        m = crane.get("measured") or {}
        if m:
            # 展示模型（1:40）包围盒：x 沿臂架方向（三视图正视横向），y 沿轨距方向，z 为高度
            sizes["MOD01"] = (m["model_total_x_m"], m["model_total_y_m"], m["model_total_z_m"])
    if STATS_SHIP.is_file():
        ship = json.loads(STATS_SHIP.read_text(encoding="utf-8"))
        m = ship.get("dimensions_m") or {}
        if m:
            # 神舟包围盒（three 坐标）：x 为船长（含艉旗与舵），z 为最大船宽，y 为总高（龙骨底至桅旗）
            sizes["SH01"] = (m["length"], m["beam"], m["height"])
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
    hall_src = EXPORT_DIR / "HALL_maritime_gallery.glb"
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
            "name": "港通天下 · 展厅引导语音",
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

        # 模型文件（碎片模型可选：未提供时前端走实时 Voronoi 碎裂）
        model_src = EXPORT_DIR / item["model_src"]
        frag_name = item.get("fragment_src")
        frag_src = EXPORT_DIR / frag_name if frag_name else None
        model_dst = MODELS_DIR / item["model_file"]
        if not model_src.is_file():
            raise FileNotFoundError(f"缺少文物模型：{model_src}")
        shutil.copy2(model_src, model_dst)
        if frag_src is not None:
            frag_dst = MODELS_DIR / item["model_file"].replace(".glb", "_fragments.glb")
            shutil.copy2(frag_src, frag_dst)
            log(f"{code}：模型 {model_dst.name}（{model_dst.stat().st_size} B），碎片 {frag_dst.name}（{frag_dst.stat().st_size} B）")
        else:
            frag_dst = None
            log(f"{code}：模型 {model_dst.name}（{model_dst.stat().st_size} B），无预切碎片（实时碎裂）")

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
        if item.get("pool_sink") is not None:
            # 厅心潮池：剑底以下没入池面。模型已按包围盒中心居中，包围盒中心高度 center_pre_z 处对应 y=0，
            # 令展示坐标 z_pre = pool_sink 落到地面 → position y = center_pre_z − pool_sink
            ship = json.loads(STATS_SHIP.read_text(encoding="utf-8"))
            center_z = float(ship["center_pre"][2])
            pos_y = round((center_z - float(item["pool_sink"])) * scale, 4)
            collider = {
                "size": [round(w * scale * 0.96, 3), round(h * scale * 0.75, 3), round(d * scale * 1.02, 3)],
                "offset": [0.0, 0.0, 0.0],
            }
        else:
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
                "fragment_model_path": f"/static/models/{frag_dst.name}" if frag_dst else None,
                "audio_key": audio_key,
                "transform": {
                    "position": [float(px), pos_y, float(pz)],
                    "rotation": [0.0, float(item["yaw"]), 0.0],
                    "scale": scale,
                },
                "collider": collider,
                "interact": {
                    "pickable": True,
                    "fracturable": bool(item.get("fracturable", True)),
                    "explodable": bool(item.get("explodable", True)),
                    "movable": bool(item.get("movable", True)),
                    "click_distance": float(item["click_distance"]),
                },
                "status": 1,
                "sort_order": int(item["sort_order"]),
            }
        )
        log(f"{code}：摆放在 ({px}, {pos_y}, {pz})，模型高 {h:.3f}m，交互 {artifacts[-1]['interact']}")

    manifest = {
        "hall": {
            "name": "港通天下 · 海洋文明叙事展厅",
            "model_url": "/static/models/hall.glb",
            "spawn": [0.0, 0.0, 9.3],
        },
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
