# -*- coding: utf-8 -*-
"""宋代明州神舟（SH01，中国古代大型远洋海船复原船模）Blender 建模、GLB 导出、预览与三视图线稿。

形制（依据宁波中国港口博物馆展陈复原模型与宋代文献记载）：
    尖底宽体、首尾高昂的福船型远洋海船；三桅（首桅 / 主桅 / 尾桅），竹篾硬帆（横向竹撑道）；
    多道水密舱壁与密肋骨架；主甲板、底舱甲板、高起的艉楼（艉舱 + 重檐屋顶 + 灯笼 + 旗杆）与艏楼；
    船舷栏杆、舵楼栏杆、舵叶与大舵柄、船首石锚、甲板绞盘 / 舱口格栅 / 小艇。

多部件导出：每个结构件为独立命名对象（GLB node），并写入自定义属性 explode（three 坐标偏移，米），
供前端「分解视图」把船壳左右分体外张、内部骨架与各层甲板、舱室、桅帆、舵锚逐层拆开。

运行：
    前置：backend/.venv/Scripts/python.exe tools/blender/make_ship_textures.py
    无头：blender -b --python tools/blender/build_ship.py -- [--quick] [--skip-hero] [--skip-detail] [--skip-line] [--skip-export]

产出：
    assets/blender/artifacts/SH01_SONG_SHENZHOU.blend
    assets/exports/SH01_SONG_SHENZHOU.glb
    assets/review/artifacts/SH01_SONG_SHENZHOU_whole.png
    assets/review/ship/ship_detail.png
    assets/review/ship/line_{front,side,top}.png
    assets/tmp/ship_stats.json
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector

if "__file__" in globals():
    ROOT = Path(__file__).resolve().parents[2]
else:  # pragma: no cover
    ROOT = Path(os.environ.get("SHIP_ROOT", ".")).resolve()
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bl_common import add_area_light, ensure_collection, export_glb, look_at, render_still, setup_cycles  # noqa: E402
import ship_spec as S  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
QUICK = "--quick" in ARGS or os.environ.get("SHIP_QUICK") == "1"
SKIP_HERO = "--skip-hero" in ARGS
SKIP_DETAIL = "--skip-detail" in ARGS
SKIP_LINE = "--skip-line" in ARGS
SKIP_EXPORT = "--skip-export" in ARGS

CODE = "SH01_SONG_SHENZHOU"
OUT_BLEND = ROOT / "assets" / "blender" / "artifacts" / f"{CODE}.blend"
OUT_GLB = ROOT / "assets" / "exports" / f"{CODE}.glb"
TEX_DIR = ROOT / "assets" / "textures" / "ship"
REVIEW_DIR = ROOT / "assets" / "review" / "ship"
HERO_PNG = ROOT / "assets" / "review" / "artifacts" / f"{CODE}_whole.png"
DETAIL_PNG = REVIEW_DIR / "ship_detail.png"
LINE_FRONT = REVIEW_DIR / "line_front.png"
LINE_SIDE = REVIEW_DIR / "line_side.png"
LINE_TOP = REVIEW_DIR / "line_top.png"
OUT_STATS = ROOT / "assets" / "tmp" / "ship_stats.json"

for _prefix in ("ship_wood_hull", "ship_wood_deck", "ship_wood_trim", "ship_sail_mat"):
    for _suffix in ("_basecolor.jpg", "_normal.jpg", "_metalrough.png"):
        if not (TEX_DIR / f"{_prefix}{_suffix}").exists():
            raise FileNotFoundError(f"缺少贴图 {TEX_DIR / (_prefix + _suffix)}，请先运行 tools/blender/make_ship_textures.py")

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

scene.name = "Relic_SH01_SongShenzhou"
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


def make_pbr_material(name: str, prefix: str, normal_strength: float = 0.9) -> bpy.types.Material:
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
    mat.use_backface_culling = False  # 双面：船壳内壁 / 帆面 / 屋顶仰视可见
    return mat


def make_plain_material(name: str, base, metallic: float, roughness: float, emission=None, emission_strength: float = 0.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*base, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    mat.use_backface_culling = False
    return mat


MATERIALS = [
    make_pbr_material("MAT_Ship_WoodHull", "ship_wood_hull", 0.85),      # 0
    make_pbr_material("MAT_Ship_WoodDeck", "ship_wood_deck", 0.80),      # 1
    make_pbr_material("MAT_Ship_WoodTrim", "ship_wood_trim", 0.80),      # 2
    make_pbr_material("MAT_Ship_SailMat", "ship_sail_mat", 0.85),        # 3
    make_plain_material("MAT_Ship_Bamboo", (0.46, 0.30, 0.11), 0.0, 0.52),   # 4 竹撑道
    make_plain_material("MAT_Ship_Rope", (0.20, 0.13, 0.07), 0.0, 0.92),     # 5 缆绳
    make_plain_material("MAT_Ship_Iron", (0.032, 0.035, 0.040), 0.82, 0.46), # 6 铁件
    make_plain_material("MAT_Ship_Glass", (0.012, 0.024, 0.028), 0.30, 0.10), # 7 窗 / 门洞
    make_plain_material("MAT_Ship_FlagYellow", (0.74, 0.44, 0.035), 0.0, 0.82),  # 8 黄旗
    make_plain_material("MAT_Ship_FlagRed", (0.40, 0.045, 0.03), 0.0, 0.84),     # 9 红旗
    make_plain_material("MAT_Ship_Lantern", (0.80, 0.40, 0.10), 0.0, 0.55, emission=(1.0, 0.52, 0.16), emission_strength=2.6),  # 10 灯笼
]
MAT_HULL, MAT_DECK, MAT_TRIM, MAT_SAIL, MAT_BAMBOO, MAT_ROPE, MAT_IRON, MAT_GLASS, MAT_FLAG_Y, MAT_FLAG_R, MAT_LANTERN = range(11)

MAT_TILE = {
    MAT_HULL: S.TILE_HULL, MAT_DECK: S.TILE_DECK, MAT_TRIM: S.TILE_TRIM, MAT_SAIL: S.TILE_SAIL,
    MAT_BAMBOO: S.TILE_TRIM, MAT_ROPE: S.TILE_TRIM, MAT_IRON: S.TILE_TRIM, MAT_GLASS: S.TILE_TRIM,
    MAT_FLAG_Y: S.TILE_TRIM, MAT_FLAG_R: S.TILE_TRIM, MAT_LANTERN: S.TILE_TRIM,
}

# --------------------------------------------------------------------------
# 2. 几何构建器（带独立部件的 Builder；每件一个命名对象）
# --------------------------------------------------------------------------
def ex_three(ex) -> list[float]:
    """Blender 坐标分解偏移 (dx,dy,dz) → three 坐标 (dx, dz, -dy)。"""
    dx, dy, dz = ex
    return [float(dx), float(dz), float(-dy)]


class Builder:
    def __init__(self, name: str, explode=(0.0, 0.0, 0.0), smooth: bool = False) -> None:
        self.name = name
        self.explode = explode
        self.smooth = smooth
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
    def _auto_uv(pts, n, tile: float) -> list[tuple[float, float]]:
        ax = abs(n)
        if ax[0] >= ax[1] and ax[0] >= ax[2]:
            return [(p[1] / tile, p[2] / tile) for p in pts]
        if ax[1] >= ax[2]:
            return [(p[0] / tile, p[2] / tile) for p in pts]
        return [(p[0] / tile, p[1] / tile) for p in pts]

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
        self.fuv.append(list(uvs) if uvs is not None else self._auto_uv(pts, n, MAT_TILE.get(mat, S.TILE_TRIM)))

    def hexa(self, c8, mat: int) -> None:
        c8 = [np.asarray(p, dtype=np.float64) for p in c8]
        center = np.mean(np.stack(c8), axis=0)
        for idx in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            self.poly([c8[i] for i in idx], mat, ref=center)

    def box(self, x0, x1, y0, y1, z0, z1, mat: int) -> None:
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        if z1 < z0:
            z0, z1 = z1, z0
        self.hexa(
            [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
            mat,
        )

    def beam3(self, p0, p1, w: float, d: float, mat: int, hint=(0.0, 0.0, 1.0), taper=None) -> None:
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

    def rod(self, p0, p1, r0: float, mat: int, r1: float | None = None, sides: int = 8) -> None:
        p0 = np.asarray(p0, dtype=np.float64)
        p1 = np.asarray(p1, dtype=np.float64)
        axis = p1 - p0
        L = float(np.linalg.norm(axis))
        if L < 1e-6:
            return
        axis /= L
        r1 = r0 if r1 is None else r1
        ref = np.array([0.0, 0.0, 1.0]) if abs(axis[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
        u = np.cross(axis, ref)
        u /= float(np.linalg.norm(u))
        v = np.cross(axis, u)
        ring0, ring1 = [], []
        for i in range(sides):
            a = 2.0 * math.pi * i / sides
            d = math.cos(a) * u + math.sin(a) * v
            ring0.append(p0 + d * r0)
            ring1.append(p1 + d * r1)
        mid = (p0 + p1) / 2.0
        for i in range(sides):
            j = (i + 1) % sides
            self.poly([ring0[i], ring0[j], ring1[j], ring1[i]], mat, ref=mid)
        self.poly(ring0, mat, ref=mid)
        self.poly(ring1, mat, ref=mid)

    def rod_chain(self, pts, r: float, mat: int, sides: int = 6, r_end: float | None = None) -> None:
        n = len(pts) - 1
        for i in range(n):
            rr0 = r if r_end is None else r + (r_end - r) * (i / max(n, 1))
            rr1 = r if r_end is None else r + (r_end - r) * ((i + 1) / max(n, 1))
            self.rod(pts[i], pts[i + 1], rr0, mat, r1=rr1, sides=sides)


PARTS: list[bpy.types.Object] = []


def build_object(b: Builder) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(b.name)
    mesh.from_pydata(b.v, [], b.f)
    mesh.validate()
    mesh.update()
    used = sorted(set(b.fm))
    remap = {g: i for i, g in enumerate(used)}
    for g in used:
        mesh.materials.append(MATERIALS[g])
    uv = mesh.uv_layers.new(name="UVMap")
    for pi, poly in enumerate(mesh.polygons):
        poly.material_index = remap[b.fm[pi]]
        poly.use_smooth = b.smooth
        uvs = b.fuv[pi]
        for li, uvco in zip(poly.loop_indices, uvs):
            uv.data[li].uv = (float(uvco[0]), float(uvco[1]))
    if b.smooth:
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        for poly in mesh.polygons:
            poly.use_smooth = True
    obj = bpy.data.objects.new(b.name, mesh)
    obj["explode"] = ex_three(b.explode)
    col_art.objects.link(obj)
    PARTS.append(obj)
    return obj


# --------------------------------------------------------------------------
# 2.0 型线函数：站号插值 + 横剖面
# --------------------------------------------------------------------------
def catmull(xs, ys, xq):
    xs = np.asarray(xs, dtype=np.float64)
    ys = np.asarray(ys, dtype=np.float64)
    xq = np.clip(np.asarray(xq, dtype=np.float64), xs[0], xs[-1])
    m = np.zeros_like(ys)
    m[1:-1] = (ys[2:] - ys[:-2]) / (xs[2:] - xs[:-2])
    m[0] = (ys[1] - ys[0]) / (xs[1] - xs[0])
    m[-1] = (ys[-1] - ys[-2]) / (xs[-1] - xs[-2])
    idx = np.clip(np.searchsorted(xs, xq) - 1, 0, len(xs) - 2)
    x0 = xs[idx]
    x1 = xs[idx + 1]
    h = x1 - x0
    t = (xq - x0) / h
    h00 = 2 * t ** 3 - 3 * t ** 2 + 1
    h10 = t ** 3 - 2 * t ** 2 + t
    h01 = -2 * t ** 3 + 3 * t ** 2
    h11 = t ** 3 - t ** 2
    return h00 * ys[idx] + h10 * h * m[idx] + h01 * ys[idx + 1] + h11 * h * m[idx + 1]


def hull_b(x):
    return catmull(S.ST_X, S.ST_B, x)


def hull_zk(x):
    return catmull(S.ST_X, S.ST_ZK, x)


def hull_zd(x):
    return catmull(S.ST_X, S.ST_ZD, x)


def hull_zs(x):
    return catmull(S.ST_X, S.ST_ZS, x)


def sec_pt(x, u):
    """横剖面：u∈[0,1] 自龙骨至舷墙顶；返回 (半宽 y, z)。"""
    b = float(hull_b(x))
    zk = float(hull_zk(x))
    zs = float(hull_zs(x))
    y = b * (u ** S.SEC_Y_POW)
    z = zk + (zs - zk) * (1.0 - (1.0 - u) ** S.SEC_Z_POW)
    return y, z


def u_at_z(x, z):
    zk = float(hull_zk(x))
    zs = float(hull_zs(x))
    r = max(0.0, min(1.0, (z - zk) / (zs - zk)))
    return 1.0 - (1.0 - r) ** (1.0 / S.SEC_Z_POW)


def half_w_at(x, z):
    return sec_pt(x, u_at_z(x, z))[0]


def deck_hw(x):
    return max(half_w_at(x, hull_zd(x)) - 0.035, 0.05)


def deck_z(x):
    return float(hull_zd(x)) + 0.015


# ==========================================================================
# 2.1 船壳外板（左右分体）、艉封板、龙骨
# ==========================================================================
def build_hull_side(sign: int, name: str) -> None:
    b = Builder(name, S.EXPLODE[name], smooth=True)
    xs = np.linspace(S.ST_X[0], S.ST_X[-1], 54)
    us = np.linspace(0.0, 1.0, 13)
    tile = S.TILE_HULL
    P = {}
    Sarc = {}
    for i, x in enumerate(xs):
        y0, z0 = sec_pt(x, 0.0)
        arc = 0.0
        py, pz = 0.0, z0
        for j, u in enumerate(us):
            y, z = sec_pt(x, u)
            arc += math.hypot(y - py, z - pz)
            py, pz = y, z
            P[(i, j)] = (float(x), float(sign * y), float(z))
            Sarc[(i, j)] = arc
        Sarc[(i, 0)] = 0.0
    for i in range(len(xs) - 1):
        xm = 0.5 * (xs[i] + xs[i + 1])
        zm = 0.5 * (float(hull_zk(xm)) + float(hull_zs(xm)))
        for j in range(len(us) - 1):
            pts = [P[(i, j)], P[(i + 1, j)], P[(i + 1, j + 1)], P[(i, j + 1)]]
            uv = [
                (xs[i] / tile, Sarc[(i, j)] / tile), (xs[i + 1] / tile, Sarc[(i + 1, j)] / tile),
                (xs[i + 1] / tile, Sarc[(i + 1, j + 1)] / tile), (xs[i] / tile, Sarc[(i, j + 1)] / tile),
            ]
            b.poly(pts, MAT_HULL, ref=(xm, 0.0, zm), uvs=uv)
    build_object(b)


build_hull_side(1, "Hull_Port")
build_hull_side(-1, "Hull_Starboard")

# 艉封板（transom）
bT = Builder("Transom", S.EXPLODE["Transom"])
xt = S.ST_X[0]
usT = np.linspace(0.0, 1.0, 11)
half = []
for u in usT:
    y, z = sec_pt(xt, u)
    if y > 0.02:
        half.append((y, z))
outline = [(xt, y, z) for (y, z) in half] + [(xt, -y, z) for (y, z) in reversed(half)]
zmT = 0.5 * (float(hull_zk(xt)) + float(hull_zs(xt)))
bT.poly(outline, MAT_HULL, ref=(xt + 2.0, 0.0, zmT),
        uvs=[(p[1] / S.TILE_HULL, p[2] / S.TILE_HULL) for p in outline])
# 艉部装饰木线（护舷木 / 雕花板）
for zc, hh in ((1.44, 0.07), (1.62, 0.09), (1.80, 0.06)):
    yw = half_w_at(xt, 1.30) * 0.86
    bT.box(xt - 0.07, xt + 0.01, -yw, yw, zc - hh / 2, zc + hh / 2, MAT_TRIM)
build_object(bT)

# 龙骨 / 艏柱 / 艉柱
bK = Builder("Keel", S.EXPLODE["Keel"])
for x in np.arange(-5.62, 5.5, 0.55):
    x2 = min(x + 0.56, 5.52)
    bK.beam3((float(x), 0.0, float(hull_zk(x)) - 0.03), (float(x2), 0.0, float(hull_zk(x2)) - 0.03),
             0.24, 0.30, MAT_TRIM, hint=(0, 1, 0))
# 艏柱
bK.beam3((5.48, 0.0, float(hull_zk(5.48)) - 0.03), (5.95, 0.0, 0.46), 0.24, 0.32, MAT_TRIM, hint=(0, 1, 0))
bK.beam3((5.95, 0.0, 0.42), (6.25, 0.0, 2.02), 0.26, 0.22, MAT_TRIM, hint=(0, 1, 0), taper=(0.20, 0.16))
bK.box(6.08, 6.36, -0.13, 0.13, 2.00, 2.20, MAT_TRIM)
# 艉柱
bK.beam3((-5.50, 0.0, float(hull_zk(-5.5)) - 0.03), (-5.96, 0.0, 0.78), 0.26, 0.22, MAT_TRIM, hint=(0, 1, 0), taper=(0.24, 0.20))
bK.beam3((-5.96, 0.0, 0.75), (-6.04, 0.0, 2.14), 0.24, 0.20, MAT_TRIM, hint=(0, 1, 0), taper=(0.18, 0.15))
build_object(bK)


# ==========================================================================
# 2.2 内部骨架：肋板 + 水密舱壁
# ==========================================================================
bF = Builder("Frames", S.EXPLODE["Frames"])
RIBS_N = 12
for xr in S.RIB_XS:
    zc_mid = 0.5 * (float(hull_zk(xr)) + float(hull_zs(xr)))
    for sign in (1, -1):
        us_r = np.linspace(0.0, 1.0, RIBS_N)
        prev = None
        for u in us_r:
            y, z = sec_pt(xr, u)
            if y < 0.015:
                prev = None
                continue
            p_out = np.array([xr, sign * y, z])
            c = np.array([xr, 0.0, zc_mid])
            d = c - p_out
            dn = d / (float(np.linalg.norm(d)) + 1e-9)
            p_in = p_out + dn * 0.085
            cur = (p_out, p_in)
            if prev is not None:
                (o0, i0), (o1, i1) = prev, cur
                hx = 0.05
                c8 = [
                    (xr - hx, o0[1], o0[2]), (xr + hx, o0[1], o0[2]), (xr + hx, o1[1], o1[2]), (xr - hx, o1[1], o1[2]),
                    (xr - hx, i0[1], i0[2]), (xr + hx, i0[1], i0[2]), (xr + hx, i1[1], i1[2]), (xr - hx, i1[1], i1[2]),
                ]
                bF.hexa(c8, MAT_TRIM)
            prev = cur

# 水密舱壁（横舱壁板）
for xb in S.BULKHEAD_XS:
    u_d = u_at_z(xb, float(hull_zd(xb)) - 0.04)
    us_b = np.linspace(0.0, u_d, 10)
    pts_b = []
    for u in us_b:
        y, z = sec_pt(xb, u)
        if y > 0.025:
            pts_b.append((y, z))
    outline_bz = pts_b + [(-y, z) for (y, z) in reversed(pts_b)]
    hx = 0.035
    front = [(xb - hx, y, z) for (y, z) in outline_bz]
    back = [(xb + hx, y, z) for (y, z) in outline_bz]
    zm = 0.5 * (float(hull_zk(xb)) + float(hull_zd(xb)))
    uvf = [(p[1] / S.TILE_HULL, p[2] / S.TILE_HULL) for p in front]
    bF.poly(front, MAT_HULL, ref=(xb - 2.0, 0.0, zm), uvs=uvf)
    bF.poly(back, MAT_HULL, ref=(xb + 2.0, 0.0, zm), uvs=uvf)
    nn = len(outline_bz)
    for i in range(nn):
        (ya, za) = outline_bz[i]
        (yb, zb) = outline_bz[(i + 1) % nn]
        quad = [(xb - hx, ya, za), (xb + hx, ya, za), (xb + hx, yb, zb), (xb - hx, yb, zb)]
        refq = (xb, 0.5 * (ya + yb) * (0.15 if abs(ya + yb) < 1e-6 else 0.0) + (0.5 * (ya + yb)) * 0.0, zm)
        # 用外部参考点确定朝外方向：沿轮廓中点的径向外侧
        bF.poly(quad, MAT_TRIM, ref=(xb, ya * 0.2 + yb * 0.2, zm))
build_object(bF)


# ==========================================================================
# 2.3 底舱甲板（下层甲板）与主甲板
# ==========================================================================
bLD = Builder("LowerDeck", S.EXPLODE["LowerDeck"])
xs_ld = np.linspace(S.LOWER_DECK_X[0], S.LOWER_DECK_X[1], 26)
ys_ld = np.linspace(-1.0, 1.0, 7)
for i in range(len(xs_ld) - 1):
    for j in range(len(ys_ld) - 1):
        x0, x1 = xs_ld[i], xs_ld[i + 1]
        xm = 0.5 * (x0 + x1)
        hw0 = max(half_w_at(x0, S.LOWER_DECK_Z) - 0.05, 0.06)
        hw1 = max(half_w_at(x1, S.LOWER_DECK_Z) - 0.05, 0.06)
        pts, uvs = [], []
        for (xx, hw, t) in ((x0, hw0, ys_ld[j]), (x1, hw1, ys_ld[j]), (x1, hw1, ys_ld[j + 1]), (x0, hw0, ys_ld[j + 1])):
            yy = hw * t
            zz = S.LOWER_DECK_Z + 0.025 * (1.0 - t * t)
            pts.append((float(xx), float(yy), float(zz)))
            uvs.append((float(xx) / S.TILE_DECK, float(yy) / S.TILE_DECK))
        bLD.poly(pts, MAT_DECK, ref=(xm, 0.0, S.LOWER_DECK_Z - 0.6), uvs=uvs)
build_object(bLD)

bMD = Builder("MainDeck", S.EXPLODE["MainDeck"])
xs_md = np.linspace(-5.9, 5.96, 44)
ys_md = np.linspace(-1.0, 1.0, 9)
for i in range(len(xs_md) - 1):
    x0, x1 = xs_md[i], xs_md[i + 1]
    xm = 0.5 * (x0 + x1)
    hw0 = deck_hw(x0)
    hw1 = deck_hw(x1)
    for j in range(len(ys_md) - 1):
        pts, uvs = [], []
        for (xx, hw, t) in ((x0, hw0, ys_md[j]), (x1, hw1, ys_md[j]), (x1, hw1, ys_md[j + 1]), (x0, hw0, ys_md[j + 1])):
            yy = hw * t
            zz = float(hull_zd(xx)) + 0.015 + 0.05 * (1.0 - t * t)
            pts.append((float(xx), float(yy), float(zz)))
            uvs.append((float(xx) / S.TILE_DECK, float(yy) / S.TILE_DECK))
        bMD.poly(pts, MAT_DECK, ref=(xm, 0.0, float(hull_zd(xm)) - 0.5), uvs=uvs)
# 甲板边水沟护木（左右舷）
for sign in (1, -1):
    prev = None
    for x in np.linspace(-5.85, 5.9, 26):
        hw = deck_hw(x) * 0.985
        p = (float(x), float(sign * hw), float(hull_zd(x)) + 0.03)
        if prev is not None:
            bMD.rod(prev, p, 0.032, MAT_TRIM, sides=6)
        prev = p
build_object(bMD)


# ==========================================================================
# 2.4 艉楼舱室、旗杆黄旗、艏楼、栏杆、甲板属具、小艇
# ==========================================================================
def add_side_window(b: Builder, xc: float, ysign: int, yface: float, zc: float, w: float = 0.40, h: float = 0.34) -> None:
    y0, y1 = yface, yface + 0.022
    ya, yb = (y0, y1) if ysign > 0 else (-y1, -y0)
    b.box(xc - w / 2, xc + w / 2, ya, yb, zc - h / 2, zc + h / 2, MAT_GLASS)
    # 窗框
    fa, fb = yface, yface + 0.06
    ya, yb = (fa, fb) if ysign > 0 else (-fb, -fa)
    b.box(xc - w / 2 - 0.055, xc + w / 2 + 0.055, ya, yb, zc + h / 2, zc + h / 2 + 0.05, MAT_HULL)
    b.box(xc - w / 2 - 0.055, xc + w / 2 + 0.055, ya, yb, zc - h / 2 - 0.05, zc - h / 2, MAT_HULL)
    b.box(xc - w / 2 - 0.055, xc - w / 2, ya, yb, zc - h / 2, zc + h / 2, MAT_HULL)
    b.box(xc + w / 2, xc + w / 2 + 0.055, ya, yb, zc - h / 2, zc + h / 2, MAT_HULL)
    b.box(xc - 0.016, xc + 0.016, ya, yb, zc - h / 2, zc + h / 2, MAT_HULL)


def add_front_window(b: Builder, xface: float, yc: float, zc: float, w: float = 0.34, h: float = 0.34, out: int = 1) -> None:
    xa, xb = xface, xface + 0.022 if out > 0 else xface - 0.022
    b.box(min(xa, xb), max(xa, xb), yc - w / 2, yc + w / 2, zc - h / 2, zc + h / 2, MAT_GLASS)
    xf0, xf1 = (xface, xface + 0.06) if out > 0 else (xface - 0.06, xface)
    b.box(xf0, xf1, yc - w / 2 - 0.055, yc + w / 2 + 0.055, zc + h / 2, zc + h / 2 + 0.05, MAT_HULL)
    b.box(xf0, xf1, yc - w / 2 - 0.055, yc + w / 2 + 0.055, zc - h / 2 - 0.05, zc - h / 2, MAT_HULL)
    b.box(xf0, xf1, yc - w / 2 - 0.055, yc - w / 2, zc - h / 2, zc + h / 2, MAT_HULL)
    b.box(xf0, xf1, yc + w / 2, yc + w / 2 + 0.055, zc - h / 2, zc + h / 2, MAT_HULL)
    b.box(xf0, xf1, yc - 0.016, yc + 0.016, zc - h / 2, zc + h / 2, MAT_HULL)


def add_roof(b: Builder, x0: float, x1: float, hw: float, z0: float, camber: float, upturn: float, mat: int, upturn_pow: float = 5.0) -> float:
    nx, ny = 10, 6
    xc = 0.5 * (x0 + x1)
    half = 0.5 * (x1 - x0)
    P = {}
    for i in range(nx + 1):
        x = x0 + (x1 - x0) * i / nx
        for j in range(ny + 1):
            t = -1.0 + 2.0 * j / ny
            y = hw * t
            z = z0 + camber * (1.0 - t * t) + upturn * (abs(x - xc) / half) ** upturn_pow
            P[(i, j)] = (float(x), float(y), float(z))
    tile = MAT_TILE.get(mat, S.TILE_TRIM)
    for i in range(nx):
        for j in range(ny):
            pts = [P[(i, j)], P[(i + 1, j)], P[(i + 1, j + 1)], P[(i, j + 1)]]
            uvs = [(p[0] / tile, p[1] / tile) for p in pts]
            b.poly(pts, mat, ref=(xc, 0.0, z0 - 1.0), uvs=uvs)
    # 屋脊
    zr = z0 + camber + upturn + 0.02
    b.rod_chain([(x0 + 0.02, 0.0, z0 + camber + upturn * 0.35 + 0.02), (xc, 0.0, zr), (x1 - 0.02, 0.0, z0 + camber + upturn * 0.35 + 0.02)],
                0.045, MAT_TRIM, sides=7)
    # 正脊两端翘角（鸱吻）
    for (xe, sgn) in ((x0, -1.0), (x1, 1.0)):
        b.rod((xe, 0.0, z0 + camber + upturn * 0.35 + 0.02), (xe + sgn * 0.26, 0.0, zr + 0.16), 0.04, MAT_TRIM, r1=0.02, sides=6)
    # 檐口封边
    for sy in (-1.0, 1.0):
        b.rod_chain([(x0, sy * hw, z0 + upturn + 0.0), (xc, sy * hw, z0 + 0.0), (x1, sy * hw, z0 + upturn + 0.0)], 0.035, MAT_TRIM, sides=6)
    for xe in (x0, x1):
        b.rod((xe, -hw, z0 + upturn + 0.0), (xe, hw, z0 + upturn + 0.0), 0.035, MAT_TRIM, sides=6)
    return zr


# ---- 艉楼舱室 ----
bS = Builder("SternHouse", S.EXPLODE["SternHouse"])
X0, X1 = S.STERN_X0, S.STERN_X1
HY = S.STERN_HY
Z0, Z1 = S.STERN_Z0, S.STERN_Z1
T = 0.07
bS.box(X0 - 0.06, X1 + 0.06, -HY - 0.04, HY + 0.04, 1.04, Z0 + 0.08, MAT_TRIM)   # 基座 / 踢脚
bS.box(X0, X1, HY - T, HY, Z0, Z1, MAT_TRIM)                                     # 左舷壁
bS.box(X0, X1, -HY, -HY + T, Z0, Z1, MAT_TRIM)                                  # 右舷壁
bS.box(X1 - T, X1, -HY + T, HY - T, Z0, Z1, MAT_TRIM)                            # 前壁（朝艏）
bS.box(X0, X0 + T, -HY + T, HY - T, Z0, Z1, MAT_TRIM)                            # 后壁（朝艉）
# 角柱与腰线
for (xc_, yc_) in ((X0, HY), (X1, HY), (X0, -HY), (X1, -HY)):
    y0c, y1c = sorted((yc_ - 0.07, yc_ + 0.07))
    x0c, x1c = sorted((xc_ - 0.07, xc_ + 0.09 if xc_ == X1 else xc_ + 0.07))
    bS.box(x0c, x1c, y0c, y1c, Z0 - 0.02, Z1 + 0.03, MAT_HULL)
for zc_, hh in ((Z0 + 0.06, 0.09), (Z1 - 0.05, 0.10)):
    bS.box(X0 - 0.02, X1 + 0.02, HY - 0.02, HY + 0.035, zc_ - hh / 2, zc_ + hh / 2, MAT_HULL)
    bS.box(X0 - 0.02, X1 + 0.02, -HY - 0.035, -HY + 0.02, zc_ - hh / 2, zc_ + hh / 2, MAT_HULL)
    bS.box(X1 - 0.025, X1 + 0.035, -HY - 0.02, HY + 0.02, zc_ - hh / 2, zc_ + hh / 2, MAT_HULL)
# 侧窗（左右各 3 扇）、前窗、后窗
for xc_ in (-5.27, -4.70, -4.13):
    add_side_window(bS, xc_, 1, HY, 1.76, 0.40, 0.34)
    add_side_window(bS, xc_, -1, HY, 1.76, 0.40, 0.34)
for yc_ in (-0.60, 0.60):
    add_front_window(bS, X1, yc_, 1.76, 0.32, 0.34, out=1)
# 前门（双扇木门 + 门框 + 铁门环）
bS.box(X1, X1 + 0.02, -0.24, 0.24, Z0, Z0 + 0.82, MAT_HULL)
bS.box(X1, X1 + 0.055, -0.32, -0.24, Z0, Z0 + 0.90, MAT_TRIM)
bS.box(X1, X1 + 0.055, 0.24, 0.32, Z0, Z0 + 0.90, MAT_TRIM)
bS.box(X1, X1 + 0.055, -0.32, 0.32, Z0 + 0.84, Z0 + 0.92, MAT_TRIM)
bS.box(X1 + 0.02, X1 + 0.04, -0.012, 0.012, Z0 + 0.04, Z0 + 0.80, MAT_IRON)
for ys_ in (-0.09, 0.09):
    bS.box(X1 + 0.02, X1 + 0.045, ys_ - 0.03, ys_ + 0.03, Z0 + 0.34, Z0 + 0.42, MAT_IRON)
# 后窗（朝艉）
add_front_window(bS, X0, 0.0, 1.76, 0.42, 0.30, out=-1)
# 屋顶
add_roof(bS, X0 - 0.26, X1 + 0.28, HY + 0.20, S.STERN_ROOF_Z, 0.08, 0.13, MAT_HULL)
# 艉部灯笼 ×2（挂在艉楼两角）
for sgn in (1, -1):
    bS.rod((X0 + 0.05, sgn * (HY + 0.03), 2.14), (X0 - 0.22, sgn * 0.86, 2.14), 0.025, MAT_TRIM, sides=6)
    lx, ly = X0 - 0.24, sgn * 0.86
    top, bot = 2.02, 1.72
    bS.rod((lx, ly, bot), (lx, ly, top), 0.085, MAT_LANTERN, r1=0.07, sides=8)
    bS.rod((lx, ly, top), (lx, ly, top + 0.06), 0.105, MAT_TRIM, r1=0.05, sides=8)
    bS.rod((lx, ly, bot - 0.05), (lx, ly, bot), 0.09, MAT_TRIM, r1=0.06, sides=8)
    bS.rod((lx, ly, top + 0.06), (lx, ly, 2.14), 0.018, MAT_IRON, sides=5)
build_object(bS)

# ---- 旗杆与黄旗 ----
bP = Builder("Pennant", S.EXPLODE["Pennant"])
sx_ = -6.02
bP.rod((sx_, 0.0, 1.40), (sx_, 0.0, 3.74), 0.038, MAT_TRIM, r1=0.022, sides=7)
bP.rod((sx_, 0.0, 3.74), (sx_, 0.0, 3.90), 0.03, MAT_TRIM, r1=0.008, sides=6)
f_x0, f_x1 = sx_, sx_ - 0.66
f_z0, f_z1 = 3.12, 3.58
nxf, nzf = 6, 3
FP = {}
for i in range(nxf + 1):
    t = i / nxf
    x = f_x0 + (f_x1 - f_x0) * t
    for j in range(nzf + 1):
        v = j / nzf
        z = f_z0 + (f_z1 - f_z0) * v - 0.11 * t * t
        y = 0.06 * math.sin(t * 5.2 - 0.4) * t + 0.015 * math.sin(v * 3.0 + t * 2.0)
        FP[(i, j)] = (float(x), float(y), float(z))
fref = (-6.3, -3.0, 3.35)
for i in range(nxf):
    for j in range(nzf):
        bP.poly([FP[(i, j)], FP[(i + 1, j)], FP[(i + 1, j + 1)], FP[(i, j + 1)]], MAT_FLAG_Y, ref=fref)
# 旗缘红边（上下各一道）
for j, dz in ((0, 0.0), (nzf, 0.0)):
    for i in range(nxf):
        q = [FP[(i, j)], FP[(i + 1, j)]]
        q2 = [(p[0], p[1], p[2] + 0.035) for p in q]
        bP.poly([q[0], q[1], q2[1], q2[0]], MAT_FLAG_R, ref=fref)
build_object(bP)


# ---- 艏楼 ----
bC = Builder("Forecastle", S.EXPLODE["Forecastle"])
xs_fc = np.linspace(S.FORE_DECK_X0, 5.93, 14)
ys_fc = np.linspace(-1.0, 1.0, 7)
FORE_UP = 0.20
for i in range(len(xs_fc) - 1):
    for j in range(len(ys_fc) - 1):
        pts, uvs = [], []
        for (xx, t) in ((xs_fc[i], ys_fc[j]), (xs_fc[i + 1], ys_fc[j]), (xs_fc[i + 1], ys_fc[j + 1]), (xs_fc[i], ys_fc[j + 1])):
            zdeck = float(hull_zd(xx)) + FORE_UP
            hw = max(half_w_at(xx, zdeck) - 0.03, 0.05)
            yy = hw * t
            zz = zdeck + 0.03 * (1.0 - t * t)
            pts.append((float(xx), float(yy), float(zz)))
            uvs.append((float(xx) / S.TILE_DECK, float(yy) / S.TILE_DECK))
        xm = 0.5 * (xs_fc[i] + xs_fc[i + 1])
        bC.poly(pts, MAT_DECK, ref=(xm, 0.0, float(hull_zd(xm)) - 0.3), uvs=uvs)
# 艏楼台阶立面（横舱壁）
xstep = S.FORE_DECK_X0
hw_step = deck_hw(xstep)
bC.box(xstep - 0.04, xstep + 0.03, -hw_step, hw_step, float(hull_zd(xstep)) - 0.03, float(hull_zd(xstep)) + FORE_UP + 0.02, MAT_TRIM)
# 艏楼小舱室
cx0, cx1, chy, ch = S.FORE_CABIN
zc0 = float(hull_zd(0.5 * (cx0 + cx1))) + FORE_UP + 0.01
ch = min(ch, 0.56)
zc1 = zc0 + ch
t = 0.06
bC.box(cx0, cx1, chy - t, chy, zc0, zc1, MAT_TRIM)
bC.box(cx0, cx1, -chy, -chy + t, zc0, zc1, MAT_TRIM)
bC.box(cx1 - t, cx1, -chy + t, chy - t, zc0, zc1, MAT_TRIM)
bC.box(cx0, cx0 + t, -chy + t, chy - t, zc0, zc1, MAT_TRIM)
for (xc_, yc_) in ((cx0, chy), (cx1, chy), (cx0, -chy), (cx1, -chy)):
    bC.box(xc_ - 0.055, xc_ + 0.065, yc_ - 0.055, yc_ + 0.055, zc0 - 0.02, zc1 + 0.02, MAT_HULL)
add_roof(bC, cx0 - 0.16, cx1 + 0.16, chy + 0.16, zc1 + 0.02, 0.05, 0.10, MAT_HULL, upturn_pow=4.0)
# 舱室侧窗与正面门窗
for ysign in (1, -1):
    for xc_ in (cx0 + 0.30, cx0 + 0.72):
        add_side_window(bC, xc_, ysign, chy, zc0 + ch * 0.58, 0.28, 0.20)
bC.box(cx1, cx1 + 0.02, -0.17, 0.17, zc0, zc0 + ch * 0.80, MAT_HULL)
# 绞盘
xw = 5.32
zw = float(hull_zd(xw)) + FORE_UP + 0.025
bC.rod((xw, -0.74, zw + 0.30), (xw, 0.74, zw + 0.30), 0.115, MAT_TRIM, sides=10)
for ys_ in (-0.74, 0.74):
    bC.rod((xw, ys_ - 0.03, zw + 0.30), (xw, ys_ + 0.03, zw + 0.30), 0.16, MAT_HULL, sides=10)
    bC.box(xw - 0.09, xw + 0.09, ys_ - 0.07, ys_ + 0.07, zw, zw + 0.30, MAT_TRIM)
for a in (0.0, math.pi / 4, math.pi / 2, 3 * math.pi / 4):
    dxw, dyw = 0.42 * math.cos(a), 0.42 * math.sin(a)
    bC.rod((xw - dxw, -dyw, zw + 0.30), (xw + dxw, dyw, zw + 0.30), 0.028, MAT_TRIM, sides=6)
build_object(bC)


# ---- 舷侧栏杆（左右分开，随船壳外张） ----
def build_railing(sign: int, name: str) -> None:
    b = Builder(name, S.EXPLODE[name], smooth=True)
    xs_p = np.arange(-5.52, 5.76, 0.72)
    top_pts = []
    for x in xs_p:
        yb = sec_pt(x, 1.0)[0] * 0.948 * sign
        zb = float(hull_zs(x)) - 0.01
        zt = zb + 0.42
        b.rod((float(x), float(yb), zb), (float(x), float(yb), zt), 0.034, MAT_TRIM, r1=0.028, sides=7)
        b.rod((float(x), float(yb), zt), (float(x), float(yb), zt + 0.055), 0.048, MAT_TRIM, r1=0.036, sides=7)
        top_pts.append((float(x), float(yb), zt + 0.03))
    for i in range(len(top_pts) - 1):
        b.rod(top_pts[i], top_pts[i + 1], 0.036, MAT_TRIM, sides=7)
        mid0 = (top_pts[i][0], top_pts[i][1], top_pts[i][2] - 0.21)
        mid1 = (top_pts[i + 1][0], top_pts[i + 1][1], top_pts[i + 1][2] - 0.21)
        b.rod(mid0, mid1, 0.022, MAT_TRIM, sides=6)
    build_object(b)


build_railing(1, "Railing_Port")
build_railing(-1, "Railing_Starboard")

# ---- 甲板属具：绞缆盘 / 舱口格栅 / 缆桩 ----
bD = Builder("DeckFittings", S.EXPLODE["DeckFittings"])
# 绞缆盘（capstan）
xc_, yc_ = 1.30, 0.0
zd_ = deck_z(xc_)
bD.rod((xc_, yc_, zd_), (xc_, yc_, zd_ + 0.34), 0.20, MAT_TRIM, r1=0.155, sides=12)
bD.rod((xc_, yc_, zd_ + 0.34), (xc_, yc_, zd_ + 0.42), 0.19, MAT_HULL, r1=0.17, sides=12)
for a in (0.0, math.pi / 4, math.pi / 2, 3 * math.pi / 4):
    dxw, dyw = 0.40 * math.cos(a), 0.40 * math.sin(a)
    bD.rod((xc_ - dxw, yc_ - dyw, zd_ + 0.30), (xc_ + dxw, yc_ + dyw, zd_ + 0.30), 0.026, MAT_TRIM, sides=6)

# 货舱口格栅
hx0, hx1, hy_ = -2.45, -1.25, 0.52
zh = deck_z(0.5 * (hx0 + hx1))
for (ax0, ax1, ay0, ay1) in ((hx0 - 0.07, hx1 + 0.07, hy_, hy_ + 0.07), (hx0 - 0.07, hx1 + 0.07, -hy_ - 0.07, -hy_),
                              (hx0 - 0.07, hx0, -hy_, hy_), (hx1, hx1 + 0.07, -hy_, hy_)):
    bD.box(ax0, ax1, ay0, ay1, zh, zh + 0.09, MAT_TRIM)
for k in range(5):
    yy = -hy_ + k * (2 * hy_ / 4)
    bD.box(hx0, hx1, yy - 0.026, yy + 0.026, zh + 0.055, zh + 0.08, MAT_TRIM)
for k in range(7):
    xx = hx0 + k * (hx1 - hx0) / 6
    bD.box(xx - 0.022, xx + 0.022, -hy_, hy_, zh + 0.075, zh + 0.095, MAT_DECK)

# 缆桩（前后各一对）
for xb_, hyb in ((2.55, 0.66), (-3.02, 0.72)):
    hw = deck_hw(xb_)
    zb_ = deck_z(xb_)
    for sgn in (1, -1):
        yb_ = sgn * (min(hyb, hw - 0.28))
        bD.rod((xb_, yb_, zb_), (xb_, yb_, zb_ + 0.30), 0.06, MAT_TRIM, r1=0.05, sides=8)
        bD.rod((xb_, yb_, zb_ + 0.30), (xb_, yb_, zb_ + 0.35), 0.075, MAT_TRIM, r1=0.05, sides=8)
        bD.rod((xb_, yb_ - 0.16, zb_ + 0.21), (xb_, yb_ + 0.16, zb_ + 0.21), 0.035, MAT_TRIM, sides=6)
build_object(bD)


# ---- 甲板小艇（舱面舢板） ----
bB = Builder("ShipBoat", S.EXPLODE["ShipBoat"], smooth=True)
BOAT_OX, BOAT_OY = 2.55, 0.20
BOAT_OZ = deck_z(BOAT_OX) + 0.105
bx_tab = np.linspace(-0.115, 0.115, 9)     # 局部半长 0.115? → 实际局部坐标以 -0.68..0.68
loc_x = np.linspace(-0.68, 0.68, 11)
loc_u = np.linspace(0.0, 1.0, 7)


def boat_sec(xl, u):
    r = min(abs(xl) / 0.68, 1.0)
    bb = 0.215 * (1.0 - r ** 1.9) + 0.035
    zk = -0.105 + 0.085 * r ** 2
    zs = 0.135 + 0.075 * r ** 2
    y = bb * (u ** 1.25)
    z = zk + (zs - zk) * (1.0 - (1.0 - u) ** 1.55)
    return y, z


for sign in (1, -1):
    for i in range(len(loc_x) - 1):
        for j in range(len(loc_u) - 1):
            pts = []
            for (xl, t) in ((loc_x[i], loc_u[j]), (loc_x[i + 1], loc_u[j]), (loc_x[i + 1], loc_u[j + 1]), (loc_x[i], loc_u[j + 1])):
                y, z = boat_sec(xl, t)
                pts.append((BOAT_OX + float(xl), BOAT_OY + sign * float(y), BOAT_OZ + float(z)))
            xm = BOAT_OX + 0.5 * (loc_x[i] + loc_x[i + 1])
            bB.poly(pts, MAT_HULL, ref=(xm, BOAT_OY, BOAT_OZ + 0.02))
# 舷边护木与横座板
for sign in (1, -1):
    bB.rod_chain([(BOAT_OX + float(xl), BOAT_OY + sign * float(boat_sec(xl, 1.0)[0]), BOAT_OZ + float(boat_sec(xl, 1.0)[1]))
                  for xl in loc_x], 0.022, MAT_TRIM, sides=6)
for xl_t in (-0.32, 0.0, 0.32):
    bb = 0.215 * (1.0 - (abs(xl_t) / 0.68) ** 1.9) + 0.035
    zt = 0.09
    bB.box(BOAT_OX + xl_t - 0.045, BOAT_OX + xl_t + 0.045, BOAT_OY - bb + 0.02, BOAT_OY + bb - 0.02, BOAT_OZ + zt, BOAT_OZ + zt + 0.025, MAT_DECK)
build_object(bB)


# ==========================================================================
# 2.5 三桅（桅杆 + 铁箍 + 桅顶旗 + 索具）
# ==========================================================================
def build_mast(key: str) -> None:
    m = S.MASTS[key]
    name = f"Mast_{key}"
    b = Builder(name, S.EXPLODE[name], smooth=True)
    x = m["x"]
    z0, z1 = m["z0"], m["z1"]
    r0, r1 = m["r0"], m["r1"]
    # 桅杆（三段渐缩）
    z_a = z0 + (z1 - z0) * 0.45
    z_b = z0 + (z1 - z0) * 0.80
    ra = r0 + (r1 - r0) * 0.45
    rb = r0 + (r1 - r0) * 0.80
    b.rod((x, 0.0, z0), (x, 0.0, z_a), r0, MAT_TRIM, r1=ra, sides=10)
    b.rod((x, 0.0, z_a), (x, 0.0, z_b), ra, MAT_TRIM, r1=rb, sides=10)
    b.rod((x, 0.0, z_b), (x, 0.0, z1), rb, MAT_TRIM, r1=r1, sides=10)
    # 铁箍
    for zc in np.linspace(z0 + 0.55, z1 - 0.45, 5):
        rr = r0 + (r1 - r0) * (zc - z0) / (z1 - z0)
        b.rod((x, 0.0, float(zc) - 0.035), (x, 0.0, float(zc) + 0.035), float(rr) + 0.013, MAT_IRON, sides=10)
    # 桅顶 / 桅冠
    b.rod((x, 0.0, z1), (x, 0.0, z1 + 0.16), 0.055, MAT_TRIM, r1=0.03, sides=8)
    b.rod((x, 0.0, z1 + 0.16), (x, 0.0, z1 + 0.30), 0.03, MAT_TRIM, r1=0.006, sides=6)
    # 桅顶三角牙旗（红）
    fz0, fz1 = z1 - 0.02, z1 + 0.26
    tip = (x - 0.55, 0.0, z1 + 0.02)
    b.poly([(x, 0.02, fz1), (x, 0.02, fz0), tip], MAT_FLAG_R, ref=(x - 0.2, -1.0, z1 + 0.1))
    # 索具（缆绳）：前支索 / 后支索 / 左右舷侧支索 ×2
    rope_r = 0.015
    if key == "Fore":
        b.rod((x, 0.0, z1 - 0.22), (5.98, 0.0, 1.99), rope_r, MAT_ROPE, sides=5)
        b.rod((x, 0.0, z1 - 0.30), (-0.35, 0.0, 3.60), rope_r, MAT_ROPE, sides=5)
    elif key == "Main":
        b.rod((x, 0.0, z1 - 0.24), (3.35, 0.0, 3.55), rope_r, MAT_ROPE, sides=5)
        b.rod((x, 0.0, z1 - 0.20), (-5.70, 0.0, 2.20), rope_r, MAT_ROPE, sides=5)
    else:
        b.rod((x, 0.0, z1 - 0.22), (-0.35, 0.0, 3.15), rope_r, MAT_ROPE, sides=5)
        b.rod((x, 0.0, z1 - 0.18), (-5.98, 0.0, 2.36), rope_r, MAT_ROPE, sides=5)
    for sgn in (1, -1):
        for dxs in (0.62, -0.62):
            xs_ = x + dxs
            if xs_ < S.ST_X[0] + 0.1:
                xs_ = S.ST_X[0] + 0.1
            yg = sec_pt(xs_, 1.0)[0] * 0.92
            zg = float(hull_zs(xs_)) + 0.03
            b.rod((x, sgn * 0.06, z1 - 0.58), (float(xs_), float(sgn * yg), float(zg)), rope_r, MAT_ROPE, sides=5)
            # 绳梯横档（少量）
            if dxs > 0:
                p0 = np.array([x, sgn * 0.06, z1 - 0.58])
                p1 = np.array([float(xs_), float(sgn * yg), float(zg)])
                for tt in (0.35, 0.55, 0.75):
                    pm = p0 + (p1 - p0) * tt
                    b.rod(pm + np.array([0.0, 0.0, 0.0]), pm + np.array([-0.16, 0.0, 0.03]), 0.012, MAT_ROPE, sides=5)
    build_object(b)


for _k in ("Fore", "Main", "Mizzen"):
    build_mast(_k)


# ==========================================================================
# 2.6 竹篾硬帆（帆面 + 横向竹撑道 + 桁 / 缆绳）
# ==========================================================================
def build_sail(key: str) -> None:
    c = S.SAILS[key]
    m = S.MASTS[key]
    name = f"Sail_{key}"
    b = Builder(name, S.EXPLODE[name], smooth=True)
    xc, yp = c["xc"], c["y"]
    zb, zt = c["zb"], c["zt"]
    wb, wt = c["wb"], c["wt"]
    nb, belly = c["nb"], c["belly"]
    tile = S.TILE_SAIL

    def sail_pt(u: float, v: float):
        w = wb + (wt - wb) * (v ** 0.92)
        x = xc + u * w / 2.0 - 0.05 * v
        y = yp + belly * math.sin(math.pi * v) * (1.0 - 0.88 * u * u) + 0.012 * math.sin(u * 5.0 + v * 4.0)
        z = zb + (zt - zb) * v
        return (float(x), float(y), float(z)), w, (float(z))

    nu, nv = 8, nb * 2
    refp = (xc, yp - 5.0, 0.5 * (zb + zt))
    for i in range(nu):
        for j in range(nv):
            u0 = -1.0 + 2.0 * i / nu
            u1 = -1.0 + 2.0 * (i + 1) / nu
            v0 = j / nv
            v1 = (j + 1) / nv
            p00, w0, z0_ = sail_pt(u0, v0)
            p10, w0b, _ = sail_pt(u1, v0)
            p11, w1, _ = sail_pt(u1, v1)
            p01, w1b, _ = sail_pt(u0, v1)
            uvs = [((u0 * 0.5 + 0.5) * w0 / tile, z0_ / tile), ((u1 * 0.5 + 0.5) * w0b / tile, z0_ / tile),
                   ((u1 * 0.5 + 0.5) * w1 / tile, (zb + (zt - zb) * v1) / tile), ((u0 * 0.5 + 0.5) * w1b / tile, (zb + (zt - zb) * v1) / tile)]
            b.poly([p00, p10, p11, p01], MAT_SAIL, ref=refp, uvs=uvs)
    # 横向竹撑道（底 / 顶为加粗桁木）
    for j in range(nb + 1):
        v = j / nb
        is_end = j in (0, nb)
        rr = 0.052 if is_end else 0.024
        mat_b = MAT_TRIM if is_end else MAT_BAMBOO
        samples = 9 if is_end else 7
        ext = 0.05 if is_end else 0.0
        pts = []
        for k in range(samples):
            u = -1.0 + 2.0 * k / (samples - 1)
            uu = u * (1.0 + ext)
            p, w, z = sail_pt(max(-1.08, min(1.08, uu)), v)
            pts.append(p)
        for k in range(len(pts) - 1):
            b.rod(pts[k], pts[k + 1], rr, mat_b, sides=6)
        # 撑道与帆面的系绳（各一道暗色小环，简化为短棒）
        if not is_end:
            for u in (-0.72, 0.0, 0.72):
                p, w, z = sail_pt(u, v)
                b.rod((p[0], p[1] - 0.025, p[2]), (p[0], p[1] + 0.025, p[2]), 0.03, MAT_ROPE, sides=5)
    # 帆脚索：两角到下风舷甲板
    zp = deck_z(m["x"]) + 0.16
    for sgn in (-1.06, 1.06):
        p, w, z = sail_pt(sgn, 0.0)
        anchor = (m["x"] - 0.55, 0.0, zp)
        b.rod((p[0], p[1], p[2]), anchor, 0.014, MAT_ROPE, sides=5)
    build_object(b)


for _k in ("Fore", "Main", "Mizzen"):
    build_sail(_k)


# ==========================================================================
# 2.7 舵（舵叶 + 舵柄）、船首石锚
# ==========================================================================
bR = Builder("Rudder", S.EXPLODE["Rudder"])
bR.box(-6.62, -6.08, -0.058, 0.058, -1.12, 1.38, MAT_HULL)
for zc in (-0.92, 0.12, 1.16):
    bR.box(-6.635, -6.065, -0.07, 0.07, zc - 0.028, zc + 0.028, MAT_IRON)
bR.rod((-6.065, 0.0, -1.12), (-6.065, 0.0, 1.46), 0.06, MAT_TRIM, r1=0.05, sides=8)  # 舵杆
bR.rod((-6.06, 0.0, 1.34), (-5.14, 0.0, 1.52), 0.048, MAT_TRIM, r1=0.036, sides=7)  # 大舵柄
bR.box(-6.16, -5.98, -0.085, 0.085, 1.28, 1.42, MAT_TRIM)
build_object(bR)

bA = Builder("Anchors", S.EXPLODE["Anchors"])
for sgn in (1, -1):
    ay = sgn * 1.03
    ax_, az_ = 5.26, 1.26
    bA.rod((ax_, ay, az_), (ax_ + 0.16, ay, 0.46), 0.048, MAT_IRON, r1=0.038, sides=7)   # 锚干
    bA.rod((ax_ - 0.04, ay - 0.28, az_ - 0.06), (ax_ - 0.04, ay + 0.28, az_ - 0.06), 0.04, MAT_IRON, sides=7)  # 锚担
    bA.rod((ax_ + 0.16, ay, 0.48), (ax_ - 0.10, ay, 0.72), 0.04, MAT_IRON, sides=6)       # 锚臂
    bA.rod((ax_ + 0.16, ay, 0.48), (ax_ + 0.42, ay, 0.72), 0.04, MAT_IRON, sides=6)
    bA.rod((ax_ - 0.12, ay, 0.74), (ax_ - 0.02, ay, 0.64), 0.035, MAT_IRON, sides=6)      # 锚爪
    bA.rod((ax_ + 0.44, ay, 0.74), (ax_ + 0.34, ay, 0.64), 0.035, MAT_IRON, sides=6)
    # 锚环与锚缆
    bA.rod((ax_, ay, az_ + 0.02), (ax_, ay, az_ + 0.10), 0.055, MAT_IRON, sides=7)
    yg = sec_pt(5.55, 1.0)[0] * 0.93
    zg = float(hull_zs(5.55)) + 0.06
    bA.rod((ax_, ay, az_ + 0.10), (5.55, sgn * yg, zg), 0.016, MAT_ROPE, sides=5)
build_object(bA)


# ==========================================================================
# 3. 统计、摄影棚预览渲染
# ==========================================================================
all_v = np.array([v for o in PARTS for v in [tuple(o.matrix_world @ vv.co) for vv in o.data.vertices]], dtype=np.float64)
BB_MIN = all_v.min(axis=0)
BB_MAX = all_v.max(axis=0)
BB_SIZE = BB_MAX - BB_MIN
CX = 0.5 * (BB_MIN[0] + BB_MAX[0])
CY = 0.5 * (BB_MIN[1] + BB_MAX[1])
CZ = 0.5 * (BB_MIN[2] + BB_MAX[2])
TOTAL_TRIS = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in PARTS)
TOTAL_VERTS = sum(len(o.data.vertices) for o in PARTS)
print(f"[ship] bbox pre min={np.round(BB_MIN, 3).tolist()} max={np.round(BB_MAX, 3).tolist()} size={np.round(BB_SIZE, 3).tolist()} tris={TOTAL_TRIS} verts={TOTAL_VERTS}")

# ---- 摄影棚环境 ----
def make_world(name: str, color, strength: float):
    w = bpy.data.worlds.new(name)
    w.use_nodes = True
    nt = w.node_tree
    bg = None
    for nd in nt.nodes:
        if nd.type == "BACKGROUND":
            bg = nd
            break
    if bg is None:
        bg = nt.nodes.new("ShaderNodeBackground")
        out = nt.nodes.new("ShaderNodeOutputWorld")
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    bg.inputs["Color"].default_value = (*color, 1.0)
    bg.inputs["Strength"].default_value = strength
    return w


world_studio = make_world("WORLD_ShipStudio", (0.012, 0.026, 0.038), 0.62)
scene.world = world_studio

GROUND_Z = float(BB_MIN[2]) - 0.005
mat_ground = bpy.data.materials.new("MAT_StudioGround")
mat_ground.use_nodes = True
gbsdf = next(n for n in mat_ground.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
gbsdf.inputs["Base Color"].default_value = (0.020, 0.030, 0.038, 1.0)
gbsdf.inputs["Roughness"].default_value = 0.50
if "Emission Color" in gbsdf.inputs:
    gbsdf.inputs["Emission Color"].default_value = (0.006, 0.012, 0.018, 1.0)
    gbsdf.inputs["Emission Strength"].default_value = 1.0
gm = bpy.data.meshes.new("StudioGround")
gv = [(-200, -200, GROUND_Z), (200, -200, GROUND_Z), (200, 200, GROUND_Z), (-200, 200, GROUND_Z)]
gm.from_pydata(gv, [], [(0, 1, 2, 3)])
gm.update()
gobj = bpy.data.objects.new("StudioGround", gm)
gobj.data.materials.append(mat_ground)
col_studio.objects.link(gobj)

studio_objs = [gobj]
studio_objs.append(add_area_light("LGT_Key", (10.5, -13.5, 11.0), (0.0, 0.0, 1.6), 9600.0, (1.0, 0.945, 0.86), 8.0, col_studio))
studio_objs.append(add_area_light("LGT_Fill", (-12.0, -10.0, 5.5), (-0.5, 0.0, 1.6), 3200.0, (0.66, 0.80, 1.0), 10.0, col_studio))
studio_objs.append(add_area_light("LGT_Rim", (-4.0, 12.0, 8.5), (-0.5, 0.0, 2.6), 6200.0, (0.95, 0.82, 0.62), 6.0, col_studio))
studio_objs.append(add_area_light("LGT_Top", (2.0, 1.0, 13.0), (0.0, 0.0, 2.0), 3600.0, (0.80, 0.92, 1.0), 9.0, col_studio))

cam_data = bpy.data.cameras.new("CAM_ShipStudio")
cam = bpy.data.objects.new("CAM_ShipStudio", cam_data)
col_studio.objects.link(cam)
scene.camera = cam
cam_data.lens = 50.0
cam_data.clip_end = 600.0
cam.location = Vector((11.6, -19.4, 6.3))
look_at(cam, (-0.25, 0.0, 1.15))

if not SKIP_HERO:
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    HERO_PNG.parent.mkdir(parents=True, exist_ok=True)
    setup_cycles(scene, 960 if QUICK else 1280, 720 if QUICK else 960, samples=28 if QUICK else 72, exposure=0.30)
    render_still(scene, HERO_PNG)
    print("[ship] hero ->", HERO_PNG)

if not SKIP_DETAIL:
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    cam.location = Vector((-10.4, -8.2, 3.35))
    cam_data.lens = 55.0
    look_at(cam, (-3.7, 0.0, 2.15))
    setup_cycles(scene, 960 if QUICK else 1280, 680 if QUICK else 880, samples=24 if QUICK else 64, exposure=0.32)
    render_still(scene, DETAIL_PNG)
    print("[ship] detail ->", DETAIL_PNG)

# ==========================================================================
# 4. 三视图线稿（正交相机 + Freestyle + 纯白发光覆盖材质）
# ==========================================================================
if not SKIP_LINE:
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    vl = bpy.context.view_layer
    for obj in studio_objs:
        obj.hide_render = True

    world_white = make_world("WORLD_ShipLineArt", (1.0, 1.0, 1.0), 1.0)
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
        fs.crease_angle = math.radians(148.0)
    except Exception as exc:  # pragma: no cover
        print("[ship] crease_angle not set:", exc)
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
    ls.linestyle.thickness = 1.7
    ls.linestyle.alpha = 1.0
    if hasattr(scene.render, "line_thickness_mode"):
        scene.render.line_thickness_mode = "ABSOLUTE"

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

    line_cam_data = bpy.data.cameras.new("CAM_ShipOrtho")
    line_cam_data.type = "ORTHO"
    line_cam_data.clip_start = 0.1
    line_cam_data.clip_end = 500.0
    line_cam = bpy.data.objects.new("CAM_ShipOrtho", line_cam_data)
    col_studio.objects.link(line_cam)
    scene.camera = line_cam

    K = S.K_PX

    def render_view(loc, rot, res, filepath) -> None:
        line_cam.location = Vector(loc)
        line_cam.rotation_euler = rot
        line_cam_data.ortho_scale = max(res) / K
        scene.render.resolution_x, scene.render.resolution_y = res
        render_still(scene, filepath)
        print("[ship] line ->", filepath)

    # 正视图：自 -Y 看向 +Y（右舷侧视，图右为船艏）
    render_view((CX, -40.0, CZ), (math.pi / 2.0, 0.0, 0.0), S.FRONT["res"], LINE_FRONT)
    # 侧视图：自 +X 看向 -X（艏向，图右为左舷）
    render_view((40.0, CY, CZ), (math.pi / 2.0, 0.0, math.pi / 2.0), S.SIDE["res"], LINE_SIDE)
    # 俯视图：自 +Z 向下（图右为船艏，图上方为左舷）
    render_view((CX, CY, 40.0), (0.0, 0.0, 0.0), S.TOP["res"], LINE_TOP)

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
    cam.location = Vector((11.6, -19.4, 6.3))
    cam_data.lens = 50.0
    look_at(cam, (-0.25, 0.0, 1.15))
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960

# ==========================================================================
# 5. 居中（包围盒中心 → 原点）后导出 GLB、保存工程、统计
# ==========================================================================
shift = np.array([-CX, -CY, -CZ], dtype=np.float64)
if not SKIP_EXPORT:
    for obj in PARTS:
        for vv in obj.data.vertices:
            vv.co.x += float(shift[0])
            vv.co.y += float(shift[1])
            vv.co.z += float(shift[2])
        obj.data.update()
    OUT_GLB.parent.mkdir(parents=True, exist_ok=True)
    export_glb(OUT_GLB, PARTS, extras=True)
    bpy.context.preferences.filepaths.save_version = 0
    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND), copy=False)
    print("[ship] saved:", OUT_BLEND)


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT)).replace("\\", "/") if p.exists() else ""


part_stats = []
for o in PARTS:
    tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
    part_stats.append({
        "name": o.name,
        "explode_three": [float(v) for v in o["explode"]],
        "verts": len(o.data.vertices),
        "tris": int(tris),
        "materials": [m.name for m in o.data.materials],
    })

stats = {
    "code": CODE,
    "name": "宋代明州神舟",
    "bbox_pre": {"min": [round(float(v), 4) for v in BB_MIN], "max": [round(float(v), 4) for v in BB_MAX]},
    "center_pre": [round(float(CX), 4), round(float(CY), 4), round(float(CZ), 4)],
    "dimensions_m": {
        "length": round(float(BB_SIZE[0]), 3),
        "beam": round(float(BB_SIZE[1]), 3),
        "height": round(float(BB_SIZE[2]), 3),
        "hull_length": round(S.ST_X[-1] - S.ST_X[0], 3),
        "hull_beam": round(S.MAX_BEAM_HALF * 2, 3),
        "draft_below_waterline": round(-float(S.ST_ZK[5]), 3),
        "mast_main_top": S.MASTS["Main"]["z1"],
    },
    "mesh": {"objects": len(PARTS), "verts": int(TOTAL_VERTS), "tris": int(TOTAL_TRIS)},
    "parts": part_stats,
    "line": {
        "k_px": S.K_PX,
        "front": {"res": list(S.FRONT["res"]), "cx": round(float(CX), 4), "cz": round(float(CZ), 4)},
        "side": {"res": list(S.SIDE["res"]), "cy": round(float(CY), 4), "cz": round(float(CZ), 4)},
        "top": {"res": list(S.TOP["res"]), "cx": round(float(CX), 4), "cy": round(float(CY), 4)},
    },
    "files": {
        "glb": rel(OUT_GLB),
        "glb_bytes": OUT_GLB.stat().st_size if OUT_GLB.exists() else 0,
        "blend": rel(OUT_BLEND),
        "hero": rel(HERO_PNG),
        "detail": rel(DETAIL_PNG),
        "line_front": rel(LINE_FRONT),
        "line_side": rel(LINE_SIDE),
        "line_top": rel(LINE_TOP),
    },
}
OUT_STATS.parent.mkdir(parents=True, exist_ok=True)
OUT_STATS.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
print("[ship] stats ->", OUT_STATS)
print("[ship] DONE")
