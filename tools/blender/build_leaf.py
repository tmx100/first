# -*- coding: utf-8 -*-
"""南宋·金叶子（SS02）Blender 建模、GLB 导出、预览与三视图线稿。

形制（参照馆藏实物图）：
    薄金片折叠成的长条，五片由左后向右前错落叠放成扇面；每片左侧有一道折边，顶角折回形成折角，
    表面满布揉折褶皱与竖排「陈二郎十分金」戳记。
    基础形体为薄壳（正面网格 + 背面网格 + 四周包边），厚度 0.9 mm；折角把角部顶点绕折线旋回背面。
    褶皱：大起伏由薄壳顶点位移（前两层 Voronoi 折面 ×0.62）承担，细部由贴图法线承担；
    正面贴图（底色 / 法线 / 粗糙金属度）为 2048² 五列图集，由 make_leaf_textures.py 生成。

实测 / 设定尺寸（米）：
    单片 2.52 × 10.40 cm，片厚 0.09 cm；五片叠放后约 8.4 × 11.4 × 3.0 cm（随褶皱与布局）。

运行：
    前置：backend/.venv/Scripts/python.exe tools/blender/make_leaf_textures.py
    无头：blender -b --python tools/blender/build_leaf.py -- [--quick] [--skip-hero] [--skip-detail] [--skip-line] [--skip-export]

产出：
    assets/blender/artifacts/SS02_GOLD_LEAF.blend
    assets/exports/SS02_GOLD_LEAF.glb
    assets/review/artifacts/SS02_GOLD_LEAF_whole.png   主预览（Cycles）
    assets/review/leaf/leaf_detail.png                 正面戳记与褶皱特写
    assets/review/leaf/line_front.png / line_side.png / line_top.png   正/侧/俯三视正交线稿（Freestyle）
    assets/tmp/leaf_stats.json                         统计与实测尺寸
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
    ROOT = Path(os.environ["LEAF_ROOT"]).resolve()

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bl_common import add_area_light, ensure_collection, export_glb, look_at, render_still, setup_cycles  # noqa: E402
import leaf_spec as S  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
QUICK = "--quick" in ARGS or os.environ.get("LEAF_QUICK") == "1"
SKIP_HERO = "--skip-hero" in ARGS
SKIP_DETAIL = "--skip-detail" in ARGS
SKIP_LINE = "--skip-line" in ARGS
SKIP_EXPORT = "--skip-export" in ARGS

CODE = "SS02_GOLD_LEAF"
OUT_BLEND = ROOT / "assets" / "blender" / "artifacts" / f"{CODE}.blend"
OUT_GLB = ROOT / "assets" / "exports" / f"{CODE}.glb"
TEX_DIR = ROOT / "assets" / "textures" / "leaf"
TEX_BASE = TEX_DIR / "leaf_gold_basecolor.jpg"
TEX_NORMAL = TEX_DIR / "leaf_gold_normal.jpg"
TEX_MR = TEX_DIR / "leaf_gold_metalrough.png"
TEX_REVERSE = TEX_DIR / "leaf_reverse_basecolor.jpg"
REVIEW_DIR = ROOT / "assets" / "review" / "leaf"
HERO_PNG = ROOT / "assets" / "review" / "artifacts" / f"{CODE}_whole.png"
DETAIL_PNG = REVIEW_DIR / "leaf_detail.png"
LINE_FRONT = REVIEW_DIR / "line_front.png"
LINE_SIDE = REVIEW_DIR / "line_side.png"
LINE_TOP = REVIEW_DIR / "line_top.png"
OUT_STATS = ROOT / "assets" / "tmp" / "leaf_stats.json"

MAT_GOLD = 0
MAT_REV = 1

N_U, N_V = 16, 64            # 单片网格分辨率（16×64 格 → 约 1.6 mm 网格，与褶皱尺度匹配）

for _p in (TEX_BASE, TEX_NORMAL, TEX_MR, TEX_REVERSE):
    if not _p.exists():
        raise FileNotFoundError(f"缺少贴图 {_p}，请先运行：backend/.venv/Scripts/python.exe tools/blender/make_leaf_textures.py")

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

scene.name = "Relic_SS02_GoldLeaf"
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


def make_gold_material() -> bpy.types.Material:
    mat = bpy.data.materials.new("MAT_Leaf_Gold")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")

    tex_c = nt.nodes.new("ShaderNodeTexImage")
    tex_c.name = "TEX_BaseColor"
    tex_c.image = _load_image(TEX_BASE, "TEX_Leaf_BaseColor", "sRGB")
    tex_c.location = (-620, 300)
    nt.links.new(tex_c.outputs["Color"], bsdf.inputs["Base Color"])

    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.name = "TEX_Normal"
    tex_n.image = _load_image(TEX_NORMAL, "TEX_Leaf_Normal", "Non-Color")
    tex_n.location = (-620, 20)
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.name = "NORMAL_Map"
    nmap.inputs["Strength"].default_value = 1.0
    nmap.location = (-260, 20)
    nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    tex_mr = nt.nodes.new("ShaderNodeTexImage")
    tex_mr.name = "TEX_MetalRough"
    tex_mr.image = _load_image(TEX_MR, "TEX_Leaf_MetalRough", "Non-Color")
    tex_mr.location = (-620, -280)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.mode = "RGB"
    sep.location = (-260, -280)
    nt.links.new(tex_mr.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    return mat


def make_reverse_material() -> bpy.types.Material:
    mat = bpy.data.materials.new("MAT_Leaf_Reverse")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Metallic"].default_value = 1.0
    bsdf.inputs["Roughness"].default_value = 0.46
    tex_c = nt.nodes.new("ShaderNodeTexImage")
    tex_c.name = "TEX_ReverseBaseColor"
    tex_c.image = _load_image(TEX_REVERSE, "TEX_Leaf_Reverse", "sRGB")
    tex_c.location = (-560, 240)
    nt.links.new(tex_c.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


MATERIALS = [make_gold_material(), make_reverse_material()]


# --------------------------------------------------------------------------
# 2. 几何：每片一张薄壳网格（正面 + 背面 + 包边 + 折角）
# --------------------------------------------------------------------------
def fold_points(P: np.ndarray, leaf_idx: int) -> np.ndarray:
    """把折线角部一侧的点绕折线向背面旋转（P 形状 (...,3)，列 = (X, Z, w)）。"""
    Ax, Ay, Bx, By = S.fold_line(leaf_idx)
    dx, dy = Bx - Ax, By - Ay
    L = math.hypot(dx, dy)
    ux, uy = dx / L, dy / L
    rx = P[..., 0] - Ax
    ry = P[..., 1] - Ay
    rz = P[..., 2]
    side = dx * (P[..., 1] - Ay) - dy * (P[..., 0] - Ax)      # >0 为角部一侧
    theta = -math.radians(S.FOLD_PARAMS[leaf_idx][2])
    c, sn = math.cos(theta), math.sin(theta)
    cx_, cy_, cz_ = uy * rz, -ux * rz, ux * ry - uy * rx        # u × r
    udr = ux * rx + uy * ry
    rx2 = rx * c + cx_ * sn + ux * udr * (1.0 - c)
    ry2 = ry * c + cy_ * sn + uy * udr * (1.0 - c)
    rz2 = rz * c + cz_ * sn
    m = side > 0.0
    out = P.copy()
    out[..., 0] = np.where(m, Ax + rx2, P[..., 0])
    out[..., 1] = np.where(m, Ay + ry2, P[..., 1])
    out[..., 2] = np.where(m, rz2, P[..., 2])
    return out, side


def to_world(P: np.ndarray, leaf_idx: int) -> np.ndarray:
    """抽象片内坐标 (X, Z, w) → 世界坐标（Blender：z 向上，正面朝 -Y）。"""
    pose = S.leaf_pose(leaf_idx)
    ox, oy, oz = pose["origin"]
    yaw, lean = pose["yaw"], pose["lean"]
    x = P[..., 0]
    y = -P[..., 2]
    z = P[..., 1]
    # 前后仰：绕 X 轴（以 z=0 为支点）
    cl, sl = math.cos(lean), math.sin(lean)
    y2 = y * cl - z * sl
    z2 = y * sl + z * cl
    # 绕 Z 轴 yaw
    cy_, sy_ = math.cos(yaw), math.sin(yaw)
    x3 = x * cy_ - y2 * sy_
    y3 = x * sy_ + y2 * cy_
    return np.stack([x3 + ox, y3 + oy, z2 + oz], axis=-1)


u_lin = np.linspace(0.0, 1.0, N_U + 1)
v_lin = np.linspace(0.0, 1.0, N_V + 1)
UG, VG = np.meshgrid(u_lin, v_lin)          # 形状 (N_V+1, N_U+1)：行 = 高度，列 = 宽度

all_verts: list[tuple[float, float, float]] = []
all_faces: list[tuple[int, ...]] = []
all_mats: list[int] = []
all_uvs: list[list[tuple[float, float]]] = []
leaf_bboxes = []

for li in range(S.N_LEAVES):
    X0 = (UG - 0.5) * S.LEAF_W + S.wobble_x(UG, VG, li)
    Z0 = VG * S.LEAF_H + S.wobble_y(UG, VG, li)
    w_f = (
        S.wrinkle(X0 + 0.5 * S.LEAF_W, Z0, li, n_layers=S.GEO_LAYER_COUNT) * S.GEO_LAYER_SCALE
        + S.macro_w(li, X0, VG)
        + S.seam_w(UG)
    )
    pf = np.stack([X0, Z0, w_f], axis=-1)
    pb = np.stack([X0, Z0, w_f - S.LEAF_T], axis=-1)
    pf, side = fold_points(pf, li)
    pb, _ = fold_points(pb, li)
    Fw = to_world(pf, li)
    Bw = to_world(pb, li)

    rows, cols = Fw.shape[0], Fw.shape[1]
    n_leaf = rows * cols
    base = len(all_verts)
    all_verts.extend(map(tuple, Fw.reshape(-1, 3)))
    all_verts.extend(map(tuple, Bw.reshape(-1, 3)))
    Fi = lambda j, i: base + j * cols + i
    Bi = lambda j, i: base + n_leaf + j * cols + i

    # 顶点 UV（正面）
    uvs = [[S.atlas_uv(li, float(UG[j, i]), float(VG[j, i])) for i in range(cols)] for j in range(rows)]
    rev_uv = lambda i, j: ((i / N_U) * 3.0, (j / N_V) * 10.0)

    for j in range(rows - 1):
        for i in range(cols - 1):
            folded = side[j, i] + side[j, i + 1] + side[j + 1, i + 1] + side[j + 1, i] > 0.0
            # 正面四边形（朝 -Y）
            all_faces.append((Fi(j, i), Fi(j, i + 1), Fi(j + 1, i + 1), Fi(j + 1, i)))
            all_mats.append(MAT_GOLD)
            all_uvs.append([uvs[j][i], uvs[j][i + 1], uvs[j + 1][i + 1], uvs[j + 1][i]])
            # 背面四边形（朝 +Y）
            all_faces.append((Bi(j, i), Bi(j + 1, i), Bi(j + 1, i + 1), Bi(j, i + 1)))
            all_mats.append(MAT_REV)
            all_uvs.append([rev_uv(i, j), rev_uv(i, j + 1), rev_uv(i + 1, j + 1), rev_uv(i + 1, j)])

    # 包边：下 / 上 / 左 / 右
    for i in range(cols - 1):
        all_faces.append((Fi(0, i), Bi(0, i), Bi(0, i + 1), Fi(0, i + 1)))
        all_mats.append(MAT_REV)
        all_uvs.append([rev_uv(i, 0), rev_uv(i, 0), rev_uv(i + 1, 0), rev_uv(i + 1, 0)])
        all_faces.append((Fi(rows - 1, i), Fi(rows - 1, i + 1), Bi(rows - 1, i + 1), Bi(rows - 1, i)))
        all_mats.append(MAT_REV)
        all_uvs.append([rev_uv(i, N_V), rev_uv(i + 1, N_V), rev_uv(i + 1, N_V), rev_uv(i, N_V)])
    for j in range(rows - 1):
        all_faces.append((Fi(j, 0), Fi(j + 1, 0), Bi(j + 1, 0), Bi(j, 0)))
        all_mats.append(MAT_REV)
        all_uvs.append([rev_uv(0, j), rev_uv(0, j + 1), rev_uv(0, j + 1), rev_uv(0, j)])
        all_faces.append((Fi(j, cols - 1), Bi(j, cols - 1), Bi(j + 1, cols - 1), Fi(j + 1, cols - 1)))
        all_mats.append(MAT_REV)
        all_uvs.append([rev_uv(N_U, j), rev_uv(N_U, j), rev_uv(N_U, j + 1), rev_uv(N_U, j + 1)])

    pts = np.concatenate([Fw.reshape(-1, 3), Bw.reshape(-1, 3)], axis=0)
    leaf_bboxes.append({"min": pts.min(axis=0).round(4).tolist(), "max": pts.max(axis=0).round(4).tolist()})
    print(f"[leaf] leaf {li}: bbox min {pts.min(axis=0).round(4)} max {pts.max(axis=0).round(4)}")

# 整体下移，使最低点 z=0（展台面）
verts_np = np.array(all_verts)
z_min0 = float(verts_np[:, 2].min())
verts_np[:, 2] -= z_min0
all_verts = list(map(tuple, verts_np))

mesh = bpy.data.meshes.new("ART_GoldLeaf")
mesh.from_pydata(all_verts, [], all_faces)
mesh.update(calc_edges=True)
for m in MATERIALS:
    mesh.materials.append(m)
mesh.polygons.foreach_set("material_index", all_mats)
mesh.polygons.foreach_set("use_smooth", [True] * len(all_faces))
uv_layer = mesh.uv_layers.new(name="UVMap")
flat_uv: list[float] = []
for fuv in all_uvs:
    for u, v in fuv:
        flat_uv.append(u)
        flat_uv.append(v)
uv_layer.data.foreach_set("uv", flat_uv)
mesh.update()

artifact = bpy.data.objects.new("ART_GoldLeaf", mesh)
col_art.objects.link(artifact)
artifact["artifact_role"] = "whole"
artifact["relic_code"] = CODE
artifact["relic_name"] = "南宋·金叶子"
artifact["decor_method"] = "texture(atlas baseColor+normal metalrough 2048x2048)"

xs, ys_, zs = verts_np[:, 0], verts_np[:, 1], verts_np[:, 2]
bb_min = np.array([xs.min(), ys_.min(), zs.min()])
bb_max = np.array([xs.max(), ys_.max(), zs.max()])
measured = {
    "single_leaf_cm": [round(S.LEAF_W * 100, 2), round(S.LEAF_H * 100, 2), round(S.LEAF_T * 100, 3)],
    "total_width_cm": round(float(bb_max[0] - bb_min[0]) * 100, 2),
    "total_depth_cm": round(float(bb_max[1] - bb_min[1]) * 100, 2),
    "total_height_cm": round(float(bb_max[2] - bb_min[2]) * 100, 2),
    "z_min": round(float(bb_min[2]), 4),
    "z_max": round(float(bb_max[2]), 4),
}
TRIS = sum(max(1, len(p.vertices) - 2) for p in mesh.polygons)
print("[leaf] artifact:", measured, "verts:", len(mesh.vertices), "faces:", len(mesh.polygons), "tris:", TRIS)


# --------------------------------------------------------------------------
# 3. 摄影棚
# --------------------------------------------------------------------------
bpy.ops.mesh.primitive_plane_add(size=40.0, location=(0.0, 0.0, -0.0004))
floor = bpy.context.active_object
floor.name = "STUDIO_Floor"
for c in list(floor.users_collection):
    c.objects.unlink(floor)
col_studio.objects.link(floor)
floor_mat = bpy.data.materials.new("STUDIO_FloorMat")
floor_mat.use_nodes = True
_fb = next(n for n in floor_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
_fb.inputs["Base Color"].default_value = (0.0025, 0.002, 0.0018, 1.0)
_fb.inputs["Metallic"].default_value = 0.0
_fb.inputs["Roughness"].default_value = 0.55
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


world_studio = make_world("WORLD_GoldStudio", (0.070, 0.064, 0.052), 0.60)
scene.world = world_studio

TARGET = (0.0, 0.0, 0.056)
col_studio_lights = [
    add_area_light("LGT_Key_Warm", (-0.36, -0.46, 0.40), TARGET, 5.0, (1.0, 0.93, 0.83), 0.55, col_studio),
    add_area_light("LGT_Rim_Cool", (0.42, 0.34, 0.30), TARGET, 5.2, (0.66, 0.80, 1.0), 0.45, col_studio),
    add_area_light("LGT_Kicker", (0.32, -0.40, 0.10), TARGET, 1.6, (1.0, 0.76, 0.52), 0.35, col_studio),
    add_area_light("LGT_Top", (0.0, 0.04, 0.62), TARGET, 0.9, (0.86, 0.90, 1.0), 0.70, col_studio),
    add_area_light("LGT_BackFill", (-0.18, 0.52, 0.34), TARGET, 2.4, (1.0, 0.94, 0.86), 0.50, col_studio),
]

cam_data = bpy.data.cameras.new("CAM_Product")
cam_data.lens = 72.0
cam = bpy.data.objects.new("CAM_Product", cam_data)
col_studio.objects.link(cam)
cam.location = Vector((0.100, -0.358, 0.132))
look_at(cam, (0.0, -0.003, 0.057))
scene.camera = cam

studio_objs = [floor, cam, *col_studio_lights]

if not SKIP_HERO:
    HERO_PNG.parent.mkdir(parents=True, exist_ok=True)
    setup_cycles(scene, 960 if QUICK else 1280, 720 if QUICK else 960, samples=20 if QUICK else 72, exposure=0.35)
    render_still(scene, HERO_PNG)
    print("[leaf] hero ->", HERO_PNG)

if not SKIP_DETAIL:
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    cam.location = Vector((0.108, -0.205, 0.116))
    cam_data.lens = 78.0
    look_at(cam, (0.012, -0.002, 0.058))
    setup_cycles(scene, 960 if QUICK else 1280, 640 if QUICK else 860, samples=16 if QUICK else 56, exposure=0.22)
    render_still(scene, DETAIL_PNG)
    print("[leaf] detail ->", DETAIL_PNG)

# ==========================================================================
# 4. 三视图线稿（正交相机 + Freestyle + 纯白发光覆盖材质）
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
        fs.crease_angle = math.radians(146.0)
    except Exception as exc:  # pragma: no cover
        print("[leaf] crease_angle not set:", exc)
    ls = fs.linesets[0] if len(fs.linesets) else fs.linesets.new("LS_LineArt")
    ls.name = "LS_LineArt"
    ls.select_silhouette = True
    ls.select_border = True
    ls.select_crease = True
    ls.select_contour = True
    ls.select_external_contour = True
    ls.select_edge_mark = False
    ls.select_material_boundary = False
    ls.linestyle.color = (0.02, 0.02, 0.02)
    ls.linestyle.thickness = 2.6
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

    Z_CENTER = float((bb_min[2] + bb_max[2]) / 2.0)

    # ---- 线稿用：正面戳记字形（临时网格，仅正视图可见，不进 GLB） ----
    glyph_objs = []
    try:
        font = bpy.data.fonts.load("C:/Windows/Fonts/simkai.ttf")
    except Exception as exc:  # pragma: no cover
        print("[leaf] stamp font load failed:", exc)
        font = None

    def make_glyph_objects():
        for li in range(S.N_LEAVES):
            pose = S.leaf_pose(li)
            ox, oy, oz = pose["origin"]
            yaw, lean = pose["yaw"], pose["lean"]
            cl, sl = math.cos(lean), math.sin(lean)
            cyw, syw = math.cos(yaw), math.sin(yaw)
            for st in S.stamps(li):
                Xc = (st["u"] - 0.5) * S.LEAF_W
                Zc = st["v"] * S.LEAF_H
                w0 = float(
                    S.wrinkle(np.array([Xc + 0.5 * S.LEAF_W]), np.array([Zc]), li, n_layers=S.GEO_LAYER_COUNT)[0] * S.GEO_LAYER_SCALE
                    + S.macro_w(li, np.array([Xc]), np.array([st["v"]]))[0]
                    + S.seam_w(np.array([st["u"]]))[0]
                )
                off = 0.0012
                text = st["text"]
                n = len(text)
                cell = st["h"] / n
                size = cell * 0.84
                rot = math.radians(st["rot"])
                cr, sr = math.cos(rot), math.sin(rot)
                for k, ch in enumerate(text):
                    gy = ((n - 1) / 2.0 - k) * cell * 0.99
                    cu = bpy.data.curves.new("TMP_GlyphCurve", "FONT")
                    cu.body = ch
                    cu.size = size
                    cu.align_x = "CENTER"
                    cu.align_y = "CENTER"
                    if font is not None:
                        cu.font = font
                    cu.resolution_u = 2
                    tmp = bpy.data.objects.new("TMP_Glyph", cu)
                    col_studio.objects.link(tmp)
                    bpy.context.view_layer.update()
                    dg = bpy.context.evaluated_depsgraph_get()
                    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
                    bpy.data.objects.remove(tmp, do_unlink=True)
                    bpy.data.curves.remove(cu)
                    nv = len(me.vertices)
                    if nv == 0:
                        bpy.data.meshes.remove(me)
                        continue
                    co = np.empty(nv * 3, dtype=np.float32)
                    me.vertices.foreach_get("co", co)
                    co = co.reshape(-1, 3).astype(np.float64)
                    gx, ly = co[:, 0], co[:, 1] + gy
                    rx = gx * cr - ly * sr
                    rz = gx * sr + ly * cr
                    xl = Xc + rx
                    zl = Zc + rz
                    yl = -(w0 + off)
                    y2 = yl * cl - zl * sl
                    z2 = yl * sl + zl * cl
                    x3 = xl * cyw - y2 * syw + ox
                    y3 = xl * syw + y2 * cyw + oy
                    z3 = z2 + oz - z_min0
                    co[:, 0], co[:, 1], co[:, 2] = x3, y3, z3
                    me.vertices.foreach_set("co", co.reshape(-1).astype(np.float32))
                    me.update()
                    gobj = bpy.data.objects.new(f"TMP_LeafGlyph_{li}", me)
                    col_studio.objects.link(gobj)
                    glyph_objs.append(gobj)
        print(f"[leaf] stamp glyphs: {len(glyph_objs)} objects")

    make_glyph_objects()

    def render_view(loc, rot, res_x, res_y, scale, filepath) -> None:
        line_cam.location = Vector(loc)
        line_cam.rotation_euler = rot
        line_cam_data.ortho_scale = scale
        scene.render.resolution_x = res_x
        scene.render.resolution_y = res_y
        render_still(scene, filepath)
        print("[leaf] line ->", filepath)

    render_view((0.0, -3.0, Z_CENTER), (math.pi / 2.0, 0.0, 0.0), 1500, 1900, 0.132, LINE_FRONT)          # 正视（沿 +Y 看）
    for g in glyph_objs:
        g.hide_render = True
    render_view((3.0, 0.0, Z_CENTER), (math.pi / 2.0, 0.0, math.pi / 2.0), 1500, 1900, 0.132, LINE_SIDE)  # 右视（沿 -X 看）
    render_view((0.0, 0.0, 3.0), (0.0, 0.0, 0.0), 1500, 1200, 0.132, LINE_TOP)                            # 俯视（沿 -Z 看）

    for g in glyph_objs:
        me = g.data
        bpy.data.objects.remove(g, do_unlink=True)
        bpy.data.meshes.remove(me)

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
    cam.location = Vector((0.100, -0.358, 0.132))
    cam_data.lens = 72.0
    look_at(cam, (0.0, -0.003, 0.057))
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960

# ==========================================================================
# 5. 居中、导出 GLB、保存工程、统计
# ==========================================================================
center = np.array([(bb_min[0] + bb_max[0]) / 2.0, (bb_min[1] + bb_max[1]) / 2.0, (bb_min[2] + bb_max[2]) / 2.0])
shift = Matrix.Translation(Vector((-center[0], -center[1], -center[2])))

if not SKIP_EXPORT:
    for obj in studio_objs:
        obj.location = obj.location + Vector((0.0, 0.0, center[2]))
    mesh.transform(shift)
    mesh.update()
    OUT_GLB.parent.mkdir(parents=True, exist_ok=True)
    export_glb(OUT_GLB, [artifact])
    bpy.context.preferences.filepaths.save_version = 0
    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND), copy=False)
    print("[leaf] saved:", OUT_BLEND)


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT)).replace("\\", "/") if p.exists() else ""


stats = {
    "code": CODE,
    "name": "南宋·金叶子",
    "spec_cm": {"single_w": 2.52, "single_l": 10.40, "thickness": 0.09, "leaves": S.N_LEAVES},
    "measured_cm": measured,
    "leaves_bbox": leaf_bboxes,
    "mesh": {
        "object": artifact.name,
        "verts": len(mesh.vertices),
        "faces": len(mesh.polygons),
        "tris": TRIS,
        "materials": [m.name for m in MATERIALS],
        "uv_layers": len(mesh.uv_layers),
        "grid_per_leaf": [N_U, N_V],
    },
    "textures": {
        "basecolor": {"path": rel(TEX_BASE), "bytes": TEX_BASE.stat().st_size, "size": "2048x2048"},
        "normal": {"path": rel(TEX_NORMAL), "bytes": TEX_NORMAL.stat().st_size, "size": "2048x2048"},
        "metalrough": {"path": rel(TEX_MR), "bytes": TEX_MR.stat().st_size, "size": "2048x2048"},
        "reverse": {"path": rel(TEX_REVERSE), "bytes": TEX_REVERSE.stat().st_size, "size": "256x256"},
        "method": "五列图集：褶皱（四层软 Voronoi）+ 戳记 + 折边缝 全部走贴图；大起伏由顶点位移承担",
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
print("[leaf] stats:", json.dumps({k: stats[k] for k in ("measured_cm", "mesh", "files")}, ensure_ascii=False))
print("[leaf] DONE")
