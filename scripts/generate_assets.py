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
# 在展文物（当前 11 件），摆放参数取自展厅布局 assets/tmp/hall_layout.json：
# 参观动线：入口右转沿 θ 递增依次 序厅(Z1) → 第一~第三篇章 → 终章(Z5)
#   CN01 青铜缶：序厅 Z1-2，θ=332.4°、台面高 0.90，three 坐标 (7.7986, 0.90, 4.077)；yaw=-117.6°（θ-450°）
#   SS02 金叶子：第一篇章 Z2-2，θ=378.2°、台面高 0.90，three 坐标 (8.3598, 0.90, -2.7485)；yaw=-71.8°
#   MOD01 岸桥：终章 Z5-1，θ=219.6°、台面高 0.90，three 坐标 (-6.7805, 0.90, 5.6093)；yaw=-230.4°（=129.6°）
#   SH01 神舟：展厅正中央（厅心潮池，池面椭圆 rx=6.95、rz=2.78），船体长轴沿 X 轴（yaw=0），
#              剑底以下没入池面：position y = center_pre_z − pool_sink（模型导出时已按包围盒中心居中）
# yaw 单位度，使文物正面朝向厅心；模型原点为包围盒中心 → position y = 台面高 + 模型高/2 + 0.01
# 注：MOD01 为 1:40 展示模型，XY 原点在门架中心（不是包围盒中心），position 直接落在展台中心
# 注：interact 除 pickable / click_distance 外，另支持 explodable（结构分解）与 movable（可拾取移动）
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
        # 厅心神舟：固定在潮池中不可拾取，但 22 个命名部件可逐件拆开，故开放结构分解
        "movable": False,
        "explodable": True,
        "hull_length": 12.08,
        "hull_beam": 3.44,
        "draft": 1.2,
        "mast_top": 5.85,
    },
    # ---- 小白礁 I 号清代沉船出水文物（NB01–NB07，外部水下考古模型包）----
    # 模型原点在底面中心（非包围盒中心），dimensions 为实测 (宽, 深, 高) 米；
    # position.y = 台面高 0.90 + 0.01 − bbox.min.y × scale，yaw = θ − 90° 使正面朝向厅心。
    {
        "key": "NB01",
        "code": "NB01_QINGHUA_DOU",
        "name": "清·青花瓷豆（蓝地白花莲瓣纹）",
        "category": "出水瓷器",
        "era": "清·道光",
        "summary": "小白礁 I 号沉船出水青花瓷豆：喇叭圈足、束腰柄承托十六瓣花口豆盘，外壁蓝地白花莲瓣开光，内壁绘折枝莲纹。",
        "description": (
            "青花瓷豆是清代常见的供器与陈设器。此件出水于象山渔山列岛「小白礁 I 号」清代沉船，通高 10.75 厘米、口径约 18 厘米。器形由喇叭形圈足、束腰柄和半球形豆盘组成，口沿压印成十六瓣花口，线条自下而上收放有致。\n\n"
            "外壁以青花分层装饰：口沿为青蓝宽带与双弦纹，腹部十六个莲瓣开光内绘对称宝杵花，柄部饰八组朝下如意云头，足部绕斜方格锦纹与弦纹；豆盘内壁则以蓝地白花绘折枝莲纹。青花发色浓艳，纹样随器形转折起伏，是清代民窑青花中颇见巧思的一路。\n\n"
            "本件模型依据出水文物公开照片程序化复原，外壁与内壁分件建模，纹饰由贴图呈现；展厅按实物约 1.6 倍放大陈列，便于近观花口与青花纹样。"
        ),
        "narration": (
            "这件青花瓷豆出水于象山渔山列岛的小白礁一号清代沉船。"
            "它通高约十厘米，由喇叭形圈足、束腰柄和花口豆盘组成，口沿做成十六瓣花形。"
            "外壁以青花分层装饰，十六个莲瓣开光里绘着对称的宝杵花；"
            "豆盘内壁则绘有一朵折枝莲纹。"
            "清代青花瓷沿着海路行销各地，这一抹幽蓝也随商船沉入了东海。"
        ),
        "voice": "zh-CN-XiaoxiaoNeural",
        "model_src": "NB01_QINGHUA_DOU.glb",
        "cover_src": REVIEW_DIR / "artifacts" / "NB01_QINGHUA_DOU_whole.png",
        "audio_file": "NB01_qinghua_dou.mp3",
        "model_file": "NB01_qinghua_dou.glb",
        "pedestal": (8.7764, 0.90, -0.6445),
        "yaw": -85.8,
        "scale": 1.6,
        "click_distance": 6.0,
        "sort_order": 6,
        "extra_height": 0.0,
        "dimensions": (0.1854, 0.1854, 0.1079),
    },
    {
        "key": "NB02",
        "code": "NB02_QINGHUA_BOWL",
        "name": "清·青花瓷碗（缠枝花卉纹）",
        "category": "出水瓷器",
        "era": "清·道光",
        "summary": "小白礁 I 号沉船出水青花瓷碗：敞口弧腹、圈足，外壁满绘缠枝花卉，内壁中心团花与四组折枝，青花淡雅。",
        "description": (
            "青花瓷碗是清代民窑最大宗的生产品类之一，既供日用，也随商船外销。此件出水于「小白礁 I 号」沉船，高 6.55 厘米、口径 14.68 厘米、足径约 6.5 厘米，敞口、弧腹、圈足，器形规整。\n\n"
            "外壁口沿绘双弦纹，腹部满绘缠枝花卉：四朵主花由波状主藤与双线伴藤串联，间以叶片、副花与卷须花蕾，下腹与足部再以双线收束；内壁中心为双圈团花，井壁绘四组小折枝花，口沿绕窄青边与双圈线。青花色调清雅，笔意流畅。\n\n"
            "本件模型依据公开照片程序化复原，内外壁分件建模，纹饰由贴图呈现；展厅按实物约 1.6 倍放大陈列。"
        ),
        "narration": (
            "这件青花瓷碗也出自小白礁一号沉船。"
            "它高约六点五厘米，敞口弧腹，下承圈足。"
            "外壁满绘缠枝花卉，四朵主花由波状藤蔓串联，间以叶片和花蕾；"
            "碗内中心是一朵团花，四壁还点缀着四组小折枝。"
            "青花色调清雅，是清代民窑日用瓷中常见的装饰。"
            "碗、盘、豆这类瓷器耐海水浸泡，往往是沉船出水文物里数量最多的一类。"
        ),
        "voice": "zh-CN-XiaoxiaoNeural",
        "model_src": "NB02_QINGHUA_BOWL.glb",
        "cover_src": REVIEW_DIR / "artifacts" / "NB02_QINGHUA_BOWL_whole.png",
        "audio_file": "NB02_qinghua_bowl.mp3",
        "model_file": "NB02_qinghua_bowl.glb",
        "pedestal": (7.4465, 0.90, -4.6893),
        "yaw": -57.8,
        "scale": 1.6,
        "click_distance": 6.0,
        "sort_order": 7,
        "extra_height": 0.0,
        "dimensions": (0.1468, 0.1468, 0.0623),
    },
    {
        "key": "NB03",
        "code": "NB03_WUCAI_JAR",
        "name": "清·五彩盖罐（海生物凝结）",
        "category": "出水瓷器",
        "era": "清·道光",
        "summary": "小白礁 I 号沉船出水五彩将军罐：盖钮三级宝珠，白釉五彩花卉，腹部与盖面凝结厚层钙质海生物结壳、藤壶与藻膜。",
        "description": (
            "这件五彩盖罐出水于「小白礁 I 号」沉船，通高 30 厘米、腹径 25.2 厘米，为乾隆式将军罐造型：圈足、鼓腹、短直颈，折沿盖上立竹节钮座与三级宝珠尖钮，盖与罐可分。白釉上以红、绿、黄绘五彩花卉，腹部六组主花、肩部红点与绿璎珞带，盖面饰绿红卷枝。\n\n"
            "沉船长期埋藏海底，罐体腹部与盖面凝结了厚层钙质结壳，最厚处约 10 毫米，其上附着藤壶壳板、龙介虫管、深色孔洞与橄榄绿藻膜，原本的五彩纹饰只在结壳间隙隐约透出。这件器物因此不仅是一件瓷器，也是一枚记录海底埋藏环境的「时间胶囊」。\n\n"
            "本件模型依据公开照片程序化复原：结壳与藤壶为参数化近似生成，被结壳遮盖的五彩纹饰属保守补全；展厅按实物约 1.2 倍放大陈列。"
        ),
        "narration": (
            "这件五彩盖罐同样出自小白礁一号沉船。"
            "它通高三十厘米，是清代乾隆式将军罐造型，盖顶立着三级宝珠钮。"
            "白釉上用红、绿、黄绘着五彩花卉。"
            "沉入海底的岁月里，它的腹部和盖面结满了厚厚的钙质结壳、藤壶和藻膜，最厚的地方约有一厘米，原本鲜艳的彩绘只在结壳缝隙里若隐若现，也把那段海底时光留在了器物表面。"
        ),
        "voice": "zh-CN-XiaoxiaoNeural",
        "model_src": "NB03_WUCAI_JAR.glb",
        "cover_src": REVIEW_DIR / "artifacts" / "NB03_WUCAI_JAR_whole.png",
        "audio_file": "NB03_wucai_jar.mp3",
        "model_file": "NB03_wucai_jar.glb",
        "pedestal": (5.4661, 0.90, 6.8965),
        "yaw": -141.6,
        "scale": 1.2,
        "click_distance": 6.0,
        "sort_order": 5,
        "extra_height": 0.0,
        "dimensions": (0.265, 0.2649, 0.3),
    },
    {
        "key": "NB04",
        "code": "NB04_YUANHE_SEAL",
        "name": "清·「源合盛记」叶腊石印章",
        "category": "出水印章",
        "era": "清·道光",
        "summary": "小白礁 I 号沉船出水叶腊石私印：印面 2.8 厘米见方，阴刻楷书「源合盛记」四字，双线边框，是清代商号信物的实物见证。",
        "description": (
            "这是一枚叶腊石质地的方形私印，出水于「小白礁 I 号」沉船。印面 28×28 毫米，通高约 42 毫米；印文分两列，左列自上而下为「源」「合」，右列自上而下为「盛」「记」，读作「源合盛记」。字口阴刻，楷体字形清晰，槽底圆化，印面四周起双线边框，最外一周为凸起边栏，带红褐沁色与磨耗高光。\n\n"
            "从印文看，它很可能是清代商号的经营性印章，用于货物、账目或票据的钤记，与沉船所载贸易货物相互印证。印体通高在照片中不可见，模型参照同类私印「高约为面宽 1.4 至 1.6 倍」推定，属示意性复原；印面汉字为示意释读，并非拓本逐笔复原。\n\n"
            "本件模型依据公开照片程序化重建，印面为真实几何浮雕加底色与法线贴图；因印体甚小，展厅按实物 4 倍放大陈列，便于辨认印文。"
        ),
        "narration": (
            "这枚小小的叶腊石印章，出水于小白礁一号沉船。"
            "印面只有二十八毫米见方，上面阴刻着四个楷书字：左边自上而下是源、合，右边是盛、记，读作源合盛记。"
            "它很可能是一家清代商号的经营性印章，用来给货物或票据钤记。"
            "印章虽然体量不大，却为这艘沉船的贸易背景提供了难得的名物线索。"
        ),
        "voice": "zh-CN-XiaoxiaoNeural",
        "model_src": "NB04_YUANHE_SEAL.glb",
        "cover_src": REVIEW_DIR / "artifacts" / "NB04_YUANHE_SEAL_whole.png",
        "audio_file": "NB04_yuanhe_seal.mp3",
        "model_file": "NB04_yuanhe_seal.glb",
        "pedestal": (1.8296, 0.90, -8.6077),
        "yaw": -12.0,
        "scale": 4.0,
        "click_distance": 6.0,
        "sort_order": 9,
        "extra_height": 0.0,
        "dimensions": (0.0281, 0.0281, 0.0418),
    },
    {
        "key": "NB05",
        "code": "NB05_QIANLONG_COINS",
        "name": "清·乾隆嘉庆道光通宝铜钱（三十枚）",
        "category": "古钱币",
        "era": "清·道光",
        "summary": "小白礁 I 号沉船出水铜钱三十枚，乾隆、嘉庆、道光三朝通宝成组排列，方圆郭廓清晰，锈色灰白、青灰与土黄相间。",
        "description": (
            "这组铜钱共三十枚，出水于「小白礁 I 号」沉船，按原物照片排成五行六列，整组外包约 19.4×16 厘米。单枚直径 23.4 至 25.4 毫米、厚 1.05 至 1.35 毫米，外圆内方，面背均有周郭与穿郭，方孔朝向略有错落。\n\n"
            "钱文正面为「乾隆通宝」「嘉庆通宝」「道光通宝」三种，各十枚混排，材质锈色分别偏灰白、青灰与土黄，对应海底埋藏形成的不同锈蚀面貌。由于出水后钱文多已锈蚀难辨，具体年号对应、锈斑形态与直径差异为依沉船年代背景所作的保守设定；背面钱局文字未能释读，以抽象笔画示意。\n\n"
            "本件模型依据公开照片程序化复原，三十枚钱币为独立网格，逐枚排布与随机转角均与照片大体重合；展厅按实物 2 倍放大陈列。"
        ),
        "narration": (
            "这组铜钱一共三十枚，出水于小白礁一号沉船，排成五行六列。"
            "它们分别是乾隆通宝、嘉庆通宝和道光通宝，直径大约二点四厘米。"
            "由于长期泡在海底，钱文大多已经锈蚀难辨，锈色也分成灰白、青灰和土黄。"
            "清代道光年间，铜钱仍是市面流通的主要货币，这组钱币也为判断沉船年代提供了参考。"
        ),
        "voice": "zh-CN-XiaoxiaoNeural",
        "model_src": "NB05_QIANLONG_COINS.glb",
        "cover_src": REVIEW_DIR / "artifacts" / "NB05_QIANLONG_COINS_whole.png",
        "audio_file": "NB05_qianlong_coins.mp3",
        "model_file": "NB05_qianlong_coins.glb",
        "pedestal": (6.0909, 0.90, -6.3515),
        "yaw": -43.8,
        "scale": 2.0,
        "click_distance": 6.0,
        "sort_order": 8,
        "extra_height": 0.0,
        "dimensions": (0.1938, 0.1602, 0.0027),
    },
    {
        "key": "NB06",
        "code": "NB06_MENGCHEN_TEAPOT",
        "name": "清·孟臣款紫砂壶",
        "category": "紫砂器",
        "era": "清·道光",
        "summary": "小白礁 I 号沉船出水紫砂水平壶：扁圆鼓腹、短弯流、C 形把，壶盖已失，红褐泥色带火疵水渍，为清代外销茶具。",
        "description": (
            "这把紫砂壶出水于「小白礁 I 号」沉船，壶身最大腹径 10.5 厘米，通高 5.56 厘米，含流与把总宽约 15 厘米。器形为「水平壶」式：矮圈足，扁圆鼓腹，肩部收至短颈，口沿作厚唇盘口；C 形圆截面耳把与短弯直流分别嵌接于肩部两侧。\n\n"
            "照片显示此壶出水时已缺失壶盖，模型按「盖缺失」处理，未补配壶盖，壶内腔以深色材质单独建出。壶身呈红褐紫砂泥色，腹面可见深浅不一的水渍与火疵斑，细砂质感明显。孟臣款紫砂壶在清代闽粤及南洋一带广受欢迎，常随商船外销，是海上茶贸易的见证。\n\n"
            "本件模型依据公开照片程序化复原，把、流与器身为穿插结合的独立网格；款识位置在照片中不可见，未建模。展厅按实物 1.8 倍放大陈列。"
        ),
        "narration": (
            "这把紫砂壶同样出水于小白礁一号沉船，壶身扁圆，配短弯流和 C 形耳把。"
            "壶盖已经缺失，只留下敞口和内腔。"
            "壶身是红褐色的紫砂泥，表面深浅不一的斑痕，是长期海水浸泡留下的水渍。"
            "孟臣款紫砂壶在清代闽粤和南洋一带很受欢迎，常随商船远销海外，也是海上茶贸易的一件实物见证。"
        ),
        "voice": "zh-CN-XiaoxiaoNeural",
        "model_src": "NB06_MENGCHEN_TEAPOT.glb",
        "cover_src": REVIEW_DIR / "artifacts" / "NB06_MENGCHEN_TEAPOT_whole.png",
        "audio_file": "NB06_mengchen_teapot.mp3",
        "model_file": "NB06_mengchen_teapot.glb",
        "pedestal": (-1.8296, 0.90, -8.6077),
        "yaw": 12.0,
        "scale": 1.8,
        "click_distance": 6.0,
        "sort_order": 10,
        "extra_height": 0.0,
        "dimensions": (0.151, 0.1054, 0.0605),
    },
    {
        "key": "NB07",
        "code": "NB07_BROWN_EWER",
        "name": "清·褐釉执壶（海生物附着）",
        "category": "出水瓷器",
        "era": "清·道光",
        "summary": "小白礁 I 号沉船出水褐釉执壶：盘口短颈、卵形腹、粗短弯流，无柄，颈肩与腹侧凝结白色龙介虫管和藤壶壳板。",
        "description": (
            "这件执壶出水于「小白礁 I 号」沉船，通高约 30 厘米、最大腹径 22.2 厘米、流尖至器身通宽约 24.1 厘米（高度依据照片比例假定）。器形为厚卷唇盘口、短颈、丰满卵形腹，下腹渐收成近圆底；右肩出一支粗短弯流，流根粗壮、向上前方弯出，器身不见把手——原器或本无柄，也可能把手已残失。\n\n"
            "釉色深褐近黑，表面带油脂光泽与横向拉坯、釉痕，下腹与底部偏黄褐，覆有灰白色埋藏尘膜。最醒目的是海生物附着：颈下周圈、右肩经腹侧向右下延伸的斜向大片、左肩与左腹的散片，由白色钙质龙介虫管、小藤壶壳板与深色孔洞组成，最厚约 13 毫米；肩部另附数枚深色锰质结核。附着物的位置与厚度为依据照片分布大势的参数化生成，并非逐管还原。\n\n"
            "本件模型依据公开照片程序化重建，展厅按实物 1.3 倍放大陈列。"
        ),
        "narration": (
            "这件褐釉执壶出水于小白礁一号沉船。"
            "它高约三十厘米，盘口短颈、腹部浑圆，右肩伸出一支粗短的弯流，器身没有把手。"
            "深褐色的釉面带着油脂般的光泽。"
            "在海底的岁月里，它的颈部和肩腹附着了一层厚厚的白色海生物结壳，有龙介虫管、小藤壶，还有深色的结核，最厚的地方超过一厘米，像给执壶披上了一件海生物的衣裳。"
        ),
        "voice": "zh-CN-XiaoxiaoNeural",
        "model_src": "NB07_BROWN_EWER.glb",
        "cover_src": REVIEW_DIR / "artifacts" / "NB07_BROWN_EWER_whole.png",
        "audio_file": "NB07_brown_ewer.mp3",
        "model_file": "NB07_brown_ewer.glb",
        "pedestal": (-7.9625, 0.90, -3.7469),
        "yaw": 64.8,
        "scale": 1.3,
        "click_distance": 6.0,
        "sort_order": 11,
        "extra_height": 0.0,
        "dimensions": (0.2413, 0.2254, 0.299),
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

    # 3. 文物：模型 / 封面 / 语音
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

        # 模型文件
        model_src = EXPORT_DIR / item["model_src"]
        model_dst = MODELS_DIR / item["model_file"]
        if not model_src.is_file():
            raise FileNotFoundError(f"缺少文物模型：{model_src}")
        shutil.copy2(model_src, model_dst)
        log(f"{code}：模型 {model_dst.name}（{model_dst.stat().st_size} B）")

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
        w, d, h = item.get("dimensions") or sizes.get(key, (0.8, 0.8, 0.8))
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
                "audio_key": audio_key,
                "transform": {
                    "position": [float(px), pos_y, float(pz)],
                    "rotation": [0.0, float(item["yaw"]), 0.0],
                    "scale": scale,
                },
                "collider": collider,
                "interact": {
                    "pickable": True,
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
