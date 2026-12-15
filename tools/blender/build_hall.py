"""S1 样板展厅：基于旧工程 Z01 Atrium 改造为“深空博物馆”展厅外壳。

运行（在工程根目录）：
    "F:/develop/Blender 5.2/blender.exe" -b \
        "F:/code/DeepSeekHarness/exports/sci-fi-facility-handoff-20261215/sci-fi-facility/sci-fi_facility.blend" \
        --python tools/blender/build_hall.py -- [--quick]

改造内容：
  1. 仅保留 Z01 Atrium 的建筑主体、道具与楼梯（移除其余三区、城市背景、天空板、旧灯光/相机与参考人偶）；
  2. 应用修改器、合并曲线，重设材质为深空冷色调（保留白色建筑结构，压暗环境）；
  3. 新增 5 个博物馆展台（暗金属 + 青铜饰环 + 冷青发光环），中央展台预放置“零点核心”样件（仅预览，不导出）；
  4. 新增深空星空世界、星球幕景、展台重点照明与相机（仅预览/工程使用，不导出）；
  5. 按材质合并建筑网格后导出 hall GLB（Y 轴向上），保留原始对象分组的可编辑 .blend。

产出：
  assets/blender/S1_star_relic_hall.blend
  assets/exports/S1_hall.glb
  assets/review/S1/00_hall_deepspace.png   （--quick 时为 00_hall_quick.png）
  assets/tmp/hall_stats.json
"""
from __future__ import annotations

import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bl_common import (  # noqa: E402
    add_area_light,
    add_point_light,
    add_spot_light,
    add_camera,
    ensure_collection,
    export_glb,
    make_material,
    render_still,
    setup_cycles,
)

ROOT = Path(__file__).resolve().parents[2]
OUT_BLEND = ROOT / "assets" / "blender" / "S1_star_relic_hall.blend"
OUT_GLB = ROOT / "assets" / "exports" / "S1_hall.glb"
OUT_PREVIEW = ROOT / "assets" / "review" / "S1"
OUT_STATS = ROOT / "assets" / "tmp" / "hall_stats.json"

QUICK = "--quick" in sys.argv
SRC_TAG = "Z01"

# 展台布置（Blender 坐标：X 横向，Y 纵深，Z 向上；相机位于 Y 负方向朝向 +Y）
# (编号, 中心 X, 中心 Y, 台面高度)
PEDESTALS = [
    ("CENTER", 0.0, 2.5, 1.24),
    ("L1", -5.2, -2.7, 0.95),
    ("R1", 5.2, -2.7, 0.95),
    ("L2", -5.2, 7.7, 0.95),
    ("R2", 5.2, 7.7, 0.95),
]

# 材质重设：深空博物馆调色（保留白色结构，整体压暗并偏冷）
PALETTE = {
    "MAT_White_Shell": dict(base=(0.50, 0.58, 0.70), metallic=0.2, roughness=0.30),
    "MAT_White_Panel": dict(base=(0.27, 0.34, 0.45), metallic=0.15, roughness=0.38),
    "MAT_LightGrey_Panel": dict(base=(0.14, 0.19, 0.28), metallic=0.35, roughness=0.34),
    "MAT_MidBlueGrey_Panel": dict(base=(0.035, 0.055, 0.095), metallic=0.4, roughness=0.32),
    "MAT_DarkNavy_Metal": dict(base=(0.006, 0.010, 0.024), metallic=0.88, roughness=0.28),
    "MAT_Metal_Trim": dict(base=(0.26, 0.34, 0.45), metallic=1.0, roughness=0.22),
    "MAT_Rubber_Black": dict(base=(0.004, 0.005, 0.009), metallic=0.0, roughness=0.72),
    "MAT_Floor_Atrium": dict(base=(0.016, 0.026, 0.052), metallic=0.72, roughness=0.12),
    "MAT_Glass_Window": dict(
        base=(0.28, 0.52, 0.95), metallic=0.0, roughness=0.04, alpha=0.09, blended=True
    ),
    "MAT_Glass_Display": dict(
        base=(0.30, 0.58, 0.88), metallic=0.0, roughness=0.05, alpha=0.16, blended=True
    ),
    "MAT_Screen_Blank": dict(
        base=(0.003, 0.008, 0.018), metallic=0.2, roughness=0.12,
        emission=(0.02, 0.05, 0.10), emission_strength=1.2,
    ),
    "MAT_Screen_Data": dict(
        base=(0.003, 0.008, 0.018), metallic=0.2, roughness=0.2,
        emission=(0.12, 0.58, 1.0), emission_strength=3.8,
    ),
    "MAT_Escalator_LED": dict(
        base=(0.005, 0.012, 0.02), metallic=0.2, roughness=0.3,
        emission=(0.12, 0.68, 1.0), emission_strength=5.5,
    ),
}
EMISSION_NODES = {
    "MAT_Emissive_WarmOrange": ((1.0, 0.46, 0.14), 7.5),
    "MAT_Emissive_WhiteCool": ((0.32, 0.76, 1.0), 5.5),
    "MAT_Emissive_WhiteWarm": ((1.0, 0.68, 0.40), 8.0),
}


