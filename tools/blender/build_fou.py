# -*- coding: utf-8 -*-
"""战国·羽人划船纹青铜缶（CN01）Blender 建模、GLB 导出、预览与三视图线稿。

设计原则（面向 Web 端性能）：
    基础形体用轻量几何：器身/盖/盖钮/双铺首衔环 由旋成体与低面数椭球/圆环组成（约 1.9 万三角面）；
    纹饰全部走贴图：弦纹凹槽 + 四组羽人划船纹 + 四条鱼纹绘进 2048×1024 的 baseColor + Normal 贴图
    （由 tools/blender/make_fou_textures.py 生成），不刻进几何。整件文物只有 1 个材质、1 个网格。
    三视图线稿渲染时，临时生成一份“纹饰线框”对象（只在线稿阶段可见，不进 GLB/.blend 成品）。

实测尺寸（米，1 Blender 单位 = 1 m）：
    通高 0.378（37.8 cm，含盖钮）    口径 0.236（23.6 cm，盖下口沿）
    腹径 0.505（50.5 cm，鼓腹）      底径 0.255（25.5 cm，外撇圈足）
    含双铺首衔环最大宽约 0.525（52.5 cm，模型包围盒实测）

运行：
    前置：backend/.venv/Scripts/python.exe tools/blender/make_fou_textures.py   （先生成贴图）
    无头：blender -b --python tools/blender/build_fou.py -- [--quick] [--skip-hero] [--skip-detail] [--skip-line]
    MCP 直连（GUI 会话内）：
        python tools/blender/mcp_client.py --timeout 600 run -c "import os, runpy; ...; runpy.run_path(r'<abs>/tools/blender/build_fou.py', run_name='__main__')"

产出：
    assets/blender/artifacts/CN01_FEATHER_BOAT_FOU.blend
    assets/exports/CN01_FEATHER_BOAT_FOU.glb                 单网格 + 内嵌贴图
    assets/review/artifacts/CN01_FEATHER_BOAT_FOU_whole.png  主预览（Cycles）
    assets/review/fou/fou_frieze_detail.png                  腹部纹饰特写
    assets/review/fou/line_front.png / line_side.png / line_top.png   正/侧/俯三视正交线稿（Freestyle，2x 超采样）
    assets/tmp/fou_stats.json                                统计与实测尺寸
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

# --------------------------------------------------------------------------
# 路径与开关
# --------------------------------------------------------------------------
if "__file__" in globals():
    ROOT = Path(__file__).resolve().parents[2]
else:  # pragma: no cover
    ROOT = Path(os.environ["FOU_ROOT"]).resolve()

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bl_common import add_area_light, ensure_collection, export_glb, look_at, render_still, setup_cycles  # noqa: E402
import fou_spec as S  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
QUICK = "--quick" in ARGS or os.environ.get("FOU_QUICK") == "1"
SKIP_HERO = "--skip-hero" in ARGS or os.environ.get("FOU_SKIP_HERO") == "1"
SKIP_DETAIL = "--skip-detail" in ARGS or os.environ.get("FOU_SKIP_DETAIL") == "1"
SKIP_LINE = "--skip-line" in ARGS or os.environ.get("FOU_SKIP_LINE") == "1"
SKIP_EXPORT = "--skip-export" in ARGS or os.environ.get("FOU_SKIP_EXPORT") == "1"

CODE = "CN01_FEATHER_BOAT_FOU"
OUT_BLEND = ROOT / "assets" / "blender" / "artifacts" / f"{CODE}.blend"
OUT_GLB = ROOT / "assets" / "exports" / f"{CODE}.glb"
TEX_DIR = ROOT / "assets" / "textures" / "fou"
TEX_BASE = TEX_DIR / "fou_bronze_basecolor.jpg"
TEX_NORMAL = TEX_DIR / "fou_bronze_normal.png"
REVIEW_DIR = ROOT / "assets" / "review" / "fou"
HERO_PNG = ROOT / "assets" / "review" / "artifacts" / f"{CODE}_whole.png"
DETAIL_PNG = REVIEW_DIR / "fou_frieze_detail.png"
LINE_FRONT = REVIEW_DIR / "line_front.png"
LINE_SIDE = REVIEW_DIR / "line_side.png"
LINE_TOP = REVIEW_DIR / "line_top.png"
OUT_STATS = ROOT / "assets" / "tmp" / "fou_stats.json"

MAT_BRONZE = 0  # 单一材质槽

# --------------------------------------------------------------------------
# 0. 基础形体轮廓函数（与 fou_spec 对应，不含纹饰凹槽）
# --------------------------------------------------------------------------
R_MOUTH, R_BELLY, R_FOOT, H_TOTAL = S.R_MOUTH, S.R_BELLY, S.R_FOOT, S.H_TOTAL
Z_WALL_LO, Z_WALL_HI = S.Z_WALL_LO, S.Z_WALL_HI


def _ctrl_slopes(ctrl: list[tuple[float, float]]) -> list[float]:
    n = len(ctrl)
    m = []
    for i in range(n):
        if i == 0:
            m.append((ctrl[1][1] - ctrl[0][1]) / (ctrl[1][0] - ctrl[0][0]))
        elif i == n - 1:
            m.append((ctrl[-1][1] - ctrl[-2][1]) / (ctrl[-1][0] - ctrl[-2][0]))
        else:
            m.append((ctrl[i + 1][1] - ctrl[i - 1][1]) / (ctrl[i + 1][0] - ctrl[i - 1][0]))
    return m


_WALL_SLOPES = _ctrl_slopes(S.WALL_CTRL)


def r0_of_z(z: float) -> float:
    """器壁外半径 r(z)（三次 Hermite 插值，钳制在 [Z_WALL_LO, Z_WALL_HI]）。"""
    z = min(max(z, Z_WALL_LO), Z_WALL_HI)
    ctrl = S.WALL_CTRL
    last = len(ctrl) - 2
    for i in range(len(ctrl) - 1):
        z0, r_a = ctrl[i]
        z1, r_b = ctrl[i + 1]
        if z <= z1 or i == last:
            dz = z1 - z0
            t = (z - z0) / dz
            t2, t3 = t * t, t * t * t
            r = (2 * t3 - 3 * t2 + 1) * r_a + (t3 - 2 * t2 + t) * dz * _WALL_SLOPES[i] + (-2 * t3 + 3 * t2) * r_b + (t3 - t2) * dz * _WALL_SLOPES[i + 1]
            return min(r, R_BELLY)
    return ctrl[-1][1]


def slope_wall(z: float) -> float:
    h = 1e-4
    return (r0_of_z(z + h) - r0_of_z(z - h)) / (2 * h)


def surf_point(theta: float, z: float, h: float = 0.0) -> tuple[float, float, float]:
    """器壁上参数点 (θ, z) 沿外法线偏移 h 后的三维坐标（线稿临时纹饰用）。"""
    r = r0_of_z(z)
    dr = slope_wall(z)
    ln = math.hypot(1.0, dr)
    nr, nz = 1.0 / ln, -dr / ln
    rr = r + h * nr
    zz = z + h * nz
    return (rr * math.cos(theta), rr * math.sin(theta), zz)


def ear_frame(theta: float, z: float):
    """器壁 (θ, z) 处局部标架：P 表面点, e_t 切向, e_n 外法线, e_u 子午向上切向（e_t × e_u = e_n）。"""
    r = r0_of_z(z)
    dr = slope_wall(z)
    ln = math.hypot(1.0, dr)
    ct, st = math.cos(theta), math.sin(theta)
    P = Vector((r * ct, r * st, z))
    e_t = Vector((-st, ct, 0.0))
    e_n = Vector((ct / ln, st / ln, -dr / ln))
    e_u = Vector((dr * ct / ln, dr * st / ln, 1.0 / ln))
    return P, e_t, e_n, e_u


# --------------------------------------------------------------------------
# 1. 网格构建器（from_pydata，带逐面角 UV 与 Freestyle 边标记）
# --------------------------------------------------------------------------
class Builder:
    def __init__(self, uv_fn=None) -> None:
        self.verts: list[tuple[float, float, float]] = []
        self.faces: list[tuple[int, ...]] = []
        self.face_mats: list[int] = []
        self.face_smooth: list[bool] = []
        self.face_uvs: list[list[tuple[float, float]] | None] = []
        self.mark_pairs: set[tuple[int, int]] = set()
        self.uv_fn = uv_fn  # 未显式给 UV 的面：由顶点位置推导（默认 S.uv_of_xyz）

    def add_verts(self, pts) -> int:
        start = len(self.verts)
        self.verts.extend((float(p[0]), float(p[1]), float(p[2])) for p in pts)
        return start

    def add_face(self, idxs, mat: int, smooth: bool = True, uvs=None) -> None:
        idxs = tuple(int(i) for i in idxs)
        self.faces.append(idxs)
        self.face_mats.append(mat)
        self.face_smooth.append(smooth)
        if uvs is not None:
            self.face_uvs.append([(float(u), float(v)) for u, v in uvs])
        elif self.uv_fn is not None:
            self.face_uvs.append([self.uv_fn(*self.verts[i]) for i in idxs])
        else:
            self.face_uvs.append(None)

    def mark(self, a: int, b: int) -> None:
        if a != b:
            self.mark_pairs.add((a, b) if a < b else (b, a))

    # ---- 旋成体（自动生成圆柱 UV：u = j/segments - 0.25，v = z / H_UV） ----
    def lathe(self, profile, segments: int, mat: int, mark_rings: list[bool] | None = None, smooth: bool = True) -> None:
        rings: list[list[int]] = []
        for r, z in profile:
            if abs(r) < 1e-7:
                idx = self.add_verts([(0.0, 0.0, z)])
                rings.append([idx] * segments)
            else:
                pts = [
                    (r * math.cos(2 * math.pi * j / segments), r * math.sin(2 * math.pi * j / segments), z)
                    for j in range(segments)
                ]
                start = self.add_verts(pts)
                rings.append([start + j for j in range(segments)])

        for i in range(len(profile) - 1):
            a, b = rings[i], rings[i + 1]
            merge_a = abs(profile[i][0]) < 1e-7
            merge_b = abs(profile[i + 1][0]) < 1e-7
            if merge_a and merge_b:
                continue
            va, vb = profile[i][1] / S.H_UV, profile[i + 1][1] / S.H_UV
            for j in range(segments):
                j2 = (j + 1) % segments
                u0, u1 = j / segments - 0.25, (j + 1) / segments - 0.25
                uc = 0.5 * (u0 + u1)
                if merge_a:
                    self.add_face([a[j], b[j2], b[j]], mat, smooth, [(uc, va), (u1, vb), (u0, vb)])
                elif merge_b:
                    self.add_face([a[j], a[j2], b[j2]], mat, smooth, [(u0, va), (u1, va), (uc, vb)])
                else:
                    self.add_face([a[j], a[j2], b[j2], b[j]], mat, smooth, [(u0, va), (u1, va), (u1, vb), (u0, vb)])
        if mark_rings:
            for i, flag in enumerate(mark_rings):
                if not flag or abs(profile[i][0]) < 1e-7:
                    continue
                ring = rings[i]
                for j in range(segments):
                    self.mark(ring[j], ring[(j + 1) % segments])

    # ---- 椭球（UV 由 uv_fn 按顶点位置推导） ----
    def ellipsoid(self, center: Vector, e1: Vector, e2: Vector, e3: Vector, radii, mat: int, seg_u: int = 20, seg_v: int = 10, smooth: bool = True) -> None:
        rx, ry, rz = radii
        rings: list[list[int]] = []
        for i in range(seg_v + 1):
            v = math.pi - math.pi * i / seg_v
            sv, cv = math.sin(v), math.cos(v)
            if i == 0 or i == seg_v:
                idx = self.add_verts([tuple(center + e3 * (rz * cv))])
                rings.append([idx] * seg_u)
            else:
                pts = []
                for j in range(seg_u):
                    u = 2 * math.pi * j / seg_u
                    pts.append(tuple(center + e1 * (rx * sv * math.cos(u)) + e2 * (ry * sv * math.sin(u)) + e3 * (rz * cv)))
                start = self.add_verts(pts)
                rings.append([start + j for j in range(seg_u)])
        for i in range(seg_v):
            a, b = rings[i], rings[i + 1]
            merge_a, merge_b = i == 0, i + 1 == seg_v
            for j in range(seg_u):
                j2 = (j + 1) % seg_u
                if merge_a and merge_b:
                    continue
                if merge_a:
                    self.add_face([a[j], b[j2], b[j]], mat, smooth)
                elif merge_b:
                    self.add_face([a[j], a[j2], b[j2]], mat, smooth)
                else:
                    self.add_face([a[j], a[j2], b[j2], b[j]], mat, smooth)

    # ---- 圆环 ----
    def torus(self, center: Vector, ex: Vector, ey: Vector, ez: Vector, R: float, r: float, mat: int, seg_u: int = 44, seg_v: int = 10, smooth: bool = True) -> None:
        rings: list[list[int]] = []
        for i in range(seg_v):
            v = 2 * math.pi * i / seg_v
            rho = R + r * math.cos(v)
            pts = []
            for j in range(seg_u):
                u = 2 * math.pi * j / seg_u
                pts.append(tuple(center + ex * (rho * math.cos(u)) + ey * (rho * math.sin(u)) + ez * (r * math.sin(v))))
            start = self.add_verts(pts)
            rings.append([start + j for j in range(seg_u)])
        for i in range(seg_v):
            a = rings[i]
            b = rings[(i + 1) % seg_v]
            for j in range(seg_u):
                j2 = (j + 1) % seg_u
                self.add_face([a[j], a[j2], b[j2], b[j]], mat, smooth)

    # ---- 浮雕笔画（仅用于线稿临时对象：沿纹样中心线生成贴面窄带，用边界线表达纹饰） ----
    def stroke(self, phi: float, pts, half_width: float, mat: int = 0, h: float = 0.0026, edge_h: float = 0.0003, cols: int = 3, width_fn=None) -> None:
        n = len(pts)
        if n < 2:
            return
        us = [-1.0, -0.66, -0.33, 0.0, 0.33, 0.66, 1.0] if cols >= 5 else [-1.0, 0.0, 1.0]
        grid: list[list[int]] = []
        for i in range(n):
            if i == 0:
                tx, tz = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
            elif i == n - 1:
                tx, tz = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
            else:
                tx, tz = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
            tl = math.hypot(tx, tz) or 1.0
            tx, tz = tx / tl, tz / tl
            ns, nz = -tz, tx
            s, z = pts[i]
            w = half_width * (width_fn(i / (n - 1)) if width_fn else 1.0)
            row = []
            for u in us:
                hh = edge_h + (h - edge_h) * (1.0 - u * u) if abs(u) < 1.0 else edge_h
                row.append(surf_point(phi + (s + u * w * ns) / S.R_REF, z + u * w * nz, hh))
            start = self.add_verts(row)
            grid.append([start + k for k in range(len(us))])
        for i in range(n - 1):
            a, b = grid[i], grid[i + 1]
            for k in range(len(us) - 1):
                self.add_face([a[k], b[k], b[k + 1], a[k + 1]], mat, True)

    def ring(self, phi: float, cs: float, cz: float, radius: float, half_width: float, mat: int = 0, h: float = 0.0028, seg: int = 14) -> None:
        pts = [(cs + radius * math.cos(2 * math.pi * i / seg), cz + radius * math.sin(2 * math.pi * i / seg)) for i in range(seg + 1)]
        self.stroke(phi, pts, half_width, mat, h=h)


def auto_turn_marks(profile, deg: float = 32.0) -> list[bool]:
    """剖面折转超过 deg 度的顶点所在环线标记为线稿特征线（口沿、圈足折角等）。"""
    flags = [False] * len(profile)
    for i in range(1, len(profile) - 1):
        ax, ay = profile[i][0] - profile[i - 1][0], profile[i][1] - profile[i - 1][1]
        bx, by = profile[i + 1][0] - profile[i][0], profile[i + 1][1] - profile[i][1]
        la, lb = math.hypot(ax, ay), math.hypot(bx, by)
        if la < 1e-9 or lb < 1e-9:
            continue
        ang = abs(math.atan2((ax * by - ay * bx) / (la * lb), (ax * bx + ay * by) / (la * lb)))
        if ang > math.radians(deg):
            flags[i] = True
    return flags


_MARKED_EDGES = 0


def finalize_mesh(name: str, builder: Builder, materials, with_uv: bool = True, with_marks: bool = True) -> bpy.types.Mesh:
    global _MARKED_EDGES
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(builder.verts, [], builder.faces)
    mesh.update(calc_edges=True)
    for m in materials:
        mesh.materials.append(m)
    assert len(mesh.polygons) == len(builder.faces), "面数不一致"
    mesh.polygons.foreach_set("material_index", builder.face_mats)
    mesh.polygons.foreach_set("use_smooth", builder.face_smooth)
    if with_uv:
        uv_layer = mesh.uv_layers.new(name="UVMap")
        flat: list[float] = []
        for uvs in builder.face_uvs:
            assert uvs is not None, "缺少 UV（检查 builder.uv_fn）"
            for u, v in uvs:
                flat.append(u)
                flat.append(v)
        assert len(flat) == 2 * sum(len(f) for f in builder.faces), "UV 数量与面角数不一致"
        uv_layer.data.foreach_set("uv", flat)
    if with_marks and builder.mark_pairs:
        edge_index = {}
        for e in mesh.edges:
            a, c = e.vertices[0], e.vertices[1]
            edge_index[(a, c) if a < c else (c, a)] = e.index
        attr = mesh.attributes.get("freestyle_edge") or mesh.attributes.new("freestyle_edge", "BOOLEAN", "EDGE")
        flags = [False] * len(mesh.edges)
        for pair in builder.mark_pairs:
            idx = edge_index.get(pair)
            if idx is not None:
                flags[idx] = True
        attr.data.foreach_set("value", flags)
        _MARKED_EDGES = int(sum(1 for f in flags if f))
    mesh.update()
    return mesh


# --------------------------------------------------------------------------
# 2. 场景清理（不调用 read_factory_settings，保留 GUI 已加载的 MCP 插件）
# --------------------------------------------------------------------------
if not TEX_BASE.exists() or not TEX_NORMAL.exists():
    raise FileNotFoundError("缺少纹饰贴图，请先运行：backend/.venv/Scripts/python.exe tools/blender/make_fou_textures.py")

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

scene.name = "Relic_CN01_FeatherBoatFou"
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1.0

col_art = ensure_collection("ARTIFACT")
col_studio = ensure_collection("STUDIO_Preview")


# --------------------------------------------------------------------------
# 3. 单一贴图材质（baseColor + Normal；贴图打包进 .blend，并随 GLB 内嵌）
# --------------------------------------------------------------------------
def make_textured_bronze(name: str):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Metallic"].default_value = 0.62
    bsdf.inputs["Roughness"].default_value = 0.46

    img_c = bpy.data.images.load(str(TEX_BASE), check_existing=False)
    img_c.name = "TEX_Fou_BaseColor"
    img_c.colorspace_settings.name = "sRGB"
    img_c.pack()
    tex_c = nt.nodes.new("ShaderNodeTexImage")
    tex_c.name = "TEX_BaseColor"
    tex_c.image = img_c
    tex_c.location = (-560, 260)
    nt.links.new(tex_c.outputs["Color"], bsdf.inputs["Base Color"])

    img_n = bpy.data.images.load(str(TEX_NORMAL), check_existing=False)
    img_n.name = "TEX_Fou_Normal"
    img_n.colorspace_settings.name = "Non-Color"
    img_n.pack()
    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.name = "TEX_Normal"
    tex_n.image = img_n
    tex_n.location = (-560, -120)
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.name = "NORMAL_Map"
    nmap.inputs["Strength"].default_value = 1.0
    nmap.location = (-200, -120)
    nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


mat_bronze = make_textured_bronze("MAT_Fou_Bronze")
MATERIALS = [mat_bronze]

# ==========================================================================
# 4. 基础形体
# ==========================================================================
b = Builder(uv_fn=S.uv_of_xyz)

# ---- 4.1 器身：圈足 + 器壁 + 口沿内收（弦纹只体现在贴图与线稿标注环线上） ----
zpairs: list[tuple[float, bool]] = [(Z_WALL_LO + (Z_WALL_HI - Z_WALL_LO) * i / 34, False) for i in range(35)]
for zg, depth, hw in S.GROOVES:
    for sg in (-1.0, 1.0):
        zz = zg + sg * hw * S.GROOVE_MARK_OFFSET
        if Z_WALL_LO < zz < Z_WALL_HI:
            zpairs.append((zz, True))
zpairs.sort()
merged: list[tuple[float, bool]] = []
for z, mk in zpairs:
    if merged and abs(z - merged[-1][0]) < 0.00035:
        if mk:
            merged[-1] = (merged[-1][0], True)
    else:
        merged.append((z, mk))

profile: list[tuple[float, float]] = list(S.FOOT_PTS)
mark_flags: list[bool] = [False] * len(S.FOOT_PTS)
for z, mk in merged:
    profile.append((r0_of_z(z), z))
    mark_flags.append(mk)
for p in S.RIM_CLOSE:
    profile.append(p)
    mark_flags.append(False)
auto = auto_turn_marks(profile, 32.0)
mark_flags = [m or a for m, a in zip(mark_flags, auto)]

b.lathe(profile, 72, MAT_BRONZE, mark_rings=mark_flags)

# ---- 4.2 器盖 ----
lid_marks = auto_turn_marks(S.LID_PROFILE, 30.0)
b.lathe(S.LID_PROFILE, 64, MAT_BRONZE, mark_rings=lid_marks)

# ---- 4.3 盖钮：小圆台 + 立环（环面 XZ） ----
b.lathe(S.KNOB_PAD, 28, MAT_BRONZE)
prev_uv = b.uv_fn
# 盖钮位于轴线中心，角度无意义：固定取一条纯锈斑纹理列，避免贴图被径向拉伸
b.uv_fn = lambda x, y, z: (0.62, z / S.H_UV)
b.torus(
    Vector((0.0, 0.0, S.KNOB_Z)),
    Vector((0.0, 0.0, 1.0)),  # ex = +Z
    Vector((1.0, 0.0, 0.0)),  # ey = +X → ex × ey = +Y（环轴）
    Vector((0.0, 1.0, 0.0)),
    S.KNOB_R, S.KNOB_r, MAT_BRONZE, seg_u=36, seg_v=8,
)
b.uv_fn = prev_uv


# ---- 4.4 双铺首衔环（±X 两侧）：兽面（椭球组）+ 垂环 + 衔环扣 ----
def add_ear(theta: float) -> None:
    P, e_t, e_n, e_u = ear_frame(theta, S.Z_BOSS)
    Pb = P + e_n * 0.0005
    # 兽面主体
    b.ellipsoid(Pb, e_t, e_u, e_n, (0.0225, 0.0270, 0.0125), MAT_BRONZE, 24, 12)
    for sgn in (-1.0, 1.0):
        # 双目
        b.ellipsoid(Pb + e_t * (0.0100 * sgn) + e_u * 0.0085 + e_n * 0.0090, e_t, e_u, e_n, (0.0050, 0.0052, 0.0046), MAT_BRONZE, 12, 8)
        # 眉（切平面内斜置 ±22°）
        ang = math.radians(22.0) * sgn
        bx = (e_t * math.cos(ang) + e_u * math.sin(ang)).normalized()
        by = (e_u * math.cos(ang) - e_t * math.sin(ang)).normalized()
        b.ellipsoid(Pb + e_t * (0.0105 * sgn) + e_u * 0.0182 + e_n * 0.0072, bx, by, e_n, (0.0078, 0.0026, 0.0028), MAT_BRONZE, 12, 6)
    # 鼻梁 / 下颌
    b.ellipsoid(Pb + e_u * (-0.0010) + e_n * 0.0100, e_t, e_u, e_n, (0.0048, 0.0108, 0.0050), MAT_BRONZE, 12, 8)
    b.ellipsoid(Pb + e_u * (-0.0180) + e_n * 0.0058, e_t, e_u, e_n, (0.0125, 0.0068, 0.0050), MAT_BRONZE, 12, 6)

    # 垂环：环面贴合鼓腹表面（z_ring 处切平面），环轴 = 外法线
    Pr, rt, rn, ru = ear_frame(theta, S.Z_RING)
    C = Pr + rn * 0.0085
    b.torus(C, rt, ru, rn, S.R_RING, S.r_RING, MAT_BRONZE, seg_u=44, seg_v=10)
    # 衔环扣：套在垂环顶部，环轴 = 切向
    T = C + ru * S.R_RING
    b.torus(T, ru, rn, rt, 0.0072, 0.0028, MAT_BRONZE, seg_u=20, seg_v=8)


for th in S.EAR_ANGLES:
    add_ear(th)

# ==========================================================================
# 5. 生成文物网格对象（单网格、单材质、带 UV 与 Freestyle 边标记）
# ==========================================================================
mesh = finalize_mesh("ART_Fou_FeatherBoat", b, MATERIALS, with_uv=True, with_marks=True)
artifact = bpy.data.objects.new("ART_Fou_FeatherBoat", mesh)
col_art.objects.link(artifact)
artifact["artifact_role"] = "whole"
artifact["relic_code"] = CODE
artifact["relic_name"] = "战国·羽人划船纹青铜缶"
artifact["decor_method"] = "texture(baseColor+normal 2048x1024)"

# 建模坐标下的实测尺寸（底面 z=0，轴线 Z）
xs = [v.co.x for v in mesh.vertices]
ys = [v.co.y for v in mesh.vertices]
zs = [v.co.z for v in mesh.vertices]
bb_min = Vector((min(xs), min(ys), min(zs)))
bb_max = Vector((max(xs), max(ys), max(zs)))
measured = {
    "height_cm": round((bb_max.z - bb_min.z) * 100, 2),
    "width_with_ears_cm": round((bb_max.x - bb_min.x) * 100, 2),
    "depth_cm": round((bb_max.y - bb_min.y) * 100, 2),
    "z_min": round(bb_min.z, 4),
    "z_max": round(bb_max.z, 4),
}
TRIS = sum(max(1, len(p.vertices) - 2) for p in mesh.polygons)
print("[fou] artifact:", measured, "verts:", len(mesh.vertices), "faces:", len(mesh.polygons), "tris:", TRIS)

# 隐藏的线稿纹饰临时对象（只用于 Freestyle 正/侧视轮廓线，不导出）
decor_builder = Builder(uv_fn=None)
for phi, st in S.all_pattern_strokes():
    wfn = S.hull_taper if st.get("taper") == "hull" else None
    decor_builder.stroke(phi, st["pts"], st["hw"], 0, cols=5 if wfn else 3, width_fn=wfn)
decor_mesh = finalize_mesh("TMP_Fou_LineDecor", decor_builder, [mat_bronze], with_uv=False, with_marks=False)
decor_obj = bpy.data.objects.new("TMP_Fou_LineDecor", decor_mesh)
col_studio.objects.link(decor_obj)
decor_obj.hide_render = True

# ==========================================================================
# 6. 摄影棚（主预览与纹饰特写）
# ==========================================================================
bpy.ops.mesh.primitive_plane_add(size=8.0, location=(0.0, 0.0, -0.0015))
floor = bpy.context.active_object
floor.name = "STUDIO_Floor"
for c in list(floor.users_collection):
    c.objects.unlink(floor)
col_studio.objects.link(floor)
floor_mat = bpy.data.materials.new("STUDIO_FloorMat")
floor_mat.use_nodes = True
_fb = next(n for n in floor_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
_fb.inputs["Base Color"].default_value = (0.008, 0.013, 0.024, 1.0)
_fb.inputs["Metallic"].default_value = 0.55
_fb.inputs["Roughness"].default_value = 0.30
floor.data.materials.append(floor_mat)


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


world_studio = make_world("WORLD_BronzeStudio", (0.004, 0.008, 0.016), 0.34)
scene.world = world_studio

col_studio_lights = [
    add_area_light("LGT_Key_Warm", (-1.25, -1.65, 1.55), (0, 0, 0.19), 66.0, (1.0, 0.90, 0.78), 0.95, col_studio),
    add_area_light("LGT_Rim_Cool", (1.45, 1.10, 0.95), (0, 0, 0.19), 95.0, (0.45, 0.68, 1.0), 0.75, col_studio),
    add_area_light("LGT_Kicker", (1.10, -1.45, 0.25), (0, 0, 0.19), 24.0, (0.95, 0.62, 0.38), 0.6, col_studio),
    add_area_light("LGT_Top", (0.0, 0.25, 2.35), (0, 0, 0.19), 16.0, (0.62, 0.78, 1.0), 1.4, col_studio),
    add_area_light("LGT_BackFill", (-0.55, 2.15, 1.45), (0, 0, 0.19), 34.0, (0.86, 0.94, 1.0), 0.9, col_studio),
]

cam_data = bpy.data.cameras.new("CAM_Product")
cam_data.lens = 60.0
cam = bpy.data.objects.new("CAM_Product", cam_data)
col_studio.objects.link(cam)
cam.location = Vector((0.64, -1.34, 0.52))
look_at(cam, (0.0, 0.0, 0.185))
scene.camera = cam

studio_objs = [floor, cam, *col_studio_lights]

# 主预览
if not SKIP_HERO:
    HERO_PNG.parent.mkdir(parents=True, exist_ok=True)
    setup_cycles(scene, 960 if QUICK else 1280, 640 if QUICK else 960, samples=18 if QUICK else 64, exposure=0.18)
    render_still(scene, HERO_PNG)
    print("[fou] hero ->", HERO_PNG)

# 纹饰特写（正面偏右的一组羽人划船纹）
if not SKIP_DETAIL:
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    cam.location = Vector((0.50, -0.86, 0.335))
    cam_data.lens = 68.0
    look_at(cam, (0.035, 0.0, 0.190))
    setup_cycles(scene, 960 if QUICK else 1280, 600 if QUICK else 800, samples=14 if QUICK else 48, exposure=0.70)
    render_still(scene, DETAIL_PNG)
    print("[fou] detail ->", DETAIL_PNG)

# ==========================================================================
# 7. 三视图线稿（正交相机 + Freestyle + 纯白发光覆盖材质；纹饰用临时对象出轮廓线）
# ==========================================================================
if not SKIP_LINE:
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    vl = bpy.context.view_layer

    for obj in studio_objs:
        obj.hide_render = True
    decor_obj.hide_render = False  # 正/侧视需要在白模上叠加纹饰轮廓线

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
        fs.crease_angle = math.radians(132.0)
    except Exception as exc:  # pragma: no cover
        print("[fou] crease_angle not set:", exc)
    ls = fs.linesets[0] if len(fs.linesets) else fs.linesets.new("LS_LineArt")
    ls.name = "LS_LineArt"
    ls.select_silhouette = True
    ls.select_border = True
    ls.select_crease = True
    ls.select_contour = True
    ls.select_external_contour = True
    ls.select_edge_mark = True
    ls.select_material_boundary = False
    ls.linestyle.color = (0.02, 0.02, 0.02)
    ls.linestyle.thickness = 3.0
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
    line_cam_data.ortho_scale = 0.62
    line_cam = bpy.data.objects.new("CAM_Ortho", line_cam_data)
    col_studio.objects.link(line_cam)
    scene.camera = line_cam

    Z_CENTER = H_TOTAL / 2.0

    def render_view(loc, rot, res_x, res_y, filepath) -> None:
        line_cam.location = Vector(loc)
        line_cam.rotation_euler = rot
        line_cam_data.ortho_scale = 0.62
        scene.render.resolution_x = res_x
        scene.render.resolution_y = res_y
        render_still(scene, filepath)
        print("[fou] line ->", filepath)

    render_view((0.0, -3.0, Z_CENTER), (math.pi / 2.0, 0.0, 0.0), 2000, 1600, LINE_FRONT)          # 正视（沿 +Y 看）
    render_view((3.0, 0.0, Z_CENTER), (math.pi / 2.0, 0.0, math.pi / 2.0), 2000, 1600, LINE_SIDE)  # 右视（沿 -X 看）
    # 俯视（沿 -Z 看）：隐藏纹饰笔画对象，只保留基础形体轮廓 + 弦纹环线（标记边）
    decor_obj.hide_render = True
    render_view((0.0, 0.0, 3.0), (0.0, 0.0, 0.0), 1600, 1600, LINE_TOP)

    # 还原场景设置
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
    cam.location = Vector((0.64, -1.34, 0.52))
    cam_data.lens = 60.0
    look_at(cam, (0.0, 0.0, 0.185))
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960

# ==========================================================================
# 8. 移除线稿临时对象、居中、导出 GLB、保存工程、统计
# ==========================================================================
bpy.data.objects.remove(decor_obj, do_unlink=True)
bpy.data.meshes.remove(decor_mesh)

center = (bb_min + bb_max) / 2.0
shift = Matrix.Translation(-center)

if not SKIP_EXPORT:
    # 摄影棚整体随文物一起上移，保持画面构图；GLB 只导出文物本身（原点位于包围盒中心）
    for obj in studio_objs:
        obj.location = obj.location + Vector((0.0, 0.0, center.z))

    mesh.transform(shift)
    mesh.update()

    OUT_GLB.parent.mkdir(parents=True, exist_ok=True)
    export_glb(OUT_GLB, [artifact])

    bpy.context.preferences.filepaths.save_version = 0
    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND), copy=False)
    print("[fou] saved:", OUT_BLEND)

REVIEW_DIR.mkdir(parents=True, exist_ok=True)


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT)).replace("\\", "/") if p.exists() else ""


stats = {
    "code": CODE,
    "name": "战国·羽人划船纹青铜缶",
    "spec_cm": {"height": 37.8, "mouth_diameter": 23.6, "belly_diameter": 50.5, "foot_diameter": 25.5},
    "measured_cm": measured,
    "mesh": {
        "object": artifact.name,
        "verts": len(mesh.vertices),
        "faces": len(mesh.polygons),
        "tris": TRIS,
        "materials": [m.name for m in MATERIALS],
        "uv_layers": len(mesh.uv_layers),
        "freestyle_marked_edges": _MARKED_EDGES,
    },
    "textures": {
        "basecolor": {"path": rel(TEX_BASE), "bytes": TEX_BASE.stat().st_size, "size": "2048x1024"},
        "normal": {"path": rel(TEX_NORMAL), "bytes": TEX_NORMAL.stat().st_size, "size": "2048x1024"},
        "method": "纹饰（弦纹+羽人划船纹+鱼纹）全部为贴图，不刻几何",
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
}
OUT_STATS.parent.mkdir(parents=True, exist_ok=True)
OUT_STATS.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
print("[fou] stats:", json.dumps(stats, ensure_ascii=False))
print("[fou] DONE")
