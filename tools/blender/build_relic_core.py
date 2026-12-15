"""S1 样板文物：零点核心（Zero-Point Core）建模、预切碎片与预览渲染。

运行：
    "F:/develop/Blender 5.2/blender.exe" -b --python tools/blender/build_relic_core.py

产出（均在工作区下）：
    assets/blender/S1_zero_point_core.blend
    assets/exports/S1_zero_point_core.glb            完整文物（单网格，可运行时碎裂）
    assets/exports/S1_zero_point_core_fragments.glb  预切碎片（18 片，供对照/备用）
    assets/review/S1/01_relic_whole.png
    assets/review/S1/02_relic_fragments.png
    assets/tmp/relic_stats.json
"""
from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bl_common import (  # noqa: E402
    add_area_light,
    add_point_light,
    ensure_collection,
    export_glb,
    look_at,
    make_material,
    render_still,
    reset_scene,
    setup_cycles,
)

ROOT = Path(__file__).resolve().parents[2]
OUT_BLEND = ROOT / "assets" / "blender" / "S1_zero_point_core.blend"
OUT_GLB = ROOT / "assets" / "exports" / "S1_zero_point_core.glb"
OUT_FRAG_GLB = ROOT / "assets" / "exports" / "S1_zero_point_core_fragments.glb"
OUT_PREVIEW = ROOT / "assets" / "review" / "S1"
OUT_STATS = ROOT / "assets" / "tmp" / "relic_stats.json"

FRAGMENT_COUNT = 18
JITTER_SEED = 20261215
QUICK = "--quick" in sys.argv  # 快速低采样预览（调试用）


# --------------------------------------------------------------------------
# 1. 场景与材质
# --------------------------------------------------------------------------
reset_scene()
scene = bpy.context.scene
scene.name = "Relic_ZeroPointCore"
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1.0

col_art = ensure_collection("ARTIFACT")
col_frag = ensure_collection("FRAGMENTS")
col_studio = ensure_collection("STUDIO_Preview")

# 外层晶体：深青玻璃质感 + 冷青自发光（与 Three.js 里的 PBR 表现一致）
mat_outer = make_material(
    "MAT_Core_Crystal",
    base=(0.025, 0.085, 0.15, 1.0),
    metallic=0.4,
    roughness=0.11,
    emission=(0.04, 0.38, 0.78),
    emission_strength=0.16,
    coat=0.8,
)
# 断面：更亮的冷青发光，碎裂后露出的“内核能量”
mat_inner = make_material(
    "MAT_Core_FragmentInner",
    base=(0.06, 0.34, 0.52, 1.0),
    metallic=0.05,
    roughness=0.3,
    emission=(0.12, 0.62, 0.95),
    emission_strength=0.55,
)

# --------------------------------------------------------------------------
# 2. 完整晶体（20 面体细分为 80 面，顶点微扰形成不规则切面）
# --------------------------------------------------------------------------
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.36, location=(0, 0, 0))
whole = bpy.context.active_object
whole.name = "ART_ZeroPointCore_Whole"
for c in list(whole.users_collection):
    c.objects.unlink(whole)
col_art.objects.link(whole)

whole.scale = (1.0, 1.0, 1.26)
bpy.ops.object.select_all(action="DESELECT")
whole.select_set(True)
bpy.context.view_layer.objects.active = whole
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

bm = bmesh.new()
bm.from_mesh(whole.data)
rng = random.Random(7)
for v in bm.verts:
    n = v.co.normalized()
    v.co += n * rng.uniform(-0.016, 0.022)
bm.normal_update()
bm.to_mesh(whole.data)
bm.free()
for poly in whole.data.polygons:
    poly.use_smooth = False
whole.data.materials.append(mat_outer)
whole["artifact_role"] = "whole"

# --------------------------------------------------------------------------
# 3. 预切碎片：对凸多面体做递归平面切割，切面自动封口并赋予内层材质
# --------------------------------------------------------------------------


def discard(obj: bpy.types.Object) -> None:
    bpy.data.objects.remove(obj, do_unlink=True)