# --------------------------------------------------------------------------
# 1. 清理：只保留 Z01 Atrium 的建筑、道具与结构
# --------------------------------------------------------------------------
def in_z01(obj) -> bool:
    return any(SRC_TAG in c.name for c in obj.users_collection)


def in_aux_collection(obj) -> bool:
    return any(any(k in c.name for k in ("_Ref", "_Lights", "_Cameras")) for c in obj.users_collection)


def uses_sky_material(obj) -> bool:
    if obj.type != "MESH":
        return False
    return any(s.material and "MAT_Sky" in s.material.name for s in obj.material_slots)


removed = defaultdict(int)
for obj in list(bpy.data.objects):
    reason = None
    if not in_z01(obj):
        reason = "outside_z01"
    elif in_aux_collection(obj):
        reason = "aux_collection"
    elif obj.type not in {"MESH", "CURVE"}:
        reason = "not_geometry"
    elif "City" in obj.name:
        reason = "city_backdrop"
    elif obj.name.startswith("SM_Ref_"):
        reason = "reference"
    elif "SkyPanel" in obj.name or uses_sky_material(obj):
        reason = "sky_panel"
    if reason:
        removed[reason] += 1
        bpy.data.objects.remove(obj, do_unlink=True)

print("[hall] removed:", dict(removed))

col_arch = ensure_collection("HALL_Architecture")
col_ped = ensure_collection("HALL_Pedestals")
col_env = ensure_collection("ENV_Preview_Space")
col_sample = ensure_collection("PREVIEW_ArtifactSample")
col_lights = ensure_collection("PREVIEW_Lights")
col_cams = ensure_collection("PREVIEW_Cameras")
col_export = ensure_collection("__EXPORT_TMP")

kept = list(bpy.data.objects)
for obj in kept:
    # 解除父级但保留世界变换，方便后续合并
    mw = obj.matrix_world.copy()
    obj.parent = None
    obj.matrix_world = mw
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col_arch.objects.link(obj)
    obj.hide_viewport = False
    obj.hide_set(False)
    obj.hide_select = False
    obj.hide_render = False

# 删除全部旧集合（对象已迁移到新集合）
for c in list(bpy.data.collections):
    if c.name not in {col_arch.name, col_ped.name, col_env.name, col_sample.name,
                      col_lights.name, col_cams.name, col_export.name}:
        bpy.data.collections.remove(c)
for c in list(bpy.data.scenes):
    if c != bpy.context.scene:
        bpy.data.scenes.remove(c)
bpy.context.scene.name = "StarRelicHall_S1"
bpy.context.scene.unit_settings.system = "METRIC"


