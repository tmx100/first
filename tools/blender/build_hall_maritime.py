"""港通天下 · 海洋文明叙事展厅（环形 5 篇章展厅）—— Blender 程序化建模脚本。

运行（工程根目录，Blender 5.2）：
    "F:/develop/Blender 5.2/blender.exe" -b --python tools/blender/build_hall_maritime.py -- [--quick] [--no-render]

风格参照港口博物馆“港通天下”浮雕主墙：
  · 环形砂岩高浮雕墙（序厅 / 第一~第三篇章 / 终章 / 入口主墙），暖金灯槽 + 檐口齿饰
  · 阶梯式吊顶 + 深蓝星空穹顶 + 嵌入式筒灯
  · 深色胡桃木地板 + 黄铜罗盘拼花
  · 岩石导览屏、黄铜立柱围栏、10 座石质展台、3D 立体标题

产出：
  assets/exports/HALL_maritime_gallery.glb
  assets/blender/hall_maritime.blend
  assets/review/hall_maritime/00_overview.png / 01_entrance_title.png / 02_relief_detail.png
  assets/tmp/hall_layout.json（展区角度、展台槽位、出生点，供后端 manifest 使用）
"""
from __future__ import annotations

import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bl_common import (  # noqa: E402
    add_area_light,
    add_camera,
    add_point_light,
    add_spot_light,
    ensure_collection,
    export_glb,
    make_material,
    render_still,
    reset_scene,
    setup_cycles,
)

ROOT = Path(__file__).resolve().parents[2]
TEX = ROOT / "assets" / "textures" / "hall"
OUT_GLB = ROOT / "assets" / "exports" / "HALL_maritime_gallery.glb"
OUT_BLEND = ROOT / "assets" / "blender" / "hall_maritime.blend"
OUT_REVIEW = ROOT / "assets" / "review" / "hall_maritime"
OUT_LAYOUT = ROOT / "assets" / "tmp" / "hall_layout.json"
FONT_DIR = Path("C:/Windows/Fonts")

QUICK = "--quick" in sys.argv
NO_RENDER = "--no-render" in sys.argv
TAU = math.tau
D2R = math.pi / 180.0

# ---------------------------------------------------------------------------
# 平面与竖向尺寸（Blender：X 右、Y 纵深、Z 上；导出 glTF 后 three 坐标 = (x, z, -y)）
# ---------------------------------------------------------------------------
R_WALL = 13.20
Z_WALL0 = 0.40
Z_WALL1 = 5.98
Z_CEIL = 6.62
R_DOME = 6.60
H_DOME = 3.00
CEIL_IN1, CEIL_IN2 = 10.55, 9.15      # 外白圈内缘 / 星空蓝带内缘
DOWN_R = 11.65
PED_R = 8.80
PED_TOP = 0.90
R_POST = 11.95
SPAWN = (0.0, -9.30, 0.0)             # Blender 坐标 → three (0, 0, 9.30)
KIOSK = (0.15, -11.55, 0.0)

# 展区按参观习惯顺序环绕排布：观众从入口（θ=252°~288°）进入后右转，
# 沿 θ 递增方向依次参观：序厅 → 第一篇章 → 第二篇章 → 第三篇章 → 终章，
# 终章恰好回到入口左侧，形成一条不走回头路的单向环线。
FEATURE = {"key": "FEAT", "lo": 252.0, "hi": 288.0, "center": 270.0}
ZONES = [
    {
        "key": "Z1", "name": "序厅", "sub": "海起洪荒 · 舟始先民", "era": "远古 · 先民时代",
        "lo": 288.0, "hi": 352.8, "theme": "海起洪荒・舟始先民",
        "guide_text": "七千年前，浙东先民临水而居，刳木为舟，破浪而行。舟船，是人类拥抱海洋的第一步。青铜缶上的羽人竞渡，记录着古越人扬帆竞渡的古老图景。",
        "slots": [
            {"slot": "Z1-1", "theta": 308.4, "relic": "明・独木舟", "code": "MS01_DUGOUT_CANOE"},
            {"slot": "Z1-2", "theta": 332.4, "relic": "战国羽人划船纹青铜缶", "code": "CN01_FEATHER_BOAT_FOU"},
        ],
    },
    {
        "key": "Z2", "name": "第一篇章", "sub": "丝路帆影 · 明州通商", "era": "唐 · 宋",
        "lo": 352.8, "hi": 417.6, "theme": "丝路帆影・明州通商（唐宋）",
        "guide_text": "唐宋，明州港千帆云集。罗盘指引航向，金叶子作为大额贸易货币流通海外，瓷器、铜镜沿着海路远销异域。",
        "slots": [
            {"slot": "Z2-1", "theta": 364.2, "relic": "南宋执罗盘陶俑", "code": "SS01_COMPASS_FIGURINE"},
            {"slot": "Z2-2", "theta": 378.2, "relic": "南宋金叶子", "code": "SS02_GOLD_LEAF"},
            {"slot": "Z2-3", "theta": 392.2, "relic": "南宋吉州窑剔刻四凤纹黑釉梅瓶", "code": "SS03_JIZHOU_MEIPING"},
            {"slot": "Z2-4", "theta": 406.2, "relic": "五代花鸟纹青铜镜", "code": "SS04_BRONZE_MIRROR"},
        ],
    },
    {
        "key": "Z3", "name": "第二篇章", "sub": "巨舰远航 · 海邦万国", "era": "元 · 明",
        "lo": 417.6, "hi": 482.4, "theme": "巨舰远航・海邦万国（元明）",
        "guide_text": "元明时代，海上航路通达四海。郑和船队扬帆远航，浙东船只也参与远洋航行，车马、器物随商贸往来流转。",
        "slots": [
            {"slot": "Z3-1", "theta": 438.0, "relic": "元车马出行黑陶俑组", "code": "YM01_CHARIOT_POTTERY"},
            {"slot": "Z3-2", "theta": 462.0, "relic": "明郑和木雕像", "code": "YM02_ZHENGHE_STATUE"},
        ],
    },
    {
        "key": "Z4", "name": "第三篇章", "sub": "洋货东来 · 海贸余韵", "era": "清",
        "lo": 122.4, "hi": 187.2, "theme": "洋货东来・海贸余韵（清）",
        "guide_text": "清代海上贸易持续繁荣，江南精巧工艺顺着海路销往海外，这件象牙提篮，是中国手工艺走向世界的见证。",
        "slots": [
            {"slot": "Z4-1", "theta": 154.8, "relic": "清象牙提篮", "code": "QING01_IVORY_BASKET"},
        ],
    },
    {
        "key": "Z5", "name": "终章", "sub": "潮向现代 · 港通天下", "era": "1958 — 今",
        "lo": 187.2, "hi": 252.0, "theme": "潮向现代・港通天下",
        "guide_text": "时代浪潮转向现代，集装箱改变全球航运。从木舟到巨型岸桥，宁波港一路成长为世界级大港，港通天下。",
        "slots": [
            {"slot": "Z5-1", "theta": 219.6, "relic": "1958 世界第一台岸边集装箱装卸岸桥", "code": "MOD01_CONTAINER_CRANE"},
        ],
    },
]

# 各篇章半透明浮空背景面板（弧墙前方、展绳外侧）
R_PANEL = 12.42
PANEL_Z = 2.68
PANEL_W = 4.68
PANEL_H = 1.56

# 墙面灯光开关：入口主墙右侧（导览屏旁），按下切换「仅展陈射灯」氛围照明
SWITCH_THETA = 278.6
SWITCH_R = 13.05          # 开关面板正面参考半径
SWITCH_Z = 1.42

# 标题（立体字）：tag / main / era
TITLE_MAIN = ("港通天下", "STXINGKA.TTF", 1.34, 4.20, 0.075, 0.010, 0.075, 4.90)
TITLE_SUB = ("中国港口历史陈列", "STZHONGS.TTF", 0.34, 3.30, 0.022, 0.002, 0.070, 4.60)
TITLE_EN = ("PORT LEADING TO THE WORLD  ·  CHINESE PORT HISTORY EXHIBITION", "STZHONGS.TTF", 0.105, 2.98, 0.007, 0.0005, 0.060, 4.70)


def polar_xy(r: float, deg: float):
    a = deg * D2R
    return r * math.cos(a), r * math.sin(a)