def bisect_half(src, name: str, plane_co: Vector, plane_no: Vector, keep_positive: bool):
    """复制 src 并保留切割平面的一侧，切面封口（use_fill），切面使用内层材质。"""
    obj = src.copy()
    obj.data = src.data.copy()
    obj.name = name
    obj.data.name = name
    col_frag.objects.link(obj)
    if len(obj.data.materials) == 1:
        obj.data.materials.append(mat_inner)

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.bisect(
        plane_co=plane_co,
        plane_no=plane_no,
        clear_inner=keep_positive,  # True：清掉法线反侧（保留正侧）
        clear_outer=not keep_positive,
        use_fill=True,
        threshold=1e-5,
    )
    bpy.ops.object.mode_set(mode="OBJECT")

    # 切面封口生成的面位于切割平面上：改用发光内层材质
    for poly in obj.data.polygons:
        if abs((poly.center - plane_co).dot(plane_no)) < 2e-3:
            poly.material_index = 1
        poly.use_smooth = False
    obj["artifact_role"] = "fragment"
    return obj


def bbox_center(obj):
    return sum((Vector(c) for c in obj.bound_box), Vector()) / 8.0


def bbox_volume(obj):
    d = obj.dimensions
    return max(d.x * d.y * d.z, 1e-9)


def make_fragments(count: int):
    base = whole.copy()
    base.data = whole.data.copy()
    base.name = "FRAG_ZeroPointCore_00"
    base.data.name = base.name
    col_frag.objects.link(base)
    base.data.materials.append(mat_inner)
    for poly in base.data.polygons:
        poly.material_index = 0
        poly.use_smooth = False
    base["artifact_role"] = "fragment"

    pieces = [base]
    rng = random.Random(JITTER_SEED)
    attempts = 0
    while len(pieces) < count and attempts < count * 16:
        attempts += 1
        # 每次切最大的碎块，保证碎片尺寸均匀
        idx = max(range(len(pieces)), key=lambda i: bbox_volume(pieces[i]))
        piece = pieces.pop(idx)
        if len(piece.data.polygons) < 6:
            pieces.append(piece)
            break

        cut_ok = False
        for _ in range(10):
            normal = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
            if normal.length < 0.25:
                continue
            normal.normalize()
            center = bbox_center(piece)
            center += Vector((rng.uniform(-0.04, 0.04), rng.uniform(-0.04, 0.04), rng.uniform(-0.04, 0.04)))

            pos = bisect_half(piece, piece.name + "_p", center, normal, True)
            neg = bisect_half(piece, piece.name + "_n", center, normal, False)
            if not (pos.data.polygons and neg.data.polygons):
                discard(pos)
                discard(neg)
                continue
            if bbox_volume(pos) < 2e-5 or bbox_volume(neg) < 2e-5:
                discard(pos)
                discard(neg)
                continue
            discard(piece)
            pieces.extend([pos, neg])
            cut_ok = True
            break
        if not cut_ok:
            pieces.append(piece)

    # 重新按顺序编号
    pieces_sorted = sorted(pieces, key=lambda o: (bbox_center(o).z, bbox_center(o).x))
    for i, obj in enumerate(pieces_sorted):
        obj.name = f"FRAG_ZeroPointCore_{i:02d}"
        obj.data.name = obj.name
    return pieces_sorted


fragments = make_fragments(FRAGMENT_COUNT)
print(f"[relic] fragments: {len(fragments)}")

# --------------------------------------------------------------------------
# 4. 预览摄影棚（不导出）与灯光
# --------------------------------------------------------------------------
bpy.ops.mesh.primitive_plane_add(size=10, location=(0, 0, -0.72))
floor = bpy.context.active_object
floor.name = "STUDIO_Floor"
for c in list(floor.users_collection):
    c.objects.unlink(floor)
col_studio.objects.link(floor)
mat_floor = make_material("STUDIO_FloorMat", base=(0.012, 0.02, 0.038, 1.0), metallic=0.72, roughness=0.16)
floor.data.materials.append(mat_floor)

world = bpy.data.worlds.new("WORLD_DeepSpaceStudio")
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
bg.inputs["Color"].default_value = (0.003, 0.007, 0.017, 1.0)
bg.inputs["Strength"].default_value = 0.55
scene.world = world