# --------------------------------------------------------------------------
# 2. 曲线转网格、应用修改器
# --------------------------------------------------------------------------
def select_only(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


converted = {"curve": 0, "modifiers_applied": 0, "modifiers_failed": 0}
for obj in list(col_arch.objects):
    if obj.type not in {"MESH", "CURVE"}:
        continue
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    select_only(obj)
    if obj.type == "CURVE":
        try:
            bpy.ops.object.convert(target="MESH")
            obj = bpy.context.view_layer.objects.active
            converted["curve"] += 1
        except Exception as exc:
            print("[hall] curve convert failed", obj.name, exc)
            continue
    if obj.type == "MESH" and len(obj.modifiers) > 0:
        for mod in list(obj.modifiers):
            try:
                bpy.ops.object.modifier_apply(modifier=mod.name)
                converted["modifiers_applied"] += 1
            except Exception as exc:
                print("[hall] modifier failed", obj.name, mod.name, exc)
                converted["modifiers_failed"] += 1
                try:
                    obj.modifiers.remove(mod)
                except Exception:
                    pass
print("[hall] converted:", converted)


# --------------------------------------------------------------------------
# 3. 材质重设为深空博物馆调色
# --------------------------------------------------------------------------
def set_input(bsdf, name: str, value) -> None:
    if name not in bsdf.inputs:
        return
    sock = bsdf.inputs[name]
    for link in list(sock.links):
        bsdf.id_data.links.remove(link)
    if isinstance(value, (tuple, list)) and len(value) == 3:
        value = (*value, 1.0)
    sock.default_value = value


for mat_name, spec in PALETTE.items():
    mat = bpy.data.materials.get(mat_name)
    if mat is None or not mat.use_nodes:
        continue
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        continue
    if "base" in spec:
        set_input(bsdf, "Base Color", spec["base"])
    if "metallic" in spec:
        set_input(bsdf, "Metallic", spec["metallic"])
    if "roughness" in spec:
        set_input(bsdf, "Roughness", spec["roughness"])
    if "alpha" in spec:
        set_input(bsdf, "Alpha", spec["alpha"])
    if "emission" in spec:
        set_input(bsdf, "Emission Color", spec["emission"])
        set_input(bsdf, "Emission Strength", spec.get("emission_strength", 1.0))
    if spec.get("blended"):
        try:
            mat.surface_render_method = "BLENDED"
        except Exception:
            pass
        mat.use_backface_culling = False

for mat_name, (color, strength) in EMISSION_NODES.items():
    mat = bpy.data.materials.get(mat_name)
    if mat is None or not mat.use_nodes:
        continue
    for node in mat.node_tree.nodes:
        if node.type == "EMISSION":
            for sock_name, value in (("Color", (*color, 1.0)), ("Strength", strength)):
                if sock_name in node.inputs:
                    sock = node.inputs[sock_name]
                    for link in list(sock.links):
                        mat.node_tree.links.remove(link)
                    sock.default_value = value

unstyled = sorted({
    s.material.name
    for o in col_arch.objects if o.type == "MESH"
    for s in o.material_slots if s.material and s.material.name.startswith("MAT_")
    and s.material.name not in PALETTE and s.material.name not in EMISSION_NODES
})
print("[hall] unstyled materials (kept as-is):", unstyled)


# --------------------------------------------------------------------------
# 4. 新建材质与深空世界
# --------------------------------------------------------------------------
def new_mat(name, **kw):
    existing = bpy.data.materials.get(name)
    if existing:
        return existing
    return make_material(name, **kw)


mat_ped_dark = new_mat("MAT_Pedestal_Dark", base=(0.014, 0.022, 0.045, 1), metallic=0.86, roughness=0.27)
mat_ped_bronze = new_mat("MAT_Pedestal_Bronze", base=(0.56, 0.36, 0.14, 1), metallic=1.0, roughness=0.22)
mat_ped_glow = new_mat(
    "MAT_Pedestal_Glow_Cyan", base=(0.008, 0.03, 0.05, 1), metallic=0.2, roughness=0.2,
    emission=(0.12, 0.75, 1.0), emission_strength=7.0,
)
mat_ped_amber = new_mat(
    "MAT_Pedestal_Glow_Amber", base=(0.04, 0.022, 0.008, 1), metallic=0.2, roughness=0.2,
    emission=(1.0, 0.5, 0.16), emission_strength=7.0,
)
mat_ped_pad = new_mat(
    "MAT_Pedestal_Pad", base=(0.02, 0.05, 0.07, 1), metallic=0.3, roughness=0.22,
    emission=(0.1, 0.5, 0.72), emission_strength=1.6,
)
mat_preview_core = new_mat(
    "MAT_PREVIEW_CoreCrystal", base=(0.015, 0.055, 0.09, 1), metallic=0.35, roughness=0.08,
    emission=(0.05, 0.55, 0.95), emission_strength=3.0, coat=0.6,
)


def build_space_world():
    """深空世界：Voronoi 星点 + 低对比蓝紫星云。仅用于 Blender 预览。"""
    world = bpy.data.worlds.new("WORLD_DeepSpace")
    world.use_nodes = True
    nt = world.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputWorld")
    out.location = (820, 0)
    bg = nodes.new("ShaderNodeBackground")
    bg.location = (600, 0)
    links.new(bg.outputs["Background"], out.inputs["Surface"])

    tc = nodes.new("ShaderNodeTexCoord")
    tc.location = (-900, 0)

    # 星点：Voronoi F1 距离 → 紧致色带
    vor = nodes.new("ShaderNodeTexVoronoi")
    vor.location = (-650, 160)
    vor.feature = "F1"
    vor.inputs["Scale"].default_value = 64.0
    vor.inputs["Randomness"].default_value = 1.0
    star_ramp = nodes.new("ShaderNodeValToRGB")
    star_ramp.location = (-420, 160)
    star_ramp.color_ramp.elements[0].position = 0.02
    star_ramp.color_ramp.elements[0].color = (0.95, 0.98, 1.0, 1.0)
    star_ramp.color_ramp.elements[1].position = 0.075
    star_ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)

    # 星云：低频 Noise → 色带
    noise = nodes.new("ShaderNodeTexNoise")
    noise.location = (-650, -180)
    noise.inputs["Scale"].default_value = 2.2
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.62
    noise.inputs["Distortion"].default_value = 0.35
    neb_ramp = nodes.new("ShaderNodeValToRGB")
    neb_ramp.location = (-420, -180)
    neb_ramp.color_ramp.elements[0].position = 0.40
    neb_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    neb_ramp.color_ramp.elements[1].position = 0.78
    neb_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    mix_neb = nodes.new("ShaderNodeMixRGB")
    mix_neb.location = (-120, -140)
    mix_neb.inputs["Color1"].default_value = (0.001, 0.002, 0.008, 1.0)  # 深空底色
    mix_neb.inputs["Color2"].default_value = (0.020, 0.030, 0.085, 1.0)  # 蓝紫星云
    neb_fac = nodes.new("ShaderNodeMath")
    neb_fac.location = (-250, -330)
    neb_fac.operation = "MULTIPLY"
    neb_fac.inputs[1].default_value = 0.55

    mix_star = nodes.new("ShaderNodeMixRGB")
    mix_star.location = (140, 40)
    mix_star.inputs["Color2"].default_value = (0.82, 0.90, 1.0, 1.0)

    links.new(tc.outputs["Generated"], vor.inputs["Vector"])
    links.new(tc.outputs["Generated"], noise.inputs["Vector"])
    links.new(vor.outputs["Distance"], star_ramp.inputs["Fac"])
    links.new(noise.outputs["Fac"], neb_ramp.inputs["Fac"])
    links.new(neb_ramp.outputs["Color"], neb_fac.inputs[0])
    links.new(neb_fac.outputs["Value"], mix_neb.inputs["Fac"])
    links.new(mix_neb.outputs["Color"], mix_star.inputs["Color1"])
    links.new(star_ramp.outputs["Color"], mix_star.inputs["Fac"])
    links.new(mix_star.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0
    return world


def build_preview_planet():
    """玻璃幕墙外的星球幕景（仅预览，不导出）。"""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=9.5, location=(-6.5, 58.0, 12.5))
    planet = bpy.context.active_object
    planet.name = "PREVIEW_Planet"
    for c in list(planet.users_collection):
        c.objects.unlink(planet)
    col_env.objects.link(planet)
    for poly in planet.data.polygons:
        poly.use_smooth = True
    mat = make_material(
        "MAT_PREVIEW_Planet", base=(0.025, 0.05, 0.12, 1), metallic=0.0, roughness=0.55,
        emission=(0.02, 0.06, 0.18), emission_strength=0.9,
    )
    planet.data.materials.append(mat)

    # 星球暗面/亮面层次：叠加一层半透明大气壳
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=9.72, location=(-6.5, 58.0, 12.5))
    halo = bpy.context.active_object
    halo.name = "PREVIEW_PlanetAtmosphere"
    for c in list(halo.users_collection):
        c.objects.unlink(halo)
    col_env.objects.link(halo)
    for poly in halo.data.polygons:
        poly.use_smooth = True
    mat_h = make_material(
        "MAT_PREVIEW_PlanetHalo", base=(0.08, 0.25, 0.55, 1), metallic=0.0, roughness=0.4,
        emission=(0.08, 0.3, 0.65), emission_strength=1.6, alpha=0.12, blended=True,
    )
    halo.data.materials.append(mat_h)
    halo.hide_render = False
    return planet


