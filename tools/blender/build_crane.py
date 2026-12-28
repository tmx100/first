# -*- coding: utf-8 -*-
"""1958 岸桥（世界第一台岸边集装箱装卸岸桥，MOD01）Blender 建模、GLB 导出、预览与三视图线稿。

形制（参照宁波中国港口博物馆藏实物照片）：
    蓝色 A 型门式钢架（四条箱形支腿 + 前后门梁 + 同侧联杆与 X 斜撑 + 塔顶）；
    门架顶部架设陆侧白色机房（蓝字 CHINA PORT MUSEUM 与馆徽）与塔顶滑轮组；
    箱形桁架臂架自铰点向海侧前伸 54 m，由塔顶拉杆 / 背拉杆悬吊，两侧附走道栏杆；
    黄色小车悬于臂架之下，经四根钢丝绳吊挂黄色吊具；另有司机室、后支腿外侧爬梯与休息平台；
    底部为四条大车台车（8 轮/台车），落在 10.5 m 轨距的双轨基座上。

尺寸（实物米）：总高 40.0，大车轨距 10.5，海侧臂展 54.0（铰点至臂尖），陆侧后伸 9.0，
门架轮距 11.4；展示模型按 1:40 缩放（高约 1.00 m）。

运行：
    前置：backend/.venv/Scripts/python.exe tools/blender/make_crane_textures.py
    无头：blender -b --python tools/blender/build_crane.py -- [--quick] [--skip-hero] [--skip-detail] [--skip-line] [--skip-export]

产出：
    assets/blender/artifacts/MOD01_CONTAINER_CRANE.blend
    assets/exports/MOD01_CONTAINER_CRANE.glb
    assets/review/artifacts/MOD01_CONTAINER_CRANE_whole.png   主预览（Cycles）
    assets/review/crane/crane_detail.png                       机房馆名与门架特写
    assets/review/crane/line_front.png / line_side.png / line_top.png   正/侧/俯三视正交线稿（Freestyle）
    assets/tmp/crane_stats.json                                统计与实测尺寸
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

if "__file__" in globals():
    ROOT = Path(__file__).resolve().parents[2]
else:  # pragma: no cover
    ROOT = Path(os.environ.get("CRANE_ROOT", ".")).resolve()
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bl_common import add_area_light, ensure_collection, export_glb, look_at, render_still, setup_cycles  # noqa: E402
import crane_spec as S  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
QUICK = "--quick" in ARGS or os.environ.get("CRANE_QUICK") == "1"
SKIP_HERO = "--skip-hero" in ARGS
SKIP_DETAIL = "--skip-detail" in ARGS
SKIP_LINE = "--skip-line" in ARGS
SKIP_EXPORT = "--skip-export" in ARGS

CODE = "MOD01_CONTAINER_CRANE"
OUT_BLEND = ROOT / "assets" / "blender" / "artifacts" / f"{CODE}.blend"
OUT_GLB = ROOT / "assets" / "exports" / f"{CODE}.glb"
TEX_DIR = ROOT / "assets" / "textures" / "crane"
REVIEW_DIR = ROOT / "assets" / "review" / "crane"
HERO_PNG = ROOT / "assets" / "review" / "artifacts" / f"{CODE}_whole.png"
DETAIL_PNG = REVIEW_DIR / "crane_detail.png"
LINE_FRONT = REVIEW_DIR / "line_front.png"
LINE_SIDE = REVIEW_DIR / "line_side.png"
LINE_TOP = REVIEW_DIR / "line_top.png"
OUT_STATS = ROOT / "assets" / "tmp" / "crane_stats.json"

TILE = 5.0  # 漆面贴图平铺尺度（实物米 / 1 个 UV 周期）

for _f in (
    "crane_paint_blue_basecolor.jpg", "crane_paint_blue_normal.jpg", "crane_paint_blue_metalrough.png",
    "crane_paint_yellow_basecolor.jpg", "crane_paint_yellow_normal.jpg", "crane_paint_yellow_metalrough.png",
    "crane_paint_white_basecolor.jpg", "crane_paint_white_normal.jpg", "crane_paint_white_metalrough.png",
    "crane_house_side.png",
):
    if not (TEX_DIR / _f).exists():
        raise FileNotFoundError(f"缺少贴图 {TEX_DIR / _f}，请先运行 tools/blender/make_crane_textures.py")

# 材质槽索引
MAT_BLUE, MAT_YELLOW, MAT_WHITE, MAT_HOUSE, MAT_DARK, MAT_GLASS, MAT_BASE = range(7)

# --------------------------------------------------------------------------
# 0. 场景清理
# --------------------------------------------------------------------------
scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
for col in list(bpy.data.collections):
    bpy.data.collections.remove(col)
for blk in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras, bpy.data.worlds, bpy.data.curves, bpy.data.images):
    for item in list(blk):
        try:
            blk.remove(item)
        except Exception:
            pass

scene.name = "Relic_MOD01_ContainerCrane"
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1.0

col_art = ensure_collection("ARTIFACT")
col_studio = ensure_collection("STUDIO_Preview")


# --------------------------------------------------------------------------
# 1. 材质
# --------------------------------------------------------------------------
def _load_image(path: Path, name: str, colorspace: str):
    img = bpy.data.images.load(str(path), check_existing=False)
    img.name = name
    img.colorspace_settings.name = colorspace
    img.pack()
    return img


def make_paint_material(name: str, prefix: str, normal_strength: float = 0.9) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tc = nt.nodes.new("ShaderNodeTexImage")
    tc.image = _load_image(TEX_DIR / f"{prefix}_basecolor.jpg", f"TEX_{prefix}_Base", "sRGB")
    tc.location = (-620, 300)
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = _load_image(TEX_DIR / f"{prefix}_normal.jpg", f"TEX_{prefix}_Normal", "Non-Color")
    tn.location = (-620, 20)
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = normal_strength
    nmap.location = (-260, 20)
    nt.links.new(tn.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    tm = nt.nodes.new("ShaderNodeTexImage")
    tm.image = _load_image(TEX_DIR / f"{prefix}_metalrough.png", f"TEX_{prefix}_MR", "Non-Color")
    tm.location = (-620, -280)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.mode = "RGB"
    sep.location = (-260, -280)
    nt.links.new(tm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    return mat


def make_house_material() -> bpy.types.Material:
    mat = bpy.data.materials.new("MAT_Crane_HouseSide")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 0.44
    bsdf.inputs["Metallic"].default_value = 0.0
    tc = nt.nodes.new("ShaderNodeTexImage")
    tc.image = _load_image(TEX_DIR / "crane_house_side.png", "TEX_HouseSide", "sRGB")
    tc.location = (-420, 200)
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def make_plain_material(name: str, base, metallic: float, roughness: float) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*base, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


MATERIALS = [
    make_paint_material("MAT_Crane_PaintBlue", "crane_paint_blue", 0.9),
    make_paint_material("MAT_Crane_PaintYellow", "crane_paint_yellow", 0.85),
    make_paint_material("MAT_Crane_PaintWhite", "crane_paint_white", 0.75),
    make_house_material(),
    make_plain_material("MAT_Crane_DarkSteel", (0.045, 0.050, 0.056), 0.85, 0.40),
    make_plain_material("MAT_Crane_Glass", (0.012, 0.030, 0.050), 0.55, 0.08),
    make_plain_material("MAT_Crane_Base", (0.050, 0.056, 0.064), 0.20, 0.62),
]


# --------------------------------------------------------------------------
# 2. 几何构建器（全部在“实物米”坐标下构建，最后统一缩放 1:40）
# --------------------------------------------------------------------------
class Builder:
    def __init__(self) -> None:
        self.v: list[tuple[float, float, float]] = []
        self.f: list[tuple[int, ...]] = []
        self.fm: list[int] = []
        self.fuv: list[list[tuple[float, float]]] = []

    @staticmethod
    def _normal(pts) -> np.ndarray:
        a = np.asarray(pts, dtype=np.float64)
        n = np.zeros(3)
        for i in range(len(a)):
            p, q = a[i], a[(i + 1) % len(a)]
            n[0] += (p[1] - q[1]) * (p[2] + q[2])
            n[1] += (p[2] - q[2]) * (p[0] + q[0])
            n[2] += (p[0] - q[0]) * (p[1] + q[1])
        ln = float(np.linalg.norm(n))
        return n / ln if ln > 1e-12 else np.array([0.0, 0.0, 1.0])

    @staticmethod
    def _auto_uv(pts, n) -> list[tuple[float, float]]:
        ax = abs(n)
        if ax[0] >= ax[1] and ax[0] >= ax[2]:
            return [(p[1] / TILE, p[2] / TILE) for p in pts]
        if ax[1] >= ax[2]:
            return [(p[0] / TILE, p[2] / TILE) for p in pts]
        return [(p[0] / TILE, p[1] / TILE) for p in pts]

    def poly(self, pts, mat: int, ref=None, uvs=None) -> None:
        n = self._normal(pts)
        if ref is not None:
            c = np.mean(np.asarray(pts, dtype=np.float64), axis=0)
            if float(np.dot(n, c - np.asarray(ref, dtype=np.float64))) < 0.0:
                pts = list(pts)[::-1]
                if uvs is not None:
                    uvs = list(uvs)[::-1]
                n = -n
        base = len(self.v)
        for p in pts:
            self.v.append((float(p[0]), float(p[1]), float(p[2])))
        self.f.append(tuple(range(base, base + len(pts))))
        self.fm.append(mat)
        self.fuv.append(list(uvs) if uvs is not None else self._auto_uv(pts, n))

    def hexa(self, c8, mat: int) -> None:
        c8 = [np.asarray(p, dtype=np.float64) for p in c8]
        center = np.mean(np.stack(c8), axis=0)
        for idx in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            self.poly([c8[i] for i in idx], mat, ref=center)

    def box(self, x0, x1, y0, y1, z0, z1, mat: int) -> None:
        if x1 < x0: x0, x1 = x1, x0
        if y1 < y0: y0, y1 = y1, y0
        if z1 < z0: z0, z1 = z1, z0
        self.hexa(
            [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
            mat,
        )

    def beam3(self, p0, p1, w: float, d: float, mat: int, hint=(0.0, 0.0, 1.0), taper=None) -> None:
        """p0→p1 的矩形截面杆件：w 沿 hint 方向（投影），d 沿 axis×side；taper=(w1,d1) 用于变截面。"""
        p0 = np.asarray(p0, dtype=np.float64)
        p1 = np.asarray(p1, dtype=np.float64)
        axis = p1 - p0
        L = float(np.linalg.norm(axis))
        if L < 1e-6:
            return
        axis /= L
        hint = np.asarray(hint, dtype=np.float64)
        side = hint - axis * float(np.dot(hint, axis))
        if float(np.linalg.norm(side)) < 1e-4:
            alt = np.array([1.0, 0.0, 0.0]) if abs(axis[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
            side = alt - axis * float(np.dot(alt, axis))
        side /= float(np.linalg.norm(side))
        up2 = np.cross(axis, side)
        w1, d1 = (w, d) if taper is None else taper
        c8 = []
        for (t, ww, dd) in ((0.0, w, d), (1.0, w1, d1)):
            base = p0 + axis * (L * t)
            c8 += [
                base - side * (ww / 2) - up2 * (dd / 2),
                base + side * (ww / 2) - up2 * (dd / 2),
                base + side * (ww / 2) + up2 * (dd / 2),
                base - side * (ww / 2) + up2 * (dd / 2),
            ]
        self.hexa(c8, mat)

    def rod(self, p0, p1, r: float, mat: int, sides: int = 6) -> None:
        p0 = np.asarray(p0, dtype=np.float64)
        p1 = np.asarray(p1, dtype=np.float64)
        axis = p1 - p0
        L = float(np.linalg.norm(axis))
        if L < 1e-6:
            return
        axis /= L
        ref = np.array([0.0, 0.0, 1.0]) if abs(axis[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
        u = np.cross(axis, ref)
        u /= float(np.linalg.norm(u))
        v = np.cross(axis, u)
        ring0, ring1 = [], []
        for i in range(sides):
            a = 2.0 * math.pi * i / sides
            off = (math.cos(a) * u + math.sin(a) * v) * r
            ring0.append(p0 + off)
            ring1.append(p1 + off)
        mid = (p0 + p1) / 2.0
        for i in range(sides):
            j = (i + 1) % sides
            self.poly([ring0[i], ring0[j], ring1[j], ring1[i]], mat, ref=mid)
        self.poly(ring0, mat, ref=mid)
        self.poly(ring1, mat, ref=mid)

    def cyl_y(self, cx: float, cz: float, y0: float, y1: float, r: float, mat: int, sides: int = 14) -> None:
        if y1 < y0:
            y0, y1 = y1, y0
        center = np.array([cx, (y0 + y1) / 2.0, cz])
        ring0, ring1 = [], []
        for i in range(sides):
            a = 2.0 * math.pi * i / sides
            px, pz = cx + math.cos(a) * r, cz + math.sin(a) * r
            ring0.append((px, y0, pz))
            ring1.append((px, y1, pz))
        for i in range(sides):
            j = (i + 1) % sides
            self.poly([ring0[i], ring0[j], ring1[j], ring1[i]], mat, ref=center)
        self.poly(ring0, mat, ref=center)
        self.poly(ring1, mat, ref=center)

    # ---- 机房（长侧面贴馆名，其余为白漆）----
    def house_walls(self, x0, x1, y0, y1, z0, z1) -> None:
        # -Y 面
        self.poly(
            [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], MAT_HOUSE,
            uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
        )
        # +Y 面（从 +Y 看，x1 在左）
        self.poly(
            [(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)], MAT_HOUSE,
            uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
        )
        center = ((x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0)
        # 两端与顶底
        self.poly([(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], MAT_WHITE, ref=center)
        self.poly([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], MAT_WHITE, ref=center)
        self.poly([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], MAT_WHITE, ref=center)
        self.poly([(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)], MAT_WHITE, ref=center)


B = Builder()

# ---- 关键派生量 ----
LEG_Z0 = 2.52          # 支腿底端（台车上平面）


def leg_x(foot_x: float, z: float) -> float:
    top_x = math.copysign(S.APEX_X, foot_x)
    return foot_x + (top_x - foot_x) * (z - LEG_Z0) / (S.APEX_Z - LEG_Z0)


def leg_w(z: float) -> float:
    if z <= S.LEG_MID_Z:
        t = (z - LEG_Z0) / (S.LEG_MID_Z - LEG_Z0)
        return S.LEG_W0 + (S.LEG_W1 - S.LEG_W0) * 0.5 * t
    return (S.LEG_W0 + S.LEG_W1) / 2 + (S.LEG_W1 - (S.LEG_W0 + S.LEG_W1) / 2) * (z - S.LEG_MID_Z) / (S.APEX_Z - S.LEG_MID_Z)


# ==========================================================================
# 2.1 基座、枕木、轨道、大车台车
# ==========================================================================
B.box(S.SLAB_X0, S.SLAB_X1, -S.SLAB_Y, S.SLAB_Y, 0.0, S.SLAB_Z, MAT_BASE)
# 基座边缘黄色警示带
for sy in (-1, 1):
    B.box(S.SLAB_X0 + 0.5, S.SLAB_X1 - 0.5, sy * (S.SLAB_Y - 0.5) - 0.14, sy * (S.SLAB_Y - 0.5) + 0.14, S.SLAB_Z, S.SLAB_Z + 0.025, MAT_YELLOW)
for sx, xe in ((-1, S.SLAB_X0 + 0.5), (1, S.SLAB_X1 - 0.5)):
    B.box(xe - 0.14, xe + 0.14, -(S.SLAB_Y - 0.64), S.SLAB_Y - 0.64, S.SLAB_Z, S.SLAB_Z + 0.025, MAT_YELLOW)

# 枕木与轨道
SLEEP_TOP = S.SLAB_Z + S.SLEEPER_H
n_sleep = 11
for i in range(n_sleep):
    xs = S.SLAB_X0 + 1.4 + i * 2.0
    B.box(xs - 0.2, xs + 0.2, -(S.RAIL_Y + 1.35), S.RAIL_Y + 1.35, S.SLAB_Z, SLEEP_TOP, MAT_BASE)
for sy in (-1, 1):
    B.box(S.SLAB_X0 + 0.8, S.SLAB_X1 - 0.9, sy * S.RAIL_Y - S.RAIL_W / 2, sy * S.RAIL_Y + S.RAIL_W / 2, SLEEP_TOP, S.RAIL_TOP, MAT_DARK)
    B.box(S.SLAB_X0 + 0.8, S.SLAB_X1 - 0.9, sy * S.RAIL_Y - S.RAIL_W / 2 - 0.04, sy * S.RAIL_Y + S.RAIL_W / 2 + 0.04, SLEEP_TOP, SLEEP_TOP + 0.035, MAT_DARK)

wheel_z = S.RAIL_TOP + S.WHEEL_R
for fx in (S.FOOT_X, -S.FOOT_X):
    for sy in (-1, 1):
        ry = sy * S.RAIL_Y
        # 车轮与车轴
        for dx in (-1.48, -0.50, 0.50, 1.48):
            B.cyl_y(fx + dx, wheel_z, ry - 0.15, ry + 0.15, S.WHEEL_R, MAT_DARK, 16)
            # 轴箱
            B.box(fx + dx - 0.30, fx + dx + 0.30, ry - 0.34, ry + 0.34, wheel_z - 0.12, wheel_z + 0.40, MAT_BLUE)
        for dx in (-0.99, 0.99):
            B.cyl_y(fx + dx, wheel_z, ry - 0.82, ry + 0.82, 0.11, MAT_DARK, 8)
        # 均衡梁 + 侧架 + 台车枕梁
        B.box(fx - 1.95, fx + 1.95, ry - 0.26, ry + 0.26, 1.34, 1.72, MAT_BLUE)
        for dy in (-0.40, 0.40):
            B.box(fx - 2.05, fx + 2.05, ry + dy - 0.07, ry + dy + 0.07, 1.56, 2.40, MAT_BLUE)
        for dx in (-1.48, -0.50, 0.50, 1.48):
            B.box(fx + dx - 0.16, fx + dx + 0.16, ry - 0.50, ry + 0.50, 1.86, 2.24, MAT_DARK)
        B.box(fx - 0.72, fx + 0.72, ry - 0.52, ry + 0.52, 2.18, 2.42, MAT_DARK)
        # 支腿底法兰
        B.box(fx - 1.02, fx + 1.02, ry - 0.78, ry + 0.78, 2.42, LEG_Z0, MAT_DARK)

# ==========================================================================
# 2.2 A 型门架：四条支腿（变截面）+ 横向门梁 + 同侧联杆与斜撑
# ==========================================================================
for sx in (1, -1):
    for sy in (-1, 1):
        y = sy * S.LEG_Y
        foot_x = sx * S.FOOT_X
        top_x = sx * S.APEX_X
        mid_x = leg_x(foot_x, S.LEG_MID_Z)
        mid_w = (S.LEG_W0 + S.LEG_W1) / 2.0
        mid_d = (S.LEG_D0 + S.LEG_D1) / 2.0
        B.beam3((foot_x, y, LEG_Z0), (mid_x, y, S.LEG_MID_Z), S.LEG_D0, S.LEG_W0, MAT_BLUE, hint=(0, 1, 0), taper=(mid_d, mid_w))
        B.beam3((mid_x, y, S.LEG_MID_Z), (top_x, y, S.APEX_Z), mid_d, mid_w, MAT_BLUE, hint=(0, 1, 0), taper=(S.LEG_D1, S.LEG_W1))
        # 支腿加劲箍（每段 3 道）
        for zc in (3.0, 7.0, 13.5, 21.0, 28.5):
            cx = leg_x(foot_x, zc)
            ww = leg_w(zc) + 0.14
            dd = (S.LEG_D0 + (S.LEG_D1 - S.LEG_D0) * (zc - LEG_Z0) / (S.APEX_Z - LEG_Z0)) + 0.11
            B.box(cx - ww / 2, cx + ww / 2, y - dd / 2, y + dd / 2, zc - 0.10, zc + 0.10, MAT_BLUE)

# 前后方向横梁（沿 Y，连接左右两条支腿）
for sxx in (1, -1):
    for zc, hh, dd, extra in (
        ((S.SILL_Z0 + S.SILL_Z1) / 2, S.SILL_Z1 - S.SILL_Z0, 0.74, 0.26),
        (S.PORTAL_MID_Z, S.PORTAL_MID_H, 0.72, 0.12),
        (S.PORTAL_UP_Z, S.PORTAL_UP_H, 0.66, 0.10),
    ):
        cx = leg_x(sxx * S.FOOT_X, zc)
        B.box(cx - dd / 2, cx + dd / 2, -(S.LEG_Y + extra), S.LEG_Y + extra, zc - hh / 2, zc + hh / 2, MAT_BLUE)
        # 梁端节点板
        for sy in (-1, 1):
            B.box(cx - dd / 2 - 0.10, cx + dd / 2 + 0.10, sy * (S.LEG_Y + extra), sy * (S.LEG_Y + extra + 0.07), zc - hh / 2 - 0.08, zc + hh / 2 + 0.08, MAT_BLUE)

# 同侧前后支腿之间的水平联杆 + 节点板 + X 斜撑
brace_pairs = [(3.36, 10.48), (11.12, 18.58), (19.22, 26.68)]
for sy in (-1, 1):
    y = sy * S.LEG_Y
    for zc in S.STRUT_Z:
        xf = leg_x(S.FOOT_X, zc)
        xr = leg_x(-S.FOOT_X, zc)
        B.box(xr, xf, y - 0.23, y + 0.23, zc - 0.31, zc + 0.31, MAT_BLUE)
        for x_end, sx_ in ((xf, 1), (xr, -1)):
            dd = S.LEG_D0 + (S.LEG_D1 - S.LEG_D0) * (zc - LEG_Z0) / (S.APEX_Z - LEG_Z0)
            yp = y + sy * (dd / 2 + 0.035)
            xin = x_end - sx_ * 0.62
            B.box(min(x_end, xin), max(x_end, xin), yp - 0.035, yp + 0.035, zc - 0.46, zc + 0.46, MAT_BLUE)
    for z0, z1 in brace_pairs:
        xf0, xr0 = leg_x(S.FOOT_X, z0), leg_x(-S.FOOT_X, z0)
        xf1, xr1 = leg_x(S.FOOT_X, z1), leg_x(-S.FOOT_X, z1)
        B.beam3((xr0 * 0.9, y, z0), (xf1 * 0.9, y, z1), 0.24, 0.28, MAT_BLUE, hint=(0, 1, 0))
        B.beam3((xf0 * 0.9, y, z0), (xr1 * 0.9, y, z1), 0.24, 0.28, MAT_BLUE, hint=(0, 1, 0))

# 顶部纵向主梁（沿 X）+ 横向连梁
for sy in (-1, 1):
    y = sy * S.LEG_Y
    B.box(S.HEAD_X0, S.HEAD_X1, y - 0.50, y + 0.50, S.HEAD_Z0, S.HEAD_Z1, MAT_BLUE)
for xc in (-9.9, -6.3, -2.7, 0.9):
    B.box(xc - 0.32, xc + 0.32, -(S.LEG_Y + 0.12), S.LEG_Y + 0.12, S.HEAD_Z0 - 0.06, S.HEAD_Z1 + 0.04, MAT_BLUE)

# ==========================================================================
# 2.3 塔顶（A 型收拢）+ 滑轮组 + 铰座
# ==========================================================================
TOWER_TOP = 39.0
for sx in (1, -1):
    for sy in (-1, 1):
        B.beam3((sx * 1.25, sy * S.LEG_Y, S.HEAD_Z1 - 0.08), (0.0, sy * 1.05, TOWER_TOP), 0.74, 0.86, MAT_BLUE, hint=(0, 1, 0), taper=(0.50, 0.58))
# 塔顶横梁与斜撑
B.box(-0.35, 0.35, -S.LEG_Y, S.LEG_Y, S.HEAD_Z1 + 1.9, S.HEAD_Z1 + 2.35, MAT_BLUE)
B.box(-0.35, 0.35, -S.LEG_Y, S.LEG_Y, S.HEAD_Z1 + 4.6, S.HEAD_Z1 + 5.05, MAT_BLUE)
# 塔顶滑轮箱
B.box(-1.05, 1.30, -1.15, 1.15, TOWER_TOP - 0.15, S.H_TOTAL - 0.18, MAT_BLUE)
for sy in (-1, 1):
    B.cyl_y(0.12, S.H_TOTAL - 0.55, sy * 0.72 - 0.14, sy * 0.72 + 0.14, 0.55, MAT_DARK, 18)
    # 吊耳板
    B.box(-0.85, 1.15, sy * 1.10 - 0.07, sy * 1.10 + 0.07, TOWER_TOP - 0.15, S.H_TOTAL, MAT_BLUE)
# 塔顶补强斜板（两片）
for sy in (-1, 1):
    B.beam3((-0.3, sy * 0.95, S.H_TOTAL - 1.2), (1.25, sy * 0.95, S.HEAD_Z1 + 0.2), 0.10, 0.42, MAT_BLUE, hint=(0, 1, 0))

# 臂架铰座吊板（从顶部主梁下垂至铰点）
HINGE_Z = S.BOOM_ZC
for sy in (-1, 1):
    y = sy * (S.BOOM_HALF_W + 0.24)
    B.box(-0.62, 0.62, y - 0.09, y + 0.09, S.HINGE_BRACKET_Z0, S.HEAD_Z0, MAT_BLUE)
    B.beam3((-0.62, y, S.HINGE_BRACKET_Z0 + 0.3), (0.62, y, S.HEAD_Z0 - 0.1), 0.09, 0.30, MAT_BLUE, hint=(0, 1, 0))
B.cyl_y(0.0, HINGE_Z, -(S.BOOM_HALF_W + 0.42), S.BOOM_HALF_W + 0.42, 0.34, MAT_DARK, 16)

# ==========================================================================
# 2.4 机房（白色机房 + 蓝底座 + 馆名侧板 + 屋顶设备与栏杆）
# ==========================================================================
HB0 = S.HEAD_Z1 + 0.04
B.box(S.HOUSE_X0 - 0.28, S.HOUSE_X1 + 0.28, -(S.HOUSE_HY + 0.24), S.HOUSE_HY + 0.24, HB0, S.HOUSE_Z0, MAT_BLUE)
for xc in (-9.1, -5.8, -2.5):
    B.box(xc - 0.22, xc + 0.22, -(S.HOUSE_HY + 0.30), S.HOUSE_HY + 0.30, HB0 - 0.02, S.HOUSE_Z0 + 0.05, MAT_BLUE)
# 机房主体
B.house_walls(S.HOUSE_X0, S.HOUSE_X1, -S.HOUSE_HY, S.HOUSE_HY, S.HOUSE_Z0, S.HOUSE_Z1)
# 机房四角立柱（略突出，压住贴图边）
for xx in (S.HOUSE_X0 - 0.06, S.HOUSE_X1 - 0.02):
    for sy in (-1, 1):
        B.box(xx, xx + 0.08, sy * S.HOUSE_HY - 0.05, sy * S.HOUSE_HY + 0.05, S.HOUSE_Z0, S.HOUSE_Z1, MAT_WHITE)
# 踢脚线与檐口线
B.box(S.HOUSE_X0 - 0.04, S.HOUSE_X1 + 0.04, -(S.HOUSE_HY + 0.04), S.HOUSE_HY + 0.04, S.HOUSE_Z0, S.HOUSE_Z0 + 0.18, MAT_BLUE)
B.box(S.HOUSE_X0 - 0.05, S.HOUSE_X1 + 0.05, -(S.HOUSE_HY + 0.05), S.HOUSE_HY + 0.05, S.HOUSE_Z1 - 0.14, S.HOUSE_Z1, MAT_BLUE)
# 屋顶
B.box(S.HOUSE_X0 - S.ROOF_OVER_X, S.HOUSE_X1 + S.ROOF_OVER_X, -(S.HOUSE_HY + S.ROOF_OVER_Y), S.HOUSE_HY + S.ROOF_OVER_Y, S.HOUSE_Z1, S.ROOF_Z, MAT_WHITE)
# 屋顶设备
for (x0, x1, y0, y1, hh, mt) in (
    (-8.3, -6.4, -1.05, 1.05, 0.62, MAT_WHITE),
    (-4.6, -3.4, -1.9, -0.7, 0.75, MAT_BLUE),
    (-4.6, -3.4, 0.7, 1.9, 0.75, MAT_BLUE),
):
    B.box(x0, x1, y0, y1, S.ROOF_Z, S.ROOF_Z + hh, mt)
    # 顶盖
    B.box(x0 - 0.04, x1 + 0.04, y0 - 0.04, y1 + 0.04, S.ROOF_Z + hh, S.ROOF_Z + hh + 0.07, MAT_WHITE if mt == MAT_WHITE else MAT_BLUE)
# 屋顶天线/CCTV
B.box(-9.75, -9.67, 1.55, 1.63, S.ROOF_Z, S.ROOF_Z + 0.78, MAT_DARK)
B.box(-9.95, -9.47, 1.57, 1.61, S.ROOF_Z + 0.54, S.ROOF_Z + 0.58, MAT_DARK)
B.box(-9.95, -9.47, 1.57, 1.61, S.ROOF_Z + 0.70, S.ROOF_Z + 0.74, MAT_DARK)
# 屋顶栏杆
RAIL_R = S.ROOF_Z + 1.02
rx0, rx1 = S.HOUSE_X0 - 0.18, S.HOUSE_X1 + 0.18
ryy = S.HOUSE_HY + 0.26
for sy in (-1, 1):
    y = sy * ryy
    for i in range(6):
        x = rx0 + (rx1 - rx0) * i / 5.0
        B.box(x - 0.035, x + 0.035, y - 0.035, y + 0.035, S.ROOF_Z, RAIL_R, MAT_BLUE)
    for zz in (S.ROOF_Z + 0.52, RAIL_R - 0.035):
        B.box(rx0, rx1, y - 0.035, y + 0.035, zz, zz + 0.07, MAT_BLUE)
for xx in (rx0, rx1):
    for i in range(3):
        y = -ryy + 2 * ryy * i / 2.0
        B.box(xx - 0.035, xx + 0.035, y - 0.035, y + 0.035, S.ROOF_Z, RAIL_R, MAT_BLUE)
    for zz in (S.ROOF_Z + 0.52, RAIL_R - 0.035):
        B.box(xx - 0.035, xx + 0.035, -ryy, ryy, zz, zz + 0.07, MAT_BLUE)
# 机房屋顶检修平台栏杆（海侧端，伸出底座）
PB0, PB1 = S.HOUSE_X1 + 0.30, S.HOUSE_X1 + 1.45
B.box(PB0, PB1, -(S.HOUSE_HY + 0.15), S.HOUSE_HY + 0.15, S.HOUSE_Z0 - 0.12, S.HOUSE_Z0 - 0.04, MAT_BLUE)
for sy in (-1, 1):
    y = sy * (S.HOUSE_HY + 0.15)
    for xx in (PB0 + 0.04, (PB0 + PB1) / 2, PB1 - 0.04):
        B.box(xx - 0.03, xx + 0.03, y - 0.03, y + 0.03, S.HOUSE_Z0 - 0.04, S.HOUSE_Z0 + 0.95, MAT_BLUE)
    B.box(PB0, PB1, y - 0.03, y + 0.03, S.HOUSE_Z0 + 0.91, S.HOUSE_Z0 + 0.98, MAT_BLUE)
    B.box(PB0, PB1, y - 0.03, y + 0.03, S.HOUSE_Z0 + 0.46, S.HOUSE_Z0 + 0.52, MAT_BLUE)
for zz in (S.HOUSE_Z0 + 0.46, S.HOUSE_Z0 + 0.91):
    B.box(PB1 - 0.06, PB1, -(S.HOUSE_HY + 0.15), S.HOUSE_HY + 0.15, zz, zz + 0.07, MAT_BLUE)

# ==========================================================================
# 2.5 臂架（箱形桁架，-9 m 后伸 → +54 m 臂尖）
# ==========================================================================
ch_y = S.BOOM_HALF_W - S.CHORD / 2.0
ch_zt = S.BOOM_TOP - S.CHORD / 2.0
ch_zb = S.BOOM_BOT + S.CHORD / 2.0
for sy in (-1, 1):
    for zc in (ch_zt, ch_zb):
        B.box(S.BOOM_BACK, S.BOOM_TIP, sy * ch_y - S.CHORD / 2, sy * ch_y + S.CHORD / 2, zc - S.CHORD / 2, zc + S.CHORD / 2, MAT_BLUE)
NB = round(S.BOOM_LEN / S.BAY)
bay_len = S.BOOM_LEN / NB
tower_xs = [S.BOOM_BACK + i * bay_len for i in range(NB + 1)]
for i, x in enumerate(tower_xs):
    # 竖杆
    for sy in (-1, 1):
        y = sy * ch_y
        B.beam3((x, y, S.BOOM_BOT), (x, y, S.BOOM_TOP), 0.24, 0.26, MAT_BLUE, hint=(0, 1, 0))
    # 上下横撑
    if i not in (0, NB):
        B.beam3((x, -ch_y, S.BOOM_TOP), (x, ch_y, S.BOOM_TOP), 0.22, 0.26, MAT_BLUE, hint=(1, 0, 0))
        B.beam3((x, -ch_y, S.BOOM_BOT), (x, ch_y, S.BOOM_BOT), 0.22, 0.26, MAT_BLUE, hint=(1, 0, 0))
    # 腹杆斜撑
    if i < NB:
        x2 = tower_xs[i + 1]
        for sy in (-1, 1):
            y = sy * ch_y
            if i % 2 == 0:
                B.beam3((x, y, S.BOOM_BOT), (x2, y, S.BOOM_TOP), 0.20, 0.22, MAT_BLUE, hint=(0, 1, 0))
            else:
                B.beam3((x, y, S.BOOM_TOP), (x2, y, S.BOOM_BOT), 0.20, 0.22, MAT_BLUE, hint=(0, 1, 0))
# 臂架铰点加强段与臂尖封板
B.box(-1.35, 1.35, -(S.BOOM_HALF_W + 0.30), S.BOOM_HALF_W + 0.30, S.BOOM_BOT - 0.10, S.BOOM_TOP + 0.10, MAT_BLUE)
B.box(S.BOOM_TIP - 0.30, S.BOOM_TIP, -(S.BOOM_HALF_W + 0.06), S.BOOM_HALF_W + 0.06, S.BOOM_BOT - 0.06, S.BOOM_TOP + 0.06, MAT_BLUE)
B.box(S.BOOM_TIP, S.BOOM_TIP + 0.26, -0.95, 0.95, S.BOOM_TOP - 0.62, S.BOOM_TOP - 0.08, MAT_YELLOW)
B.cyl_y(S.BOOM_TIP + 0.20, S.BOOM_BOT + 0.85, -0.34, 0.34, 0.46, MAT_DARK, 14)

# 臂架拉杆 / 背拉杆（塔顶 → 臂架上弦）
for sy in (-1, 1):
    y = sy * ch_y
    apex = (0.05, sy * 0.92, TOWER_TOP - 0.25)
    for xs in S.STAY_XS:
        B.rod(apex, (xs, y, S.BOOM_TOP + 0.06), 0.15, MAT_DARK, 6)
        B.box(xs - 0.28, xs + 0.28, y - 0.20, y + 0.20, S.BOOM_TOP, S.BOOM_TOP + 0.30, MAT_BLUE)
    B.rod(apex, (S.STAY_BACK_X, y, S.BOOM_TOP + 0.06), 0.15, MAT_DARK, 6)
    B.box(S.STAY_BACK_X - 0.28, S.STAY_BACK_X + 0.28, y - 0.20, y + 0.20, S.BOOM_TOP, S.BOOM_TOP + 0.30, MAT_BLUE)

# 臂架两侧走道、栏杆
WALK_X0, WALK_X1 = -7.4, 46.4
y_out = S.WALK_Y + 0.40
for sy in (-1, 1):
    yc = sy * S.WALK_Y
    B.box(WALK_X0, WALK_X1, yc - 0.46, yc + 0.46, S.BOOM_BOT + 0.0, S.BOOM_BOT + 0.08, MAT_DARK)
    # 悬挑支托
    for i in range(11):
        xs = WALK_X0 + (WALK_X1 - WALK_X0) * i / 10.0
        B.box(xs - 0.05, xs + 0.05, sy * (S.BOOM_HALF_W - 0.05), sy * (S.WALK_Y + 0.40), S.BOOM_BOT - 0.14, S.BOOM_BOT, MAT_BLUE)
    # 栏杆立柱
    npst = 18
    for i in range(npst):
        xs = WALK_X0 + (WALK_X1 - WALK_X0) * i / (npst - 1)
        B.box(xs - 0.035, xs + 0.035, sy * y_out - 0.035, sy * y_out + 0.035, S.BOOM_BOT + 0.08, S.BOOM_BOT + 1.16, MAT_BLUE)
    for zz in (S.BOOM_BOT + 1.10, S.BOOM_BOT + 0.66):
        B.box(WALK_X0, WALK_X1, sy * y_out - 0.035, sy * y_out + 0.035, zz, zz + 0.07, MAT_BLUE)

# ==========================================================================
# 2.6 小车（黄色）+ 钢丝绳 + 吊具（黄色）
# ==========================================================================
tx = S.TROLLEY_X
B.box(tx - S.TROLLEY_HX, tx + S.TROLLEY_HX, -S.TROLLEY_HY, S.TROLLEY_HY, S.TROLLEY_Z0, S.TROLLEY_Z1, MAT_YELLOW)
# 小车侧板（卡在臂架下弦两侧）
for sy in (-1, 1):
    B.box(tx - 0.95, tx + 0.95, sy * (S.BOOM_HALF_W + 0.10), sy * (S.BOOM_HALF_W + 0.22), 24.25, 26.1, MAT_YELLOW)
# 小车车轮（4 组，压在臂架下弦上）
for dx in (-0.82, 0.82):
    for sy in (-1, 1):
        B.cyl_y(tx + dx, S.BOOM_BOT + 0.46 + 0.16, sy * (ch_y + 0.10) - 0.07, sy * (ch_y + 0.10) + 0.07, 0.20, MAT_DARK, 12)
# 起升滑轮（小车底部 4 只）
for dx in (-0.78, 0.78):
    for sy in (-1, 1):
        B.cyl_y(tx + dx, 23.86, sy * 0.86 - 0.13, sy * 0.86 + 0.13, 0.46, MAT_YELLOW, 16)
        B.cyl_y(tx + dx, 23.86, sy * 0.86 - 0.04, sy * 0.86 + 0.04, 0.50, MAT_DARK, 16)
# 小车电机/卷筒
B.box(tx - 1.20, tx + 1.20, -1.86, -1.66, 24.34, 24.92, MAT_DARK)
B.box(tx - 1.20, tx + 1.20, 1.66, 1.86, 24.34, 24.92, MAT_DARK)

# 吊具框架
sx0, sx1 = tx - S.SPREADER_L / 2, tx + S.SPREADER_L / 2
syh = S.SPREADER_W / 2
sz0, sz1 = S.SPREADER_Z, S.SPREADER_Z + S.SPREADER_H
for sy in (-1, 1):
    yc = sy * (syh - 0.19)
    B.box(sx0, sx1, yc - 0.18, yc + 0.18, sz0, sz1, MAT_YELLOW)
for sxx in (-1, 1):
    xc = tx + sxx * (S.SPREADER_L / 2 - 0.19)
    B.box(xc - 0.18, xc + 0.18, -(syh - 0.19), syh - 0.19, sz0, sz1, MAT_YELLOW)
for sxx in (-1, 1):
    xc = tx + sxx * 3.15
    B.box(xc - 0.14, xc + 0.14, -(syh - 0.36), syh - 0.36, sz0 + 0.06, sz0 + 0.42, MAT_YELLOW)
# 角件与旋锁
for sxx in (-1, 1):
    for sy in (-1, 1):
        cx = tx + sxx * (S.SPREADER_L / 2 - 0.32)
        cy = sy * (syh - 0.30)
        B.box(cx - 0.34, cx + 0.34, cy - 0.30, cy + 0.30, sz0 - 0.10, sz1 + 0.04, MAT_YELLOW)
        B.box(cx - 0.09, cx + 0.09, cy - 0.09, cy + 0.09, sz0 - 0.34, sz0 - 0.10, MAT_DARK)
# 吊具上架（headblock）
B.box(tx - 1.85, tx + 1.85, -1.15, 1.15, sz1, S.HEADBLOCK_TOP, MAT_YELLOW)
for dx in (-0.78, 0.78):
    for sy in (-1, 1):
        B.cyl_y(tx + dx, S.HEADBLOCK_TOP - 0.02, sy * 0.86 - 0.12, sy * 0.86 + 0.12, 0.34, MAT_YELLOW, 14)
        B.cyl_y(tx + dx, S.HEADBLOCK_TOP - 0.02, sy * 0.86 - 0.04, sy * 0.86 + 0.04, 0.37, MAT_DARK, 14)
# 四根起升钢丝绳（小车滑轮 → 上架滑轮）
for dx in (-0.78, 0.78):
    for sy in (-1, 1):
        top = (tx + dx, sy * 0.86, 23.50)
        bot = (tx + dx, sy * 0.86, S.HEADBLOCK_TOP + 0.15)
        B.rod(top, bot, 0.065, MAT_DARK, 5)

# ==========================================================================
# 2.7 司机室（悬于臂架下方）
# ==========================================================================
cx0, cx1 = S.CAB_X - S.CAB_HX, S.CAB_X + S.CAB_HX
cyh = S.CAB_HY
B.box(cx0, cx1, -cyh, cyh, S.CAB_Z0, 22.35, MAT_BLUE)
B.box(cx0 + 0.03, cx1 - 0.03, -cyh - 0.015, cyh + 0.015, 22.35, 23.42, MAT_GLASS)
# 窗框
B.box(cx0 - 0.03, cx1 + 0.03, -cyh - 0.03, cyh + 0.03, 23.42, 23.70, MAT_BLUE)
B.box(cx0 - 0.05, cx1 + 0.05, -cyh - 0.05, cyh + 0.05, 23.70, 23.82, MAT_BLUE)
B.box(cx0 - 0.06, cx1 + 0.06, -cyh - 0.06, cyh + 0.06, S.CAB_Z0 - 0.10, S.CAB_Z0, MAT_DARK)
for sy in (-1, 1):
    for sxx in (-1, 1):
        xc = S.CAB_X + sxx * (S.CAB_HX - 0.05)
        B.box(xc - 0.045, xc + 0.045, sy * cyh - 0.03, sy * cyh + 0.03, 22.35, 23.46, MAT_BLUE)
        # 吊架
        B.beam3((xc, sy * 0.86, 23.80), (xc * 0.88 + S.CAB_X * 0.12, sy * 0.86, S.BOOM_BOT + 0.02), 0.12, 0.12, MAT_BLUE, hint=(0, 1, 0))
B.box(S.CAB_X - 0.92, S.CAB_X + 0.92, -(S.BOOM_HALF_W - 0.15), S.BOOM_HALF_W - 0.15, S.BOOM_BOT - 0.02, S.BOOM_BOT + 0.28, MAT_BLUE)

# ==========================================================================
# 2.8 爬梯、休息平台与走道（后支腿外侧 +Y）
# ==========================================================================
LAD_Y = -S.LADDER_Y            # 爬梯置于 -Y 侧（正面与主预览可见）
lp0 = np.array([leg_x(-S.FOOT_X, 2.2) + 0.15, LAD_Y, 2.0])
lp1 = np.array([leg_x(-S.FOOT_X, 28.4) + 0.25, LAD_Y, 28.4])
lax = lp1 - lp0
lax_len = float(np.linalg.norm(lax))
lax_u = lax / lax_len
# 梯子所在平面内的横向单位向量
l_side = np.array([lax_u[2], 0.0, -lax_u[0]])
for sgn in (-1, 1):
    p_a = lp0 - l_side * 0.33 * sgn
    p_b = lp1 - l_side * 0.33 * sgn
    B.beam3(p_a, p_b, 0.07, 0.08, MAT_BLUE, hint=(0, 1, 0))
n_rung = int(lax_len / 0.55)
for i in range(n_rung + 1):
    c = lp0 + lax_u * (lax_len * i / n_rung)
    B.beam3(c - l_side * 0.33, c + l_side * 0.33, 0.065, 0.065, MAT_BLUE, hint=(0, 1, 0))

# 休息平台（与联杆/臂架走道齐平；位于 -Y 侧）
for zc in S.LANDING_Z:
    xc = leg_x(-S.FOOT_X, zc)
    x0, x1 = xc - 0.95, xc + 0.95
    y_in, y_out_ = -(S.LEG_Y + 0.32), -(S.LEG_Y + 1.42)
    B.box(x0, x1, y_out_, y_in, zc - 0.05, zc + 0.04, MAT_DARK)
    # 外缘栏杆
    for i in range(3):
        xx = x0 + (x1 - x0) * i / 2.0
        B.box(xx - 0.035, xx + 0.035, y_out_ - 0.035, y_out_ + 0.035, zc + 0.04, zc + 1.08, MAT_BLUE)
    for zz in (zc + 1.02, zc + 0.56):
        B.box(x0, x1, y_out_ - 0.035, y_out_ + 0.035, zz, zz + 0.07, MAT_BLUE)
    # 两端栏杆
    for xx in (x0, x1):
        for zz in (zc + 1.02, zc + 0.56):
            B.box(xx - 0.035, xx + 0.035, y_out_, y_in, zz, zz + 0.07, MAT_BLUE)
        B.box(xx - 0.035, xx + 0.035, y_out_ - 0.035, y_out_ + 0.035, zc + 0.04, zc + 1.08, MAT_BLUE)

# 臂架高度处的登臂走道（后支腿平台 → 臂架走道；-Y 侧）
zb = S.BOOM_BOT + 0.06
lx_b = leg_x(-S.FOOT_X, 25.35)
bx0, bx1 = lx_b - 0.95, lx_b + 0.95
by_b0, by_b1 = -(S.LEG_Y + 0.32), -(S.BOOM_HALF_W + 0.86)
B.box(bx0, bx1, by_b0, by_b1, zb, zb + 0.09, MAT_DARK)
for yy in (by_b0, by_b1):
    for i in range(3):
        xx = bx0 + (bx1 - bx0) * i / 2.0
        B.box(xx - 0.035, xx + 0.035, yy - 0.035, yy + 0.035, zb + 0.09, zb + 1.12, MAT_BLUE)
    for zz in (zb + 1.06, zb + 0.60):
        B.box(bx0, bx1, yy - 0.035, yy + 0.035, zz, zz + 0.07, MAT_BLUE)
for xx in (bx0, bx1):
    B.box(xx - 0.035, xx + 0.035, by_b0, by_b1, zb + 1.06, zb + 1.13, MAT_BLUE)

# ==========================================================================
# 3. 生成网格：整体缩放 1:40，高度居中于包围盒中心，XY 原点保持在门架中心
# ==========================================================================
verts_real = np.asarray(B.v, dtype=np.float64)
bb_min_r = verts_real.min(axis=0)
bb_max_r = verts_real.max(axis=0)
Z_C_REAL = (bb_min_r[2] + bb_max_r[2]) / 2.0
verts_model = verts_real * S.SCALE
verts_model[:, 2] -= Z_C_REAL * S.SCALE

mesh = bpy.data.meshes.new("ART_ContainerCrane")
mesh.from_pydata([tuple(p) for p in verts_model], [], B.f)
mesh.update(calc_edges=True)
for m in MATERIALS:
    mesh.materials.append(m)
mesh.polygons.foreach_set("material_index", B.fm)
mesh.polygons.foreach_set("use_smooth", [False] * len(B.f))
uv_layer = mesh.uv_layers.new(name="UVMap")
flat_uv: list[float] = []
for fuv in B.fuv:
    for u, v in fuv:
        flat_uv.append(float(u))
        flat_uv.append(float(v))
uv_layer.data.foreach_set("uv", flat_uv)
mesh.update()

artifact = bpy.data.objects.new("ART_ContainerCrane", mesh)
col_art.objects.link(artifact)
artifact["artifact_role"] = "whole"
artifact["relic_code"] = CODE
artifact["relic_name"] = "1958·世界第一台岸边集装箱装卸岸桥"
artifact["decor_method"] = "painted steel PBR (baseColor+normal+metalRough 1024) + house decal"
artifact["scale_label"] = "1:40"

bb_min = verts_model.min(axis=0)
bb_max = verts_model.max(axis=0)
real_span = bb_max_r - bb_min_r
model_span = bb_max - bb_min
measured = {
    "real_total_length_m": round(float(real_span[0]), 2),
    "real_total_depth_m": round(float(real_span[1]), 2),
    "real_total_height_m": round(float(real_span[2]), 2),
    "real_height_spec_m": S.H_TOTAL,
    "real_gauge_m": S.GAUGE,
    "real_boom_outreach_m": S.BOOM_OUTREACH,
    "real_boom_backreach_m": S.BOOM_BACKREACH,
    "real_wheelbase_m": S.WHEELBASE,
    "model_scale": S.SCALE,
    "model_total_x_m": round(float(model_span[0]), 4),
    "model_total_y_m": round(float(model_span[1]), 4),
    "model_total_z_m": round(float(model_span[2]), 4),
    "real_bbox_min": [round(float(v), 3) for v in bb_min_r],
    "real_bbox_max": [round(float(v), 3) for v in bb_max_r],
    "z_center_real": round(float(Z_C_REAL), 3),
}
TRIS = sum(max(1, len(p.vertices) - 2) for p in mesh.polygons)
print("[crane] artifact:", measured, "verts:", len(mesh.vertices), "faces:", len(mesh.polygons), "tris:", TRIS)


# --------------------------------------------------------------------------
# 4. 摄影棚（以缩放居中的展示模型为准；Z 范围约 ±0.5）
# --------------------------------------------------------------------------
FLOOR_Z = float(bb_min[2]) - 0.0006


def make_world(name: str, color, strength: float):
    w = bpy.data.worlds.new(name)
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputWorld")
    bg_n = nt.nodes.new("ShaderNodeBackground")
    bg_n.inputs["Color"].default_value = (*color, 1.0)
    bg_n.inputs["Strength"].default_value = strength
    nt.links.new(bg_n.outputs["Background"], out_n.inputs["Surface"])
    return w


col_studio = ensure_collection("STUDIO_Preview")
bpy.ops.mesh.primitive_plane_add(size=400.0, location=(0.0, 0.0, FLOOR_Z))
floor = bpy.context.active_object
floor.name = "STUDIO_Floor"
for c in list(floor.users_collection):
    c.objects.unlink(floor)
col_studio.objects.link(floor)
floor_mat = make_plain_material("STUDIO_FloorMat", (0.030, 0.036, 0.046), 0.15, 0.46)
_fb = next(n for n in floor_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
_fb.inputs["Emission Color"].default_value = (0.010, 0.015, 0.024, 1.0)
_fb.inputs["Emission Strength"].default_value = 1.0
floor.data.materials.append(floor_mat)

world_studio = make_world("WORLD_CraneStudio", (0.040, 0.050, 0.070), 0.55)
scene.world = world_studio

TARGET = (0.42, 0.0, 0.0)
lights = [
    add_area_light("LGT_Key", (1.75, -2.90, 1.85), TARGET, 240.0, (1.0, 0.95, 0.88), 1.30, col_studio),
    add_area_light("LGT_Fill", (-2.30, -1.85, 0.55), TARGET, 85.0, (0.76, 0.85, 1.0), 2.20, col_studio),
    add_area_light("LGT_Rim", (-0.20, 2.40, 1.55), TARGET, 200.0, (0.72, 0.84, 1.0), 1.10, col_studio),
    add_area_light("LGT_Top", (0.55, 0.05, 2.90), TARGET, 110.0, (0.88, 0.92, 1.0), 2.00, col_studio),
    add_area_light("LGT_Kicker", (2.30, -0.80, -0.10), (0.75, 0.0, -0.10), 45.0, (1.0, 0.80, 0.55), 0.80, col_studio),
]

cam_data = bpy.data.cameras.new("CAM_Product")
cam_data.lens = 45.0
cam = bpy.data.objects.new("CAM_Product", cam_data)
col_studio.objects.link(cam)
cam.location = Vector((1.22, -2.68, 0.30))
look_at(cam, (0.50, 0.0, 0.015))
scene.camera = cam
studio_objs = [floor, cam, *lights]

if not SKIP_HERO:
    HERO_PNG.parent.mkdir(parents=True, exist_ok=True)
    setup_cycles(scene, 960 if QUICK else 1280, 720 if QUICK else 960, samples=20 if QUICK else 84, exposure=0.22)
    render_still(scene, HERO_PNG)
    print("[crane] hero ->", HERO_PNG)

if not SKIP_DETAIL:
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    cam.location = Vector((0.44, -1.00, 0.12))
    cam_data.lens = 54.0
    look_at(cam, (-0.055, 0.0, 0.355))
    setup_cycles(scene, 960 if QUICK else 1280, 640 if QUICK else 860, samples=16 if QUICK else 64, exposure=0.25)
    render_still(scene, DETAIL_PNG)
    print("[crane] detail ->", DETAIL_PNG)

# ==========================================================================
# 5. 三视图线稿（正交相机 + Freestyle + 纯白发光覆盖材质）
# ==========================================================================
if not SKIP_LINE:
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    vl = bpy.context.view_layer
    for obj in studio_objs:
        obj.hide_render = True

    world_white = make_world("WORLD_LineArtWhite", (1.0, 1.0, 1.0), 1.0)
    scene.world = world_white
    mat_line_white = bpy.data.materials.new("MAT_LineArt_White")
    mat_line_white.use_nodes = True
    nt = mat_line_white.node_tree
    nt.nodes.clear()
    out_node = nt.nodes.new("ShaderNodeOutputMaterial")
    em_node = nt.nodes.new("ShaderNodeEmission")
    em_node.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    em_node.inputs["Strength"].default_value = 1.0
    nt.links.new(em_node.outputs["Emission"], out_node.inputs["Surface"])
    prev_override = vl.material_override
    vl.material_override = mat_line_white

    scene.render.use_freestyle = True
    vl.use_freestyle = True
    fs = vl.freestyle_settings
    try:
        fs.crease_angle = math.radians(150.0)
    except Exception as exc:  # pragma: no cover
        print("[crane] crease_angle not set:", exc)
    ls = fs.linesets[0] if len(fs.linesets) else fs.linesets.new("LS_LineArt")
    ls.name = "LS_LineArt"
    ls.select_silhouette = True
    ls.select_border = True
    ls.select_crease = True
    ls.select_contour = True
    ls.select_external_contour = True
    ls.select_edge_mark = False
    ls.select_material_boundary = False
    ls.linestyle.color = (0.015, 0.015, 0.015)
    ls.linestyle.thickness = 1.9
    ls.linestyle.alpha = 1.0
    if hasattr(scene.render, "line_thickness_mode"):
        scene.render.line_thickness_mode = "ABSOLUTE"

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 4
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 0
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.transparent_max_bounces = 0
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Standard"
    try:
        scene.view_settings.look = "None"
    except Exception:
        pass
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    line_cam_data = bpy.data.cameras.new("CAM_Ortho")
    line_cam_data.type = "ORTHO"
    line_cam = bpy.data.objects.new("CAM_Ortho", line_cam_data)
    col_studio.objects.link(line_cam)
    scene.camera = line_cam

    def render_view(loc, rot, res, scale, filepath) -> None:
        line_cam.location = Vector(loc)
        line_cam.rotation_euler = rot
        line_cam_data.ortho_scale = scale
        scene.render.resolution_x, scene.render.resolution_y = res
        render_still(scene, filepath)
        print("[crane] line ->", filepath)

    # 展示模型已缩放 1:40 且 Z 以实物 z=20 m 居中
    f = S.FRONT
    render_view((f["cx"] * S.SCALE, -12.0, 0.0), (math.pi / 2.0, 0.0, 0.0), f["res"], f["ortho"] * S.SCALE, LINE_FRONT)
    sd = S.SIDE
    render_view((12.0, sd["cy"] * S.SCALE, 0.0), (math.pi / 2.0, 0.0, math.pi / 2.0), sd["res"], sd["ortho"] * S.SCALE, LINE_SIDE)
    tp = S.TOP
    render_view((tp["cx"] * S.SCALE, tp["cy"] * S.SCALE, 12.0), (0.0, 0.0, 0.0), tp["res"], tp["ortho"] * S.SCALE, LINE_TOP)

    vl.material_override = prev_override
    scene.render.use_freestyle = False
    vl.use_freestyle = False
    scene.world = world_studio
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.0
    for obj in studio_objs:
        obj.hide_render = False
    scene.camera = cam
    cam.location = Vector((1.22, -2.68, 0.30))
    cam_data.lens = 45.0
    look_at(cam, (0.50, 0.0, 0.015))
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960

# ==========================================================================
# 6. 导出 GLB、保存工程、统计
# ==========================================================================
if not SKIP_EXPORT:
    OUT_GLB.parent.mkdir(parents=True, exist_ok=True)
    export_glb(OUT_GLB, [artifact])
    bpy.context.preferences.filepaths.save_version = 0
    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND), copy=False)
    print("[crane] saved:", OUT_BLEND)


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT)).replace("\\", "/") if p.exists() else ""


stats = {
    "code": CODE,
    "name": "1958·世界第一台岸边集装箱装卸岸桥",
    "scale": S.SCALE,
    "spec_real_m": {
        "height": S.H_TOTAL,
        "gauge": S.GAUGE,
        "boom_outreach": S.BOOM_OUTREACH,
        "boom_backreach": S.BOOM_BACKREACH,
        "wheelbase": S.WHEELBASE,
    },
    "measured": measured,
    "mesh": {
        "object": artifact.name,
        "verts": len(mesh.vertices),
        "faces": len(mesh.polygons),
        "tris": TRIS,
        "materials": [m.name for m in MATERIALS],
        "uv_layers": len(mesh.uv_layers),
    },
    "textures": {
        "dir": "assets/textures/crane",
        "paint_pairs": ["blue", "yellow", "white"],
        "house_side": {"path": rel(TEX_DIR / "crane_house_side.png"), "bytes": (TEX_DIR / "crane_house_side.png").stat().st_size},
    },
    "files": {
        "blend": rel(OUT_BLEND),
        "glb": rel(OUT_GLB),
        "glb_bytes": OUT_GLB.stat().st_size if OUT_GLB.exists() else 0,
        "hero": rel(HERO_PNG),
        "detail": rel(DETAIL_PNG),
        "line_front": rel(LINE_FRONT),
        "line_side": rel(LINE_SIDE),
        "line_top": rel(LINE_TOP),
    },
    "modules": {
        "legs": 4, "bogies": 4, "wheels_per_bogie": 4, "boom_bays": NB,
        "stays": "2×2 海侧拉杆 + 2 背拉杆", "ladder_rungs": n_rung + 1,
    },
}
OUT_STATS.parent.mkdir(parents=True, exist_ok=True)
OUT_STATS.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
print("[crane] stats:", json.dumps({k: stats[k] for k in ("measured", "mesh", "files")}, ensure_ascii=False))
print("[crane] DONE")