def three_coords(x: float, y: float, z: float):
    """Blender (x, y, z) → three.js (x, z, -y)，保留 4 位小数。"""
    return [round(x, 4), round(z, 4), round(-y, 4)]


# ---------------------------------------------------------------------------
# 场景 / 材质
# ---------------------------------------------------------------------------
reset_scene()
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
COL_ARCH = ensure_collection("HALL_Arch")
COL_PED = ensure_collection("HALL_Pedestals")
COL_EXPORT = ensure_collection("HALL_ExportTmp")
COL_LIGHT = ensure_collection("LGT_Preview")
COL_CAM = ensure_collection("CAM_Preview")

EXPORT_OBJS: list[bpy.types.Object] = []


def pack_load(path: Path):
    img = bpy.data.images.load(str(path), check_existing=True)
    try:
        img.pack()
    except Exception as exc:  # noqa: BLE001
        print("[hall] pack failed", path.name, exc)
    return img


def linear(c):
    """sRGB 0-255 → 线性 0-1，便于按观感定义颜色。"""
    out = []
    for v in c:
        s = v / 255.0
        out.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return tuple(out)


def make_tex_mat(name, base=None, normal=None, *, rough=0.75, metallic=0.0, emission=None, emission_strength=0.0,
                 normal_strength=1.0, base_color=(0.8, 0.8, 0.8), emission_color=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = False
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metallic
    if base is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = pack_load(TEX / base)
        tex.location = (-520, 260)
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if normal is not None:
        ntex = nt.nodes.new("ShaderNodeTexImage")
        ntex.image = pack_load(TEX / normal)
        ntex.image.colorspace_settings.name = "Non-Color"
        ntex.location = (-520, -120)
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = normal_strength
        nmap.location = (-220, -120)
        nt.links.new(ntex.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    if emission is not None:
        etex = nt.nodes.new("ShaderNodeTexImage")
        etex.image = pack_load(TEX / emission)
        etex.location = (-520, -420)
        nt.links.new(etex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    elif emission_color is not None and emission_strength > 0:
        bsdf.inputs["Emission Color"].default_value = (*emission_color, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def make_panel_mat(name, tex_file, emission_strength=1.70, rough=0.16):
    """半透明自发光面板材质：RGBA 贴图 → 底色/自发光 + Alpha 混合（导出 glTF alphaMode=BLEND）。"""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = False
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.55, 0.66, 0.82, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = 0.0
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = pack_load(TEX / tex_file)
    tex.location = (-520, 160)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = emission_strength
    for attr, val in (("blend_method", "BLEND"), ("surface_render_method", "BLENDED"),
                      ("show_transparent_back", True), ("use_transparency_overlap", True)):
        try:
            setattr(mat, attr, val)
        except Exception:  # noqa: BLE001
            pass
    return mat


def plain_mat(name, rgb, rough=0.7, metallic=0.0, emission_color=None, emission_strength=0.0):
    m = make_material(name, base=(*linear(rgb), 1.0), metallic=metallic, roughness=rough,
                      emission=linear(emission_color) if emission_color else None, emission_strength=emission_strength)
    m.use_backface_culling = False
    return m


MATS = {
    "wall_feat": make_tex_mat("MAT_Hall_Relief_Feat", "wall_feat_basecolor.jpg", "wall_feat_normal.jpg", rough=0.78, normal_strength=0.62),
    "wall_z1": make_tex_mat("MAT_Hall_Relief_Z1", "wall_z1_basecolor.jpg", "wall_z1_normal.jpg", rough=0.78, normal_strength=0.62),
    "wall_z2": make_tex_mat("MAT_Hall_Relief_Z2", "wall_z2_basecolor.jpg", "wall_z2_normal.jpg", rough=0.78, normal_strength=0.62),
    "wall_z3": make_tex_mat("MAT_Hall_Relief_Z3", "wall_z3_basecolor.jpg", "wall_z3_normal.jpg", rough=0.78, normal_strength=0.62),
    "wall_z4": make_tex_mat("MAT_Hall_Relief_Z4", "wall_z4_basecolor.jpg", "wall_z4_normal.jpg", rough=0.78, normal_strength=0.62),
    "wall_z5": make_tex_mat("MAT_Hall_Relief_Z5", "wall_z5_basecolor.jpg", "wall_z5_normal.jpg", rough=0.78, normal_strength=0.62),
    "floor": make_tex_mat("MAT_Hall_WoodFloor", "floor_wood_basecolor.jpg", "floor_wood_normal.jpg", rough=0.60, normal_strength=0.32),
    "dome": make_tex_mat("MAT_Hall_DomeStars", "dome_stars.jpg", rough=0.85, emission="dome_stars.jpg", emission_strength=1.15),
    "screen": make_tex_mat("MAT_Hall_KioskScreen", "kiosk_screen.png", rough=0.25, emission="kiosk_screen.png", emission_strength=2.2),
    "panel_z1": make_panel_mat("MAT_Hall_Panel_Z1", "panel_z1.png"),
    "panel_z2": make_panel_mat("MAT_Hall_Panel_Z2", "panel_z2.png"),
    "panel_z3": make_panel_mat("MAT_Hall_Panel_Z3", "panel_z3.png"),
    "panel_z4": make_panel_mat("MAT_Hall_Panel_Z4", "panel_z4.png"),
    "panel_z5": make_panel_mat("MAT_Hall_Panel_Z5", "panel_z5.png"),
    "sand_light": plain_mat("MAT_Hall_Sandstone_Light", (214, 190, 150), rough=0.72),
    "sand_mid": plain_mat("MAT_Hall_Sandstone_Mid", (176, 148, 110), rough=0.78),
    "sand_dark": plain_mat("MAT_Hall_Sandstone_Dark", (86, 66, 46), rough=0.66),
    "base": plain_mat("MAT_Hall_Baseboard", (62, 48, 34), rough=0.5, metallic=0.15),
    "ceiling": plain_mat("MAT_Hall_Ceiling", (226, 216, 196), rough=0.82),
    "navy": plain_mat("MAT_Hall_NavyBand", (8, 20, 54), rough=0.55, emission_color=(22, 56, 140), emission_strength=0.35),
    "cove": plain_mat("MAT_Hall_CoveGold", (255, 208, 130), rough=0.4, emission_color=(255, 168, 76), emission_strength=5.5),
    "downlight": plain_mat("MAT_Hall_Downlight", (255, 240, 210), rough=0.3, emission_color=(255, 224, 170), emission_strength=9.0),
    "brass": plain_mat("MAT_Hall_Brass", (206, 152, 76), rough=0.32, metallic=1.0),
    "bronze": plain_mat("MAT_Hall_Bronze", (98, 68, 40), rough=0.42, metallic=0.85),
    "title": plain_mat("MAT_Hall_TitleBronze", (76, 54, 36), rough=0.36, metallic=0.72),
    "rope": plain_mat("MAT_Hall_Rope", (52, 36, 26), rough=0.92),
    "rock": plain_mat("MAT_Hall_Rock", (52, 47, 42), rough=0.9),
    "kioskframe": plain_mat("MAT_Hall_KioskFrame", (30, 24, 18), rough=0.45, metallic=0.7),
    "pedestal": plain_mat("MAT_Hall_PedestalStone", (188, 164, 128), rough=0.58),
    "pedestal_top": plain_mat("MAT_Hall_PedestalTop", (156, 132, 98), rough=0.5),
    "plaque": plain_mat("MAT_Hall_TitlePlaque", (214, 192, 154), rough=0.62),
    # 墙面灯光开关：铜质底板 + 可读背光铭牌 + 独立材质的按键/指示灯（Three.js 按材质名切换自发光）
    "switch_plate": plain_mat("MAT_Hall_SwitchPlate", (58, 44, 32), rough=0.42, metallic=0.35),
    "switch_label": make_tex_mat("MAT_Hall_SwitchLabel", "switch_label.png", rough=0.5,
                                 emission="switch_label.png", emission_strength=0.95),
    "switch_button": plain_mat("MAT_Hall_SwitchButton", (224, 204, 168), rough=0.32, metallic=0.15,
                               emission_color=(255, 170, 80), emission_strength=0.35),
}


# ---------------------------------------------------------------------------
# 网格工具
# ---------------------------------------------------------------------------
def make_obj(name, verts, faces, mat, col, face_uvs=None, smooth=True) -> bpy.types.Object:
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update(calc_edges=True)
    if face_uvs is not None:
        uv = me.uv_layers.new(name="UVMap")
        idx = 0
        for fu in face_uvs:
            for (u, v) in fu:
                uv.data[idx].uv = (u, v)
                idx += 1
        if idx != len(me.loops):
            print(f"[hall][warn] uv count mismatch {name}: {idx} != {len(me.loops)}")
    if mat is not None:
        me.materials.append(mat)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def polar_surface(name, profile, mat, col, nseg, theta_deg0, theta_deg1, *, flip=False, uv=False, smooth=True):
    """沿 (r,z) 剖面绕 Z 轴旋转出的环带。θ 单位：度。"""
    m = len(profile)
    verts = []
    for i in range(nseg + 1):
        th = (theta_deg0 + (theta_deg1 - theta_deg0) * i / nseg) * D2R
        c, s = math.cos(th), math.sin(th)
        for (r, z) in profile:
            verts.append((r * c, r * s, z))
    faces, fuvs = [], []
    for i in range(nseg):
        for j in range(m - 1):
            a, b, c, d = i * m + j, (i + 1) * m + j, (i + 1) * m + j + 1, i * m + j + 1
            u0, u1 = i / nseg, (i + 1) / nseg
            v0, v1 = j / (m - 1), (j + 1) / (m - 1)
            if not flip:
                faces.append((a, b, c, d))
                fuvs.append([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
            else:
                faces.append((a, d, c, b))
                fuvs.append([(u0, v0), (u0, v1), (u1, v1), (u1, v0)])
    return make_obj(name, verts, faces, mat, col, fuvs if uv else None, smooth)


def annulus(name, r_in, r_out, z, mat, col, nseg=128, down=False, center=(0.0, 0.0)):
    verts, faces = [], []
    cx, cy = center
    for i in range(nseg):
        th = TAU * i / nseg
        c, s = math.cos(th), math.sin(th)
        verts.append((cx + r_in * c, cy + r_in * s, z))
        verts.append((cx + r_out * c, cy + r_out * s, z))
    for i in range(nseg):
        j = (i + 1) % nseg
        a, b, c, d = i * 2, j * 2, j * 2 + 1, i * 2 + 1
        faces.append((a, b, c, d) if not down else (a, d, c, b))
    return make_obj(name, verts, faces, mat, col, None, False)


def radial_box(name, theta_deg, r0, r1, w, z0, z1, mat, col):
    th = theta_deg * D2R
    ur = Vector((math.cos(th), math.sin(th), 0.0))
    ut = Vector((-math.sin(th), math.cos(th), 0.0))
    verts = []
    for z in (z0, z1):
        for (r, s) in ((r0, -w / 2), (r0, w / 2), (r1, w / 2), (r1, -w / 2)):
            p = ur * r + ut * s + Vector((0, 0, z))
            verts.append(tuple(p))
    faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    return make_obj(name, verts, faces, mat, col, None, False)


def torus_obj(name, R, r, z, mat, col, seg=96, sides=8, center=(0.0, 0.0), scale_xy=(1.0, 1.0)):
    cx, cy = center
    sx, sy = scale_xy
    verts, faces = [], []
    for i in range(seg):
        ph = TAU * i / seg
        for j in range(sides):
            ps = TAU * j / sides
            rr = R + r * math.cos(ps)
            verts.append((cx + rr * math.cos(ph) * sx, cy + rr * math.sin(ph) * sy, z + r * math.sin(ps)))
    for i in range(seg):
        ni = (i + 1) % seg
        for j in range(sides):
            nj = (j + 1) % sides
            faces.append((i * sides + j, ni * sides + j, ni * sides + nj, i * sides + nj))
    return make_obj(name, verts, faces, mat, col, None, True)


def tube_obj(name, pts, radius, mat, col, sides=6):
    """沿折线生成圆管（围栏垂绳）。"""
    pts = [Vector(p) for p in pts]
    verts, faces = [], []
    n = len(pts)
    up_ref = Vector((0, 0, 1))
    prev_n = None
    for i, p in enumerate(pts):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        t.normalize()
        if prev_n is None:
            nrm = t.cross(up_ref)
            if nrm.length < 1e-4:
                nrm = Vector((1, 0, 0))
        else:
            nrm = prev_n - t * prev_n.dot(t)
        nrm.normalize()
        prev_n = nrm
        binrm = t.cross(nrm)
        for k in range(sides):
            a = TAU * k / sides
            verts.append(tuple(p + (nrm * math.cos(a) + binrm * math.sin(a)) * radius))
    for i in range(n - 1):
        for k in range(sides):
            nk = (k + 1) % sides
            faces.append((i * sides + k, i * sides + nk, (i + 1) * sides + nk, (i + 1) * sides + k))
    return make_obj(name, verts, faces, mat, col, None, True)


def lathe_obj(name, profile, mat, col, nseg=32, center=(0.0, 0.0, 0.0), smooth=True, scale_xy=(1.0, 1.0)):
    """(r,z) 剖面绕 Z 轴旋成实体；r≈0 的点收成单顶点；scale_xy 可做椭圆截面。"""
    cx, cy, cz = center
    sx, sy = scale_xy
    levels = []
    verts = []
    for (r, z) in profile:
        if r <= 1e-6:
            levels.append([len(verts)])
            verts.append((cx, cy, cz + z))
        else:
            ids = []
            for i in range(nseg):
                th = TAU * i / nseg
                ids.append(len(verts))
                verts.append((cx + r * math.cos(th) * sx, cy + r * math.sin(th) * sy, cz + z))
            levels.append(ids)
    faces = []
    for j in range(len(levels) - 1):
        lo, hi = levels[j], levels[j + 1]
        for i in range(nseg):
            ni = (i + 1) % nseg
            if len(lo) == 1 and len(hi) == 1:
                continue
            if len(lo) == 1:
                faces.append((lo[0], hi[ni], hi[i]))
            elif len(hi) == 1:
                faces.append((lo[i], lo[ni], hi[0]))
            else:
                faces.append((lo[i], lo[ni], hi[ni], hi[i]))
    return make_obj(name, verts, faces, mat, col, None, smooth)


def add_disc_floor():
    nseg = 128
    verts = [(0.0, 0.0, 0.0)]
    uvs = [(0.5, 0.5)]
    R = 13.40
    tile = 4.0
    for i in range(nseg):
        th = TAU * i / nseg
        x, y = R * math.cos(th), R * math.sin(th)
        verts.append((x, y, 0.0))
        uvs.append((x / tile + 0.5, y / tile + 0.5))
    faces, fuvs = [], []
    for i in range(nseg):
        j = (i + 1) % nseg
        faces.append((0, 1 + i, 1 + j))
        fuvs.append([uvs[0], uvs[1 + i], uvs[1 + j]])
    return make_obj("HALL_Floor", verts, faces, MATS["floor"], COL_ARCH, fuvs, False)


def add_dome():
    Rs = (R_DOME * R_DOME + H_DOME * H_DOME) / (2 * H_DOME)
    zc = Z_CEIL + H_DOME - Rs
    amax = math.asin(R_DOME / Rs)
    nseg, nr = 72, 16
    verts = []
    # nr 从顶点到边缘，每行 nseg+1 个顶点
    for j in range(nr + 1):
        a = amax * j / nr
        for i in range(nseg + 1):
            th = TAU * i / nseg
            verts.append((Rs * math.sin(a) * math.cos(th), Rs * math.sin(a) * math.sin(th), zc + Rs * math.cos(a)))
    faces, fuvs = [], []
    m = nseg + 1
    for j in range(nr):
        for i in range(nseg):
            A, B, C, D = j * m + i, j * m + i + 1, (j + 1) * m + i + 1, (j + 1) * m + i
            faces.append((A, B, C, D))
            u0, u1 = i / nseg, (i + 1) / nseg
            v0, v1 = 1.0 - j / nr, 1.0 - (j + 1) / nr  # 顶点 v=1，边缘 v=0
            fuvs.append([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
    return make_obj("HALL_Dome", verts, faces, MATS["dome"], COL_ARCH, fuvs, True)


def circle_disc(name, cx, cy, z, r, mat, col, nseg=16, down=True):
    verts = [(cx, cy, z)]
    for i in range(nseg):
        th = TAU * i / nseg
        verts.append((cx + r * math.cos(th), cy + r * math.sin(th), z))
    faces = []
    for i in range(nseg):
        j = (i + 1) % nseg
        faces.append((0, 1 + i, 1 + j) if not down else (0, 1 + j, 1 + i))
    return make_obj(name, verts, faces, mat, col, None, False)


def make_text(name, text, font_file, size, extrude, mat, col, theta_deg, radius, z, offset=0.0, spacing=1.0):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = text
    cu.font = bpy.data.fonts.load(str(FONT_DIR / font_file), check_existing=True)
    cu.size = size
    cu.extrude = extrude
    cu.offset = offset
    cu.space_character = spacing
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    cu.resolution_u = 1
    tmp = bpy.data.objects.new(name + "_curve", cu)
    col.objects.link(tmp)
    th = theta_deg * D2R
    P = Vector((radius * math.cos(th), radius * math.sin(th), z))
    right = Vector((math.sin(th), -math.cos(th), 0.0))
    up = Vector((0.0, 0.0, 1.0))
    normal = Vector((-math.cos(th), -math.sin(th), 0.0))
    M = Matrix((
        (right.x, up.x, normal.x, P.x),
        (right.y, up.y, normal.y, P.y),
        (right.z, up.z, normal.z, P.z),
        (0.0, 0.0, 0.0, 1.0),
    ))
    tmp.matrix_world = M
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(deps))
    me.name = name
    ob = bpy.data.objects.new(name, me)
    ob.matrix_world = M
    col.objects.link(ob)
    bpy.data.objects.remove(tmp, do_unlink=True)
    me.materials.clear()
    me.materials.append(mat)
    return ob


def make_text_arc(name, text, font_file, size, extrude, mat, col, theta_deg, radius, z, offset=0.0,
                  tracking=0.08, max_width=None, res=1):
    """沿圆弧逐字排布的立体字：每个字符贴在半径 radius 的切平面上，整体在 (theta_deg, z) 居中。
    相比整行切平面，杜绝跨度过大时两端陷入弧形墙面；max_width 为整行最大弧长（超出自动等比缩小）。"""
    chars = []
    for i, ch in enumerate(text):
        if ch == " ":
            chars.append(None)
            continue
        cu = bpy.data.curves.new(f"{name}_{i}", "FONT")
        cu.body = ch
        cu.font = bpy.data.fonts.load(str(FONT_DIR / font_file), check_existing=True)
        cu.size = size
        cu.extrude = extrude
        cu.offset = offset
        cu.align_x = "CENTER"
        cu.align_y = "CENTER"
        cu.resolution_u = res
        tmp = bpy.data.objects.new(f"{name}_{i}_tmp", cu)
        col.objects.link(tmp)
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(tmp.evaluated_get(deps))
        bpy.data.objects.remove(tmp, do_unlink=True)
        xs = [v.co.x for v in me.vertices] if len(me.vertices) else [0.0]
        chars.append((me, max(xs) - min(xs)))
    gap = size * tracking
    widths = [c[1] if c else size * 0.42 for c in chars]
    total = sum(widths) + gap * max(0, len(chars) - 1)
    sx = 1.0
    if max_width and total > max_width:
        sx = max_width / total
    total *= sx
    gap *= sx
    cur = -total * 0.5
    th0 = theta_deg * D2R
    verts, faces = [], []
    for c, w in zip(chars, widths):
        w *= sx
        cx = cur + w * 0.5
        cur += w + gap
        if c is None:
            continue
        me = c[0]
        th = th0 - cx / radius
        cs, sn = math.cos(th), math.sin(th)
        P = Vector((radius * cs, radius * sn, z))
        right = Vector((sn, -cs, 0.0))
        up = Vector((0.0, 0.0, 1.0))
        nrm = Vector((-cs, -sn, 0.0))
        base = len(verts)
        for v in me.vertices:
            q = P + right * (v.co.x * sx) + up * (v.co.y * sx) + nrm * v.co.z
            verts.append((q.x, q.y, q.z))
        for p in me.polygons:
            faces.append(tuple(base + vi for vi in p.vertices))
        bpy.data.meshes.remove(me)
    print(f"[text-arc] {name}: {len(text)} chars, width={total:.3f} m, scale={sx:.3f}, radius={radius}")
    return make_obj(name, verts, faces, mat, col, None, False)


def flat_polygons(name, polys, z, mat, col):
    verts, faces = [], []
    for poly in polys:
        base = len(verts)
        for (x, y) in poly:
            verts.append((x, y, z))
        faces.append(tuple(range(base, base + len(poly))))
    return make_obj(name, verts, faces, mat, col, None, False)


# ---------------------------------------------------------------------------
# 1. 墙面浮雕（6 个扇区）
# ---------------------------------------------------------------------------
WALL_SEGMENTS = [
    ("feat", FEATURE["lo"], FEATURE["hi"]),
] + [(z["key"].lower(), z["lo"], z["hi"]) for z in ZONES]
# 键名统一小写：Z1→z1；材质键 wall_z1 / wall_feat
for key, lo, hi in WALL_SEGMENTS:
    mat_key = f"wall_{key}"
    polar_surface(f"HALL_WallRelief_{key}", [(R_WALL, Z_WALL0), (R_WALL, Z_WALL1)], MATS[mat_key], COL_ARCH,
                  nseg=22, theta_deg0=hi, theta_deg1=lo, flip=False, uv=True)
    EXPORT_OBJS.append(bpy.data.objects[f"HALL_WallRelief_{key}"])

# 墙脚踢脚（黄铜压条 + 深色石基）
base_prof = [(R_WALL - 0.06, 0.0), (R_WALL - 0.06, 0.22), (R_WALL - 0.165, 0.26), (R_WALL - 0.165, 0.36), (R_WALL - 0.07, 0.405), (R_WALL - 0.07, Z_WALL0 + 0.01)]
ob = polar_surface("HALL_Baseboard", base_prof[::-1], MATS["base"], COL_ARCH, 144, 0, 360, flip=True)
EXPORT_OBJS.append(ob)
EXPORT_OBJS.append(torus_obj("HALL_BaseBrassLine", R_WALL - 0.165, 0.016, 0.265, MATS["brass"], COL_ARCH, seg=144, sides=6))

# 6 根壁柱
for k, (key, lo, hi) in enumerate(WALL_SEGMENTS):
    th = lo if k else 252.0
    for name, r0, r1, w, z0, z1, mat in [
        (f"HALL_Pilaster_{k}_shaft", R_WALL - 0.28, R_WALL + 0.02, 0.46, Z_WALL0, Z_WALL1, "sand_mid"),
        (f"HALL_Pilaster_{k}_base", R_WALL - 0.40, R_WALL + 0.02, 0.62, 0.26, 0.72, "sand_light"),
        (f"HALL_Pilaster_{k}_cap", R_WALL - 0.42, R_WALL + 0.02, 0.64, 5.66, Z_WALL1, "sand_light"),
        (f"HALL_Pilaster_{k}_band", R_WALL - 0.31, R_WALL + 0.02, 0.48, 4.02, 4.10, "brass"),
    ]:
        EXPORT_OBJS.append(radial_box(name, th, r0, r1, w, z0, z1, MATS[mat], COL_ARCH))
# 扇区边界角度（6 个不重复）：57.6 122.4 187.2 252 288 352.8
for k, th in enumerate([57.6, 122.4, 187.2, 252.0, 288.0, 352.8]):
    EXPORT_OBJS.append(radial_box(f"HALL_Pilaster_{k}_cap2", th, R_WALL - 0.36, R_WALL + 0.02, 0.56, Z_WALL1 - 0.06, Z_WALL1 + 0.04, MATS["sand_light"], COL_ARCH))

# 檐口齿饰（墙体顶部一排小方块，真实的浮雕阴影节奏）
DENTIL_STEP = 2.4
n_dent = int(round(360 / DENTIL_STEP))
for i in range(n_dent):
    th = i * DENTIL_STEP + 1.2
    EXPORT_OBJS.append(radial_box(f"HALL_Dentil_{i:03d}", th, R_WALL - 0.075, R_WALL + 0.005, 0.10, 5.80, 5.93, MATS["sand_light"], COL_ARCH))

# ---------------------------------------------------------------------------
# 2. 灯槽 / 檐口 / 吊顶 / 穹顶 / 筒灯
# ---------------------------------------------------------------------------
# 墙顶水平封板（灯槽底）
EXPORT_OBJS.append(annulus("HALL_CoveShelf", R_WALL - 0.02, R_WALL + 0.40, Z_WALL1, MATS["sand_dark"], COL_ARCH, 144, down=True))
# 灯槽背板
EXPORT_OBJS.append(polar_surface("HALL_CoveBack", [(R_WALL + 0.38, Z_WALL1), (R_WALL + 0.38, 6.25)], MATS["sand_dark"], COL_ARCH, 144, 0, 360, flip=True))
# 暖金发光灯带
EXPORT_OBJS.append(polar_surface("HALL_CoveLED", [(R_WALL + 0.22, 6.01), (R_WALL + 0.22, 6.235)], MATS["cove"], COL_ARCH, 144, 0, 360, flip=True))
# 檐口线脚（多层弧面）
cornice_prof = [
    (R_WALL + 0.40, 6.25),
    (R_WALL - 0.26, 6.285),
    (R_WALL - 0.285, 6.325),
    (R_WALL - 0.22, 6.37),
    (R_WALL - 0.155, 6.45),
    (R_WALL - 0.135, 6.50),
    (R_WALL - 0.15, Z_CEIL),
]
EXPORT_OBJS.append(polar_surface("HALL_Cornice", cornice_prof, MATS["ceiling"], COL_ARCH, 144, 0, 360, flip=False))
EXPORT_OBJS.append(torus_obj("HALL_CorniceBrassLip", R_WALL - 0.275, 0.022, 6.305, MATS["brass"], COL_ARCH, seg=144, sides=8))
EXPORT_OBJS.append(torus_obj("HALL_CorniceBrassLower", R_WALL - 0.16, 0.014, 6.47, MATS["brass"], COL_ARCH, seg=144, sides=6))

# 吊顶外圈（白）
EXPORT_OBJS.append(annulus("HALL_CeilOuter", CEIL_IN1, R_WALL - 0.14, Z_CEIL, MATS["ceiling"], COL_ARCH, 144, down=True))
# 星空蓝带（上凹 6cm）
EXPORT_OBJS.append(annulus("HALL_CeilNavy", CEIL_IN2, CEIL_IN1, Z_CEIL + 0.06, MATS["navy"], COL_ARCH, 144, down=True))
EXPORT_OBJS.append(polar_surface("HALL_CeilNavyLipIn", [(CEIL_IN2, Z_CEIL + 0.06), (CEIL_IN2, Z_CEIL)], MATS["navy"], COL_ARCH, 144, 0, 360, flip=True))
EXPORT_OBJS.append(polar_surface("HALL_CeilNavyLipOut", [(CEIL_IN1, Z_CEIL + 0.06), (CEIL_IN1, Z_CEIL)], MATS["navy"], COL_ARCH, 144, 0, 360, flip=False))
# 黄铜装饰环
EXPORT_OBJS.append(annulus("HALL_TrimOuter", CEIL_IN1 - 0.035, CEIL_IN1 + 0.035, Z_CEIL - 0.012, MATS["brass"], COL_ARCH, 144, down=True))
EXPORT_OBJS.append(annulus("HALL_TrimInner", CEIL_IN2 - 0.035, CEIL_IN2 + 0.035, Z_CEIL - 0.012, MATS["brass"], COL_ARCH, 144, down=True))
# 吊顶内圈（白）
EXPORT_OBJS.append(annulus("HALL_CeilInner", R_DOME, CEIL_IN2, Z_CEIL, MATS["ceiling"], COL_ARCH, 144, down=True))
EXPORT_OBJS.append(torus_obj("HALL_DomeRim", R_DOME, 0.055, Z_CEIL - 0.01, MATS["brass"], COL_ARCH, seg=120, sides=8))

# 筒灯（外圈 24 盏 + 内圈 12 盏）
for i in range(24):
    th = i * 15.0 + 7.5
    x, y = polar_xy(DOWN_R, th)
    EXPORT_OBJS.append(annulus(f"HALL_DLBezel_{i:02d}", 0.085, 0.130, Z_CEIL - 0.012, MATS["bronze"], COL_ARCH, 20, down=True, center=(x, y)))
    ob = circle_disc(f"HALL_DLDisc_{i:02d}", x, y, Z_CEIL - 0.016, 0.080, MATS["downlight"], COL_ARCH, 16, down=True)
    EXPORT_OBJS.append(ob)
for i in range(12):
    th = i * 30.0 + 15.0
    x, y = polar_xy(7.85, th)
    EXPORT_OBJS.append(annulus(f"HALL_DLBezelIn_{i:02d}", 0.060, 0.095, Z_CEIL - 0.012, MATS["bronze"], COL_ARCH, 16, down=True, center=(x, y)))
    # 内圈筒灯位置不在原点，直接平移生成
    ob = circle_disc(f"HALL_DLDiscIn_{i:02d}", x, y, Z_CEIL - 0.016, 0.056, MATS["downlight"], COL_ARCH, 14, down=True)
    EXPORT_OBJS.append(ob)

# 穹顶
EXPORT_OBJS.append(add_dome())

# ---------------------------------------------------------------------------
# 3. 地面 + 黄铜罗盘拼花
# ---------------------------------------------------------------------------
EXPORT_OBJS.append(add_disc_floor())

# 罗盘环
EXPORT_OBJS.append(annulus("HALL_RoseRingOuter", 3.42, 3.49, 0.004, MATS["brass"], COL_ARCH, 128, down=False))
EXPORT_OBJS.append(annulus("HALL_RoseRingInner", 1.00, 1.045, 0.004, MATS["brass"], COL_ARCH, 96, down=False))
polys = []
for k in range(8):
    a = k * math.pi / 4
    L = 3.28 if k % 2 == 0 else 2.05
    half = math.radians(4.6 if k % 2 == 0 else 3.6)
    rb = 0.46 if k % 2 == 0 else 0.32
    pts = [(0.0, 0.0), (rb * math.cos(a - half), rb * math.sin(a - half)), (L * math.cos(a), L * math.sin(a)),
           (rb * math.cos(a + half), rb * math.sin(a + half))]
    polys.append(pts)
# 刻度
for k in range(32):
    a = k * TAU / 32
    long = k % 4 == 0
    r0, r1 = (3.02, 3.40) if long else (3.16, 3.40)
    w = 0.028 if long else 0.016
    da = w / r1
    polys.append([(r0 * math.cos(a - da * 0.5), r0 * math.sin(a - da * 0.5)), (r1 * math.cos(a - da * 0.5), r1 * math.sin(a - da * 0.5)),
                  (r1 * math.cos(a + da * 0.5), r1 * math.sin(a + da * 0.5)), (r0 * math.cos(a + da * 0.5), r0 * math.sin(a + da * 0.5))])
EXPORT_OBJS.append(flat_polygons("HALL_CompassRose", polys, 0.005, MATS["brass"], COL_ARCH))

# ---------------------------------------------------------------------------
# 4. 立体标题（砂岩壁面上的青铜字）
# ---------------------------------------------------------------------------
# 入口主墙（θ=270）
# 入口主墙的浅浮雕题额（光面石板 + 黄铜细框），让主标题在浮雕上清晰立起来
EXPORT_OBJS.append(polar_surface("HALL_TitlePlaque", [(13.155, 2.42), (13.155, 5.12)], MATS["plaque"], COL_ARCH,
                                 nseg=20, theta_deg0=282.0, theta_deg1=258.0, flip=False))
EXPORT_OBJS.append(polar_surface("HALL_PlaqueFrameTop", [(13.132, 5.12), (13.132, 5.20)], MATS["brass"], COL_ARCH,
                                 nseg=20, theta_deg0=282.6, theta_deg1=257.4, flip=False))
EXPORT_OBJS.append(polar_surface("HALL_PlaqueFrameBot", [(13.132, 2.34), (13.132, 2.42)], MATS["brass"], COL_ARCH,
                                 nseg=20, theta_deg0=282.6, theta_deg1=257.4, flip=False))
EXPORT_OBJS.append(polar_surface("HALL_PlaqueFrameL", [(13.132, 2.34), (13.132, 5.20)], MATS["brass"], COL_ARCH,
                                 nseg=1, theta_deg0=282.6, theta_deg1=282.0, flip=False))
EXPORT_OBJS.append(polar_surface("HALL_PlaqueFrameR", [(13.132, 2.34), (13.132, 5.20)], MATS["brass"], COL_ARCH,
                                 nseg=1, theta_deg0=258.0, theta_deg1=257.4, flip=False))
# 题额内文字：字背面略嵌入石板（radius + extrude > 13.155），正面凸出，形成铜字浮雕感
texts = [
    ("HALL_Title_Main", TITLE_MAIN, 13.118),
    ("HALL_Title_Sub", TITLE_SUB, 13.134),
    ("HALL_Title_En", TITLE_EN, 13.148),
]
for name, (txt, fnt, size, z, ext, off, track, maxw), rad in texts:
    ob = make_text_arc(name, txt, fnt, size, ext, MATS["title"], COL_ARCH, 270.0, rad, z,
                       offset=off, tracking=track, max_width=maxw)
    EXPORT_OBJS.append(ob)

for zn in ZONES:
    c = (zn["lo"] + zn["hi"]) / 2.0
    for suffix, (txt, fnt, size, z, ext, off) in (
        ("Tag", (zn["name"], "STZHONGS.TTF", 0.30, 5.36, 0.020, 0.003)),
        ("Main", (zn["sub"], "STXINGKA.TTF", 0.58, 4.70, 0.052, 0.007)),
        ("Era", (zn["era"], "STZHONGS.TTF", 0.22, 4.20, 0.014, 0.002)),
    ):
        ob = make_text_arc(f"HALL_ZoneTitle_{zn['key']}_{suffix}", txt, fnt, size, ext, MATS["title"], COL_ARCH, c, 13.150, z,
                           offset=off, tracking=0.09)
        EXPORT_OBJS.append(ob)

# ---------------------------------------------------------------------------
# 4c. 墙面灯光开关（入口主墙右侧，导览屏旁；按下仅留照射浮雕与文物的射灯）
# ---------------------------------------------------------------------------
# 铜质底板：嵌入浮雕墙面，正面朝向厅心
EXPORT_OBJS.append(radial_box("HALL_LightSwitchPlate", SWITCH_THETA, 13.085, 13.205, 0.60, 1.05, 1.80,
                              MATS["switch_plate"], COL_ARCH))
# 黄铜边框（上 / 下 / 左 / 右）
sw_half = math.degrees(0.305 / 13.075)
for name, th, w, z0, z1 in (
    ("HALL_LightSwitchFrameT", SWITCH_THETA, 0.64, 1.775, 1.815),
    ("HALL_LightSwitchFrameB", SWITCH_THETA, 0.64, 1.035, 1.075),
    ("HALL_LightSwitchFrameL", SWITCH_THETA - sw_half, 0.032, 1.035, 1.815),
    ("HALL_LightSwitchFrameR", SWITCH_THETA + sw_half, 0.032, 1.035, 1.815),
):
    EXPORT_OBJS.append(radial_box(name, th, 13.060, 13.090, w, z0, z1, MATS["brass"], COL_ARCH))
# 背光铭牌（弧面贴合，u 沿观众从左到右）
sw_lab_half = math.degrees(0.23 / 13.085)
EXPORT_OBJS.append(polar_surface(
    "HALL_LightSwitchLabel", [(13.078, 1.52), (13.078, 1.75)], MATS["switch_label"], COL_ARCH,
    nseg=8, theta_deg0=SWITCH_THETA + sw_lab_half, theta_deg1=SWITCH_THETA - sw_lab_half, flip=False, uv=True))
# 按键底座（深色金属凹槽）与翘板按键 + 状态指示灯
EXPORT_OBJS.append(radial_box("HALL_LightSwitchBezel", SWITCH_THETA, 13.068, 13.090, 0.23, 1.09, 1.44,
                              MATS["kioskframe"], COL_ARCH))
EXPORT_OBJS.append(radial_box("HALL_LightSwitchButton", SWITCH_THETA, 13.020, 13.092, 0.17, 1.12, 1.41,
                              MATS["switch_button"], COL_ARCH))
# 指示灯：小方形灯点（与按键同材质，作为一个网格导出）
sw_th = SWITCH_THETA * D2R
_ur = Vector((math.cos(sw_th), math.sin(sw_th), 0.0))
_ut = Vector((-math.sin(sw_th), math.cos(sw_th), 0.0))
led_pts = [Vector((0, 0, z)) + _ur * 13.072 + _ut * s for s, z in ((-0.018, 1.447), (0.018, 1.447), (0.018, 1.483), (-0.018, 1.483))]
EXPORT_OBJS.append(make_obj("HALL_LightSwitchLED", [tuple(p) for p in led_pts], [(3, 2, 1, 0)],
                            MATS["switch_button"], COL_ARCH, None, False))
SWITCH_TEXTURE = "switch_label.png"
sw_x, sw_y = polar_xy(SWITCH_R, SWITCH_THETA)
LIGHT_SWITCH_LAYOUT = {
    "theta_deg": SWITCH_THETA, "radius": SWITCH_R, "z": SWITCH_Z,
    "center_three": three_coords(sw_x, sw_y, SWITCH_Z),
    "material": "MAT_Hall_SwitchButton",
    "note": "入口主墙右侧（导览屏旁）的墙面灯光开关：按下仅保留照射浮雕墙与文物的展陈射灯，再次按下恢复常规照明",
}

# ---------------------------------------------------------------------------
# 4b. 各篇章半透明浮空背景面板（悬于篇章标题下方、弧墙前方，展绳外侧）
# ---------------------------------------------------------------------------
PANEL_LAYOUT = []
for zn in ZONES:
    key = zn["key"].lower()
    c = (zn["lo"] + zn["hi"]) / 2.0
    th = c * D2R
    ur = Vector((math.cos(th), math.sin(th), 0.0))
    ut = Vector((-math.sin(th), math.cos(th), 0.0))   # 观众面向弧墙时的左手方向
    pc = ur * R_PANEL + Vector((0.0, 0.0, PANEL_Z))
    hw, hh = PANEL_W / 2.0, PANEL_H / 2.0
    bl = pc + ut * hw + Vector((0.0, 0.0, -hh))
    br = pc - ut * hw + Vector((0.0, 0.0, -hh))
    tr = pc - ut * hw + Vector((0.0, 0.0, hh))
    tl = pc + ut * hw + Vector((0.0, 0.0, hh))
    EXPORT_OBJS.append(make_obj(
        f"HALL_Panel_{zn['key']}", [tuple(bl), tuple(br), tuple(tr), tuple(tl)], [(0, 1, 2, 3)],
        MATS[f"panel_{key}"], COL_ARCH,
        [[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]], False))
    PANEL_LAYOUT.append({
        "zone": zn["key"], "texture": f"panel_{key}.png", "theta_deg": round(c % 360.0, 2),
        "radius": R_PANEL, "z_center": PANEL_Z, "width": PANEL_W, "height": PANEL_H,
        "center_three": three_coords(*pc),
    })

# ---------------------------------------------------------------------------
# 5. 石质展台（10 个）
# ---------------------------------------------------------------------------
PED_PROFILE = [
    (0.0, 0.0), (0.62, 0.0), (0.62, 0.075), (0.57, 0.10), (0.50, 0.79),
    (0.585, 0.82), (0.585, 0.885), (0.55, 0.90), (0.0, 0.90),
]
PED_LAYOUT = []
slot_index = 0
for zn in ZONES:
    for sl in zn["slots"]:
        x, y = polar_xy(PED_R, sl["theta"])
        col = COL_PED
        lathe_obj(f"PED_{sl['slot']}_body", PED_PROFILE, MATS["pedestal"], col, nseg=36, center=(x, y, 0.0))
        EXPORT_OBJS.append(bpy.data.objects[f"PED_{sl['slot']}_body"])
        EXPORT_OBJS.append(torus_obj(f"PED_{sl['slot']}_ring", 0.592, 0.012, 0.845, MATS["brass"], col, seg=40, sides=8, center=(x, y)))
        # 朝向展厅中心的铜质说明牌
        EXPORT_OBJS.append(radial_box(f"PED_{sl['slot']}_plaque", sl["theta"], PED_R - 0.508, PED_R - 0.492, 0.26, 0.50, 0.61, MATS["bronze"], col))
        # 台面内嵌圆盘（略高 1mm 的浅色石面）
        EXPORT_OBJS.append(circle_disc(f"PED_{sl['slot']}_top", x, y, PED_TOP + 0.001, 0.50, MATS["pedestal_top"], col, 36, down=False))
        PED_LAYOUT.append({
            "slot": sl["slot"], "zone": zn["key"], "theta_deg": sl["theta"], "radius": PED_R,
            "relic": sl["relic"], "code": sl["code"],
            "position_three": three_coords(x, y, PED_TOP), "blender_xy": [round(x, 4), round(y, 4)],
        })
        slot_index += 1

# ---------------------------------------------------------------------------
# 6. 黄铜立柱围栏 + 垂绳（环绕 324° 故事墙，入口主墙留空）
# ---------------------------------------------------------------------------
post_profile = [
    (0.0, 0.0), (0.155, 0.0), (0.155, 0.026), (0.062, 0.045), (0.045, 0.07),
    (0.036, 0.50), (0.046, 0.53), (0.036, 0.56), (0.036, 0.80), (0.052, 0.84),
    (0.068, 0.875), (0.052, 0.915), (0.0, 0.93),
]
post_angles = [290.0 + i * 10.0 for i in range(33)]  # 290° → 610°(=250°)
post_pts = []
for i, th in enumerate(post_angles):
    x, y = polar_xy(R_POST, th)
    post_pts.append((x, y))
    EXPORT_OBJS.append(lathe_obj(f"HALL_Post_{i:02d}", post_profile, MATS["brass"], COL_ARCH, nseg=16, center=(x, y, 0.0)))
for i in range(len(post_angles) - 1):
    a_th, b_th = post_angles[i], post_angles[i + 1]
    pts = []
    anchors = []
    for k in range(4):
        ah = a_th + k * 0.35
        anchors.append((polar_xy(R_POST, ah), 0.858))
    pts_a = (Vector((post_pts[i][0], post_pts[i][1], 0.858)))
    pts_b = (Vector((post_pts[i + 1][0], post_pts[i + 1][1], 0.858)))
    rope_pts = []
    n = 9
    for k in range(n + 1):
        t = k / n
        p = pts_a.lerp(pts_b, t)
        p.z -= 0.17 * (1.0 - (2 * t - 1) ** 2)
        rope_pts.append(tuple(p))
    EXPORT_OBJS.append(tube_obj(f"HALL_Rope_{i:02d}", rope_pts, 0.022, MATS["rope"], COL_ARCH, sides=6))

# ---------------------------------------------------------------------------
# 7. 导览屏（规整造型：椭圆砂岩基座 + 黄铜压边 + 收颈立柱 + 倾斜屏体）
# ---------------------------------------------------------------------------
K_TILT = 22.0 * D2R
N = Vector((0.0, math.cos(K_TILT), math.sin(K_TILT)))     # 屏面法线（朝向展厅内部并上仰）
R = Vector((-1.0, 0.0, 0.0))                              # 观众视角的右
U = N.cross(R).normalized()                               # 屏面向上（后仰）
C = Vector((KIOSK[0], KIOSK[1] + 0.16, 1.34))             # 屏心
HW, HH = 0.75, 0.42
corners = [C - R * HW - U * HH, C + R * HW - U * HH, C + R * HW + U * HH, C - R * HW + U * HH]  # bl, br, tr, tl
# 屏面（16:9）
EXPORT_OBJS.append(make_obj("HALL_KioskScreen", [tuple(p) for p in corners], [(0, 1, 2, 3)], MATS["screen"], COL_ARCH,
                            [[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]], False))

# 屏体：深色金属外框 + 背壳（一体式薄壳，避免与岩石穿插）
def _kiosk_quad(hw, hh, off):
    c = C + N * off
    return [c - R * hw - U * hh, c + R * hw - U * hh, c + R * hw + U * hh, c - R * hw + U * hh]

rim = _kiosk_quad(HW + 0.05, HH + 0.05, -0.004)
back = _kiosk_quad(HW + 0.05, HH + 0.05, -0.064)
kverts = [tuple(p) for p in rim] + [tuple(p) for p in corners] + [tuple(p) for p in back]
kfaces = [
    (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),       # 正面窄边框
    (8, 9, 1, 0), (9, 10, 2, 1), (10, 11, 3, 2), (11, 8, 0, 3),   # 侧壁
    (8, 11, 10, 9),                                                # 背面
]
EXPORT_OBJS.append(make_obj("HALL_KioskFrame", kverts, kfaces, MATS["kioskframe"], COL_ARCH, None, False))

# 椭圆石质基座（与展台同族砂岩）+ 黄铜压边环
KY = KIOSK[1] + 0.05
plinth_prof = [(0.0, 0.0), (0.98, 0.0), (0.98, 0.05), (0.93, 0.08), (0.86, 0.43), (0.90, 0.47),
               (0.90, 0.51), (0.84, 0.56), (0.0, 0.56)]
EXPORT_OBJS.append(lathe_obj("HALL_KioskPlinth", plinth_prof, MATS["pedestal"], COL_ARCH, nseg=56,
                             center=(KIOSK[0], KY, 0.0), scale_xy=(1.14, 0.50)))
EXPORT_OBJS.append(torus_obj("HALL_KioskPlinthBrass", 0.90, 0.014, 0.49, MATS["brass"], COL_ARCH, seg=72, sides=8,
                             center=(KIOSK[0], KY), scale_xy=(1.14, 0.50)))

# 收颈立柱（深色金属，承接屏体与基座）
def _kbox(z0, z1, x_half, y0, y1):
    return [
        (KIOSK[0] - x_half, y0, z0), (KIOSK[0] + x_half, y0, z0), (KIOSK[0] + x_half, y1, z0), (KIOSK[0] - x_half, y1, z0),
        (KIOSK[0] - x_half * 0.85, y0 + 0.02, z1), (KIOSK[0] + x_half * 0.85, y0 + 0.02, z1),
        (KIOSK[0] + x_half * 0.85, y1 - 0.02, z1), (KIOSK[0] - x_half * 0.85, y1 - 0.02, z1),
    ]

neck_v = _kbox(0.54, 1.10, 0.30, KIOSK[1] - 0.05, KIOSK[1] + 0.13)
neck_v[4:8] = [(KIOSK[0] - 0.25, KIOSK[1] + 0.13 - 0.02, 1.10), (KIOSK[0] + 0.25, KIOSK[1] + 0.13 - 0.02, 1.10),
               (KIOSK[0] + 0.25, KIOSK[1] + 0.31 - 0.02, 1.10), (KIOSK[0] - 0.25, KIOSK[1] + 0.31 - 0.02, 1.10)]
neck_f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
EXPORT_OBJS.append(make_obj("HALL_KioskNeck", neck_v, neck_f, MATS["kioskframe"], COL_ARCH, None, False))

# ---------------------------------------------------------------------------
# 8. 导出 GLB：按材质合并
# ---------------------------------------------------------------------------
def mesh_tris(o):
    return sum(max(1, len(p.vertices) - 2) for p in o.data.polygons)


def join_copies(objs, name, target_col):
    dups = []
    for o in objs:
        d = o.copy()
        d.data = o.data.copy()
        target_col.objects.link(d)
        d.parent = None
        d.matrix_world = o.matrix_world.copy()
        d.hide_viewport = False
        d.hide_set(False)
        d.hide_render = False
        dups.append(d)
    bpy.ops.object.select_all(action="DESELECT")
    for d in dups:
        d.select_set(True)
    bpy.context.view_layer.objects.active = dups[0]
    bpy.ops.object.join()
    res = bpy.context.view_layer.objects.active
    res.name = name
    res.data.name = name
    for o in list(target_col.objects):
        if o is not res:
            o.select_set(False)
    res.select_set(True)
    bpy.context.view_layer.objects.active = res
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    # 标题字形网格抽稀（保留可读轮廓，显著降低 Web 面数）
    if "TitleBronze" in name and res.type == "MESH":
        dec = res.modifiers.new("Decimate", "DECIMATE")
        dec.decimate_type = "COLLAPSE"
        dec.ratio = 0.42
        dec.use_collapse_triangulate = True
        try:
            bpy.ops.object.modifier_apply(modifier=dec.name)
        except Exception as exc:  # noqa: BLE001
            print("[hall] decimate failed", exc)
    return res


bpy.context.view_layer.update()
groups = defaultdict(list)
for o in EXPORT_OBJS:
    if o.name not in bpy.data.objects:
        continue
    matname = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else "none"
    groups[matname].append(o)

joined = []
for idx, (matname, objs) in enumerate(sorted(groups.items(), key=lambda kv: -sum(mesh_tris(o) for o in kv[1]))):
    label = matname.replace("MAT_Hall_", "").replace("MAT_", "")
    res = join_copies(objs, f"HALL_{idx:02d}_{label}", COL_EXPORT)
    joined.append(res)

tri_total = sum(mesh_tris(o) for o in joined)
export_glb(OUT_GLB, joined)
glb_bytes = OUT_GLB.stat().st_size if OUT_GLB.exists() else 0
print(f"[hall] exported {OUT_GLB.name}: {len(joined)} meshes, {tri_total} tris, {glb_bytes/1024/1024:.2f} MB")
mats_in_glb = sorted({m for m in groups})

# 清理导出临时对象
for o in list(COL_EXPORT.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.data.collections.remove(COL_EXPORT)

# ---------------------------------------------------------------------------
# 9. 布局 JSON
# ---------------------------------------------------------------------------
zones_out = []
for zn in ZONES:
    zones_out.append({
        "key": zn["key"], "name": zn["name"], "title": zn["sub"], "era": zn["era"], "theme": zn["theme"],
        "theta_range_deg": [round(zn["lo"] % 360.0, 2), round(zn["hi"] % 360.0, 2)],
        "theta_range_raw": [zn["lo"], zn["hi"]],
        "center_deg": round(((zn["lo"] + zn["hi"]) / 2.0) % 360.0, 2),
        "guide_text": zn["guide_text"],
        "slots": [p["slot"] for p in PED_LAYOUT if p["zone"] == zn["key"]],
    })
layout = {
    "name": "港通天下 · 海洋文明叙事展厅",
    "coordinate_note": "three.js 坐标 = (x, z, -y)（Blender Z-up → glTF Y-up）",
    "radius": R_WALL, "wall_height": Z_WALL1, "ceiling_height": Z_CEIL, "dome_apex_y": round(Z_CEIL + H_DOME, 3),
    "spawn_three": three_coords(*SPAWN), "spawn_blender": list(SPAWN),
    "kiosk_three": [round(KIOSK[0], 4), 1.34, round(-(KIOSK[1] + 0.16), 4)],
    "feature_wall": {"theta_range_deg": [252.0, 288.0], "center_deg": 270.0, "title": "港通天下", "subtitle": "中国港口历史陈列"},
    "visit_route": "入口（θ=270°）→ 右转沿 θ 递增方向：序厅(Z1) → 第一篇章(Z2) → 第二篇章(Z3) → 第三篇章(Z4) → 终章(Z5)",
    "zones": zones_out,
    "panels": PANEL_LAYOUT,
    "pedestals": PED_LAYOUT,
    "light_switch": LIGHT_SWITCH_LAYOUT,
    "assets": {
        "glb": str(OUT_GLB.relative_to(ROOT)).replace("\\", "/"),
        "glb_bytes": glb_bytes, "tris": tri_total, "meshes": len(joined), "materials": mats_in_glb,
    },
}
OUT_LAYOUT.parent.mkdir(parents=True, exist_ok=True)
OUT_LAYOUT.write_text(json.dumps(layout, ensure_ascii=False, indent=2), encoding="utf-8")
print("[hall] layout ->", OUT_LAYOUT.relative_to(ROOT))

# ---------------------------------------------------------------------------
# 10. 预览灯光 / 相机 / 渲染
# ---------------------------------------------------------------------------
scene.render.engine = "CYCLES"
world = bpy.data.worlds.new("WORLD_Hall") if not bpy.data.worlds else bpy.data.worlds[0]
world.use_nodes = True
scene.world = world
wn = world.node_tree.nodes
wn.clear()
out_n = wn.new("ShaderNodeOutputWorld")
bg = wn.new("ShaderNodeBackground")
bg.inputs["Color"].default_value = (0.006, 0.010, 0.022, 1.0)
bg.inputs["Strength"].default_value = 0.55
world.node_tree.links.new(bg.outputs["Background"], out_n.inputs["Surface"])

# 灯槽暖光洗墙（8 组面光）：偏暖白，避免整墙发橙
for i in range(8):
    th = i * 45.0 + 22.5
    lx, ly = polar_xy(11.7, th)
    tx, ty = polar_xy(R_WALL + 0.1, th)
    add_area_light(f"LGT_Wash_{i}", (lx, ly, 6.12), (tx, ty, 3.0), 430.0, (1.0, 0.83, 0.62), 2.0, COL_LIGHT)
# 顶部环境暖白光
add_area_light("LGT_Top_Center", (0.0, 0.0, 6.35), (0.0, 0.0, 0.0), 520.0, (1.0, 0.93, 0.82), 6.5, COL_LIGHT)
# 吊顶 / 穹顶向上补光（抬亮白色顶面）
for i, (lx, ly, lz) in enumerate([(0.0, 0.0, 3.4), (6.0, 3.0, 3.8), (-6.0, 3.0, 3.8), (0.0, -6.5, 3.8)]):
    add_area_light(f"LGT_CeilingUp_{i}", (lx, ly, lz), (lx, ly, 7.2), 170.0, (1.0, 0.92, 0.80), 4.0, COL_LIGHT)
# 展台重点光
for p in PED_LAYOUT:
    x, y = p["blender_xy"]
    add_spot_light(f"LGT_Spot_{p['slot']}", (x, y, 6.45), (x, y, PED_TOP + 0.15), 430.0, (1.0, 0.90, 0.74), 44.0, 0.55, COL_LIGHT)
# 穹顶冷蓝补光
add_point_light("LGT_DomeBlue", (0.0, 0.0, 7.6), 130.0, (0.30, 0.48, 1.0), 2.5, COL_LIGHT)
# 入口 / 导览屏补光
add_point_light("LGT_KioskFill", (KIOSK[0], KIOSK[1] + 1.6, 2.0), 65.0, (1.0, 0.84, 0.66), 0.8, COL_LIGHT)

cam_overview = add_camera("CAM_Overview", (0.0, -8.2, 1.72), (0.0, 6.0, 3.35), 14.5, scene, COL_CAM)
cam_entrance = add_camera("CAM_Entrance", (0.0, -4.4, 1.70), (0.0, -13.2, 3.20), 18.5, scene, COL_CAM)
cam_relief = add_camera("CAM_ReliefDetail", (2.7, 7.2, 1.75), (-0.6, 13.2, 3.05), 30.0, scene, COL_CAM)
cam_switch = add_camera("CAM_LightSwitch", (0.55, -9.55, 1.58), (sw_x, sw_y, SWITCH_Z - 0.02), 42.0, scene, COL_CAM)
scene.camera = cam_overview

# 保存工程（含预览灯相机与可编辑对象）
OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND), copy=False)
print("[hall] saved blend:", OUT_BLEND.relative_to(ROOT))

OUT_REVIEW.mkdir(parents=True, exist_ok=True)
if not NO_RENDER:
    if QUICK:
        setup_cycles(scene, 960, 540, samples=24, exposure=0.45)
        scene.camera = cam_overview
        render_still(scene, OUT_REVIEW / "00_overview_quick.png")
        scene.camera = cam_entrance
        render_still(scene, OUT_REVIEW / "01_entrance_quick.png")
        scene.camera = cam_relief
        render_still(scene, OUT_REVIEW / "02_relief_quick.png")
        scene.camera = cam_switch
        render_still(scene, OUT_REVIEW / "04_light_switch_quick.png")
    else:
        setup_cycles(scene, 1600, 900, samples=56, exposure=0.45)
        scene.camera = cam_overview
        render_still(scene, OUT_REVIEW / "00_overview.png")
        scene.camera = cam_entrance
        render_still(scene, OUT_REVIEW / "01_entrance_title.png")
        setup_cycles(scene, 1280, 720, samples=48, exposure=0.45)
        scene.camera = cam_relief
        render_still(scene, OUT_REVIEW / "02_relief_detail.png")
        scene.camera = cam_switch
        render_still(scene, OUT_REVIEW / "04_light_switch.png")
print("[hall] DONE")