scene = bpy.context.scene
scene.world = build_space_world()
build_preview_planet()


# --------------------------------------------------------------------------
# 5. 博物馆展台
# --------------------------------------------------------------------------
def setup_mesh_obj(obj, name, mat, collection, smooth=False):
    obj.name = name
    obj.data.name = name
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    collection.objects.link(obj)
    obj.data.materials.clear()
    if mat is not None:
        obj.data.materials.append(mat)
    if smooth:
        for poly in obj.data.polygons:
            poly.use_smooth = True
    return obj


def add_bevel(obj, width=0.018, segments=2):
    select_only(obj)
    mod = obj.modifiers.new("PedestalBevel", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(35)
    try:
        bpy.ops.object.modifier_apply(modifier=mod.name)
    except Exception as exc:
        print("[hall] bevel failed", obj.name, exc)
        try:
            obj.modifiers.remove(mod)
        except Exception:
            pass


def smooth_sides(obj):
    for poly in obj.data.polygons:
        # 仅侧面平滑，上下端面保持硬边，倒角后高光更干净
        poly.use_smooth = abs(poly.normal.z) < 0.5


def build_pedestal(tag: str, x: float, y: float, height: float) -> bpy.types.Object:
    is_center = tag == "CENTER"
    parts = []

    # 底座
    base_r = 1.0 if is_center else 0.74
    base_h = 0.26 if is_center else 0.20
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=base_r, depth=base_h, location=(x, y, base_h / 2))
    base = setup_mesh_obj(bpy.context.active_object, f"{tag}_base", mat_ped_dark, col_ped)
    smooth_sides(base)
    add_bevel(base, 0.022 if is_center else 0.018)
    parts.append(base)

    # 底座青铜饰环
    bpy.ops.mesh.primitive_torus_add(
        major_radius=base_r + 0.008, minor_radius=0.022, major_segments=72, minor_segments=12,
        location=(x, y, base_h),
    )
    trim = setup_mesh_obj(bpy.context.active_object, f"{tag}_trim", mat_ped_bronze, col_ped, smooth=True)
    parts.append(trim)

    # 台身：锥台
    stem_bottom = base_h
    plate_h = 0.16 if is_center else 0.13
    plate_r = 0.64 if is_center else 0.50
    stem_top = height - plate_h
    stem_depth = stem_top - stem_bottom
    r1 = (0.72 if is_center else 0.54)
    r2 = (0.48 if is_center else 0.38)
    bpy.ops.mesh.primitive_cone_add(
        vertices=64, radius1=r1, radius2=r2, depth=stem_depth,
        location=(x, y, stem_bottom + stem_depth / 2),
    )
    stem = setup_mesh_obj(bpy.context.active_object, f"{tag}_stem", mat_ped_dark, col_ped)
    smooth_sides(stem)
    add_bevel(stem, 0.02)
    parts.append(stem)

    # 台面
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=64, radius=plate_r, depth=plate_h, location=(x, y, stem_top + plate_h / 2)
    )
    plate = setup_mesh_obj(bpy.context.active_object, f"{tag}_plate", mat_ped_dark, col_ped)
    smooth_sides(plate)
    add_bevel(plate, 0.022)
    parts.append(plate)

    # 台面发光环（中央展台用暖琥珀色呼应地面光环，其余用冷青色）
    glow_mat = mat_ped_amber if is_center else mat_ped_glow
    ring_r = plate_r - (0.055 if is_center else 0.045)
    bpy.ops.mesh.primitive_torus_add(
        major_radius=ring_r, minor_radius=0.020, major_segments=72, minor_segments=12,
        location=(x, y, height - 0.012),
    )
    ring = setup_mesh_obj(bpy.context.active_object, f"{tag}_ring", glow_mat, col_ped, smooth=True)
    parts.append(ring)

    # 台面发光垫（托起文物）
    pad_r = 0.42 if is_center else 0.30
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=64, radius=pad_r, depth=0.014, location=(x, y, height + 0.008)
    )
    pad = setup_mesh_obj(bpy.context.active_object, f"{tag}_pad", mat_ped_pad, col_ped)
    smooth_sides(pad)
    parts.append(pad)

    # 合并为单个多材质对象
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = base
    bpy.ops.object.join()
    merged = bpy.context.view_layer.objects.active
    merged.name = f"MUSEUM_Pedestal_{tag}"
    merged.data.name = merged.name
    return merged