# 冷色主光 + 冰蓝轮廓光 + 一点暖色反射以突出切面层次
add_area_light("LGT_Key_Cool", (-1.7, -2.0, 2.0), (0, 0, 0.0), 420.0, (0.72, 0.9, 1.0), 1.2, col_studio)
add_area_light("LGT_Rim_Blue", (1.9, 1.2, 1.0), (0, 0, 0.0), 620.0, (0.22, 0.55, 1.0), 0.8, col_studio)
add_area_light("LGT_Kicker_Warm", (1.4, -1.8, 0.1), (0, 0, 0.0), 200.0, (1.0, 0.55, 0.25), 0.7, col_studio)
add_area_light("LGT_Top_Soft", (0.0, 0.3, 2.8), (0, 0, 0.0), 60.0, (0.55, 0.75, 1.0), 1.6, col_studio)
add_area_light("LGT_BackWhite", (-0.6, 2.6, 1.9), (0, 0, 0.0), 180.0, (0.85, 0.94, 1.0), 1.0, col_studio)

cam_data = bpy.data.cameras.new("CAM_Product")
cam_data.lens = 58.0
cam = bpy.data.objects.new("CAM_Product", cam_data)
col_studio.objects.link(cam)
cam.location = Vector((0.95, -2.98, 0.66))
look_at(cam, (0.0, 0.0, 0.02))
scene.camera = cam

# --------------------------------------------------------------------------
# 5. 导出 GLB 与保存工程
# --------------------------------------------------------------------------
# 先导出完整文物
whole.hide_render = False
whole.hide_set(False)
export_glb(OUT_GLB, [whole])

# 再导出碎片（导出函数会临时取消隐藏）
export_glb(OUT_FRAG_GLB, fragments)

# 保存工程：碎片默认隐藏，保持文件打开时为完整文物状态
for f in fragments:
    f.hide_render = True
    f.hide_set(True)
whole.hide_render = False
whole.hide_set(False)

bpy.context.preferences.filepaths.save_version = 0  # 不生成 .blend1
OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND), copy=False)

# --------------------------------------------------------------------------
# 6. 计算统计数据
# --------------------------------------------------------------------------
def mesh_tris(obj):
    return sum(max(1, len(p.vertices) - 2) for p in obj.data.polygons)


def bbox_of(obj):
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    return {
        "min": [round(min(p[i] for p in pts), 3) for i in range(3)],
        "max": [round(max(p[i] for p in pts), 3) for i in range(3)],
    }


stats = {
    "whole": {
        "name": whole.name,
        "verts": len(whole.data.vertices),
        "tris": mesh_tris(whole),
        "bbox": bbox_of(whole),
        "glb": str(OUT_GLB.relative_to(ROOT)).replace("\\", "/"),
        "glb_bytes": OUT_GLB.stat().st_size if OUT_GLB.exists() else 0,
    },
    "fragments": {
        "count": len(fragments),
        "tris_total": sum(mesh_tris(f) for f in fragments),
        "glb": str(OUT_FRAG_GLB.relative_to(ROOT)).replace("\\", "/"),
        "glb_bytes": OUT_FRAG_GLB.stat().st_size if OUT_FRAG_GLB.exists() else 0,
    },
    "blend_bytes": OUT_BLEND.stat().st_size if OUT_BLEND.exists() else 0,
}

# --------------------------------------------------------------------------
# 7. 渲染：完整文物
# --------------------------------------------------------------------------
OUT_PREVIEW.mkdir(parents=True, exist_ok=True)
setup_cycles(scene, 960 if QUICK else 1440, 640 if QUICK else 960, samples=20 if QUICK else 64, exposure=0.0)
render_still(scene, OUT_PREVIEW / "01_relic_whole.png")

# --------------------------------------------------------------------------
# 8. 渲染：碎裂观测图（仅本次预览，不写回 .blend）
# --------------------------------------------------------------------------
whole.hide_render = True
whole.hide_set(True)
rng = random.Random(99)
for f in fragments:
    f.hide_render = False
    f.hide_set(False)
    c = bbox_center(f)
    direction = c.normalized() if c.length > 1e-4 else Vector((0, 0, 1))
    spread = rng.uniform(0.30, 0.62)
    f.location = direction * spread + Vector((0, 0, 0.08 + rng.uniform(-0.05, 0.12)))
    f.scale = (0.86, 0.86, 0.86)

cam.location = Vector((1.15, -4.05, 1.02))
cam_data.lens = 55.0
look_at(cam, (0.0, 0.0, 0.05))
render_still(scene, OUT_PREVIEW / "02_relic_fragments.png")

OUT_STATS.parent.mkdir(parents=True, exist_ok=True)
OUT_STATS.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
print("[relic] stats:", json.dumps(stats, ensure_ascii=False))
print("[relic] DONE")
