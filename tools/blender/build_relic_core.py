"""S1 样板文物：零点核心（Zero-Point Core）建模与预览渲染。

运行：
    "F:/develop/Blender 5.2/blender.exe" -b --python tools/blender/build_relic_core.py

产出（均在工作区下）：
    assets/blender/S1_zero_point_core.blend
    assets/exports/S1_zero_point_core.glb            完整文物（单网格）
    assets/review/S1/01_relic_whole.png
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
OUT_PREVIEW = ROOT / "assets" / "review" / "S1"
OUT_STATS = ROOT / "assets" / "tmp" / "relic_stats.json"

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
# 3. 预览摄影棚（不导出）与灯光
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
# 4. 导出 GLB 与保存工程
# --------------------------------------------------------------------------
export_glb(OUT_GLB, [whole])

bpy.context.preferences.filepaths.save_version = 0  # 不生成 .blend1
OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND), copy=False)

# --------------------------------------------------------------------------
# 5. 计算统计数据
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
    "blend_bytes": OUT_BLEND.stat().st_size if OUT_BLEND.exists() else 0,
}

# --------------------------------------------------------------------------
# 6. 渲染：完整文物
# --------------------------------------------------------------------------
OUT_PREVIEW.mkdir(parents=True, exist_ok=True)
setup_cycles(scene, 960 if QUICK else 1440, 640 if QUICK else 960, samples=20 if QUICK else 64, exposure=0.0)
render_still(scene, OUT_PREVIEW / "01_relic_whole.png")

OUT_STATS.parent.mkdir(parents=True, exist_ok=True)
OUT_STATS.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
print("[relic] stats:", json.dumps(stats, ensure_ascii=False))
print("[relic] DONE")