pedestal_objs = [build_pedestal(tag, x, y, h) for tag, x, y, h in PEDESTALS]
print("[hall] pedestals:", [o.name for o in pedestal_objs])

# 中央展台预放置“零点核心”样件（仅预览，不导出）
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.36, location=(0.0, 2.5, 2.02))
sample = bpy.context.active_object
sample.name = "PREVIEW_Artifact_ZeroPointCore"
for c in list(sample.users_collection):
    c.objects.unlink(sample)
col_sample.objects.link(sample)
sample.scale = (1.25, 1.25, 1.25 * 1.26)
select_only(sample)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
bm = bmesh.new()
bm.from_mesh(sample.data)
rng = random.Random(7)
for v in bm.verts:
    n = v.co.normalized()
    v.co += n * rng.uniform(-0.016, 0.022) * 1.25
bm.normal_update()
bm.to_mesh(sample.data)
bm.free()
for poly in sample.data.polygons:
    poly.use_smooth = False
sample.data.materials.append(mat_preview_core)


# --------------------------------------------------------------------------
# 6. 预览灯光与相机
# --------------------------------------------------------------------------
# 顶光：从环形天窗倾泻的冷蓝主光
add_area_light("LGT_Hall_Skylight", (0.0, 2.0, 13.6), (0.0, 2.0, 0.0), 1500.0, (0.42, 0.62, 1.0), 11.0, col_lights)
# 幕墙侧逆光：勾出建筑结构轮廓
add_area_light("LGT_Hall_Rim", (0.0, 13.0, 8.5), (0.0, -3.0, 3.0), 1000.0, (0.28, 0.52, 1.0), 8.0, col_lights)
# 入口侧柔光：照亮面向相机的柱体与地面
add_area_light("LGT_Hall_FrontFill", (0.0, -14.6, 7.5), (0.0, 2.0, 2.5), 720.0, (0.52, 0.64, 0.92), 9.0, col_lights)

# 每个展台一束顶部重点光
for tag, x, y, h in PEDESTALS:
    is_center = tag == "CENTER"
    add_spot_light(
        f"LGT_Spot_{tag}",
        (x, y - 0.9, 6.8),
        (x, y, h + (0.6 if is_center else 0.35)),
        energy=1500.0 if is_center else 620.0,
        color=(0.36, 0.80, 1.0) if is_center else (0.42, 0.68, 1.0),
        size_deg=30.0 if is_center else 34.0,
        blend=0.55,
        collection=col_lights,
    )

# 地面暖色光环的暖光点缀（与冷色形成对比）
add_point_light("LGT_Warm_Floor_L", (-5.6, 2.5, 0.9), 55.0, (1.0, 0.5, 0.18), 0.9, col_lights)
add_point_light("LGT_Warm_Floor_R", (5.6, 2.5, 0.9), 55.0, (1.0, 0.5, 0.18), 0.9, col_lights)
add_point_light("LGT_Warm_Entry", (0.0, -6.0, 0.6), 40.0, (1.0, 0.55, 0.22), 0.7, col_lights)

# 相机
cam = add_camera("CAM_Review_Hall", (0.0, -13.7, 2.15), (0.0, 3.0, 4.5), 21.0, scene, col_cams)
review_hall = cam

# 用于总览的局部特写相机（中央展台）
cam2 = add_camera("CAM_Review_Core", (2.4, -3.4, 2.2), (0.0, 2.5, 1.85), 42.0, scene, col_cams)
scene.camera = review_hall


# --------------------------------------------------------------------------
# 7. 导出 GLB：按材质合并建筑 + 合并展台
# --------------------------------------------------------------------------
def mesh_tris(obj) -> int:
    return sum(max(1, len(p.vertices) - 2) for p in obj.data.polygons)


def join_copies(objs, name: str, target_col):
    dups = []
    for o in objs:
        d = o.copy()
        d.data = o.data.copy()
        target_col.objects.link(d)
        d.parent = None
        d.matrix_world = o.matrix_world.copy()
        d.hide_viewport = False
        d.hide_set(False)
        d.hide_select = False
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
    select_only(res)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return res


def compact_material_slots(obj):
    """合并后清理未使用的材质槽，减少 GLB primitive 数量。"""
    used = sorted({p.material_index for p in obj.data.polygons})
    if len(used) == len(obj.material_slots):
        return
    remap = {old: new for new, old in enumerate(used)}
    mats = [obj.material_slots[i].material for i in used]
    for p in obj.data.polygons:
        p.material_index = remap[p.material_index]
    obj.data.materials.clear()
    for m in mats:
        obj.data.materials.append(m)


export_objs = []
arch_meshes = [o for o in col_arch.objects if o.type == "MESH"]
groups = defaultdict(list)
for o in arch_meshes:
    key = tuple(s.material.name if s.material else "(none)" for s in o.material_slots)
    groups[key].append(o)

for idx, (key, objs) in enumerate(sorted(groups.items(), key=lambda kv: -sum(mesh_tris(o) for o in kv[1]))):
    label = key[0].replace("MAT_", "") if key else "none"
    res = join_copies(objs, f"HALL_{idx:02d}_{label}", col_export)
    compact_material_slots(res)
    export_objs.append(res)

# 展台合并为一个多材质对象
ped_export = join_copies(pedestal_objs, "HALL_MuseumPedestals", col_export)
compact_material_slots(ped_export)
export_objs.append(ped_export)

bpy.context.view_layer.update()
tri_export = sum(mesh_tris(o) for o in export_objs)
export_glb(OUT_GLB, export_objs)
print(f"[hall] GLB exported: {OUT_GLB} meshes={len(export_objs)} tris={tri_export}")

# 导出统计（在清理临时对象之前收集，供 Web 端碰撞/走位与性能核对）
glb_materials = set()
for o in export_objs:
    for s in o.material_slots:
        if s.material:
            glb_materials.add(s.material.name)
mesh_count_export = len(export_objs)
arch_bounds = [o.matrix_world @ Vector(c) for o in col_arch.objects if o.type == "MESH" for c in o.bound_box]
stats = {
    "source": "sci-fi_facility.blend / Z01 Atrium",
    "removed": dict(removed),
    "converted": converted,
    "glb": str(OUT_GLB.relative_to(ROOT)).replace("\\", "/"),
    "glb_bytes": OUT_GLB.stat().st_size if OUT_GLB.exists() else 0,
    "export_meshes": mesh_count_export,
    "export_materials": sorted(glb_materials),
    "export_tris": tri_export,
    "editable_objects": len(col_arch.objects),
    "editable_tris": sum(mesh_tris(o) for o in col_arch.objects if o.type == "MESH"),
    "arch_bbox": {
        "min": [round(min(p[i] for p in arch_bounds), 2) for i in range(3)],
        "max": [round(max(p[i] for p in arch_bounds), 2) for i in range(3)],
    },
    "pedestals": [{"tag": t, "x": x, "y": y, "top_z": h} for t, x, y, h in PEDESTALS],
}
OUT_STATS.parent.mkdir(parents=True, exist_ok=True)
OUT_STATS.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

# 清理导出临时对象（.blend 中仅保留可编辑的原始分组对象 + 展台 + 预览集合）
for o in list(col_export.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.data.collections.remove(col_export)
bpy.context.view_layer.update()


# --------------------------------------------------------------------------
# 8. 保存工程与渲染
# --------------------------------------------------------------------------
scene.camera = review_hall
bpy.context.preferences.filepaths.save_version = 0
OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND), copy=False)

OUT_PREVIEW.mkdir(parents=True, exist_ok=True)
if QUICK:
    setup_cycles(scene, 800, 450, samples=16, exposure=0.35)
    render_still(scene, OUT_PREVIEW / "00_hall_quick.png")
else:
    setup_cycles(scene, 1600, 900, samples=56, exposure=0.35)
    render_still(scene, OUT_PREVIEW / "00_hall_deepspace.png")

print("[hall] stats:", json.dumps(stats, ensure_ascii=False))
print("[hall] DONE")
