"""Blender 脚本公共工具：材质、灯光、相机、渲染与 GLB 导出。

仅被 tools/blender/build_*.py 使用，在 Blender 5.2 LTS 内置 Python 中运行。
"""
from __future__ import annotations

import math
from pathlib import Path

import bpy
from mathutils import Vector


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def ensure_collection(name: str, parent: bpy.types.Collection | None = None) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(col)
    return col


def move_to_collection(obj: bpy.types.Object, col: bpy.types.Collection) -> None:
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def look_at(obj: bpy.types.Object, target) -> None:
    """让相机 / 灯光 -Z 轴指向目标点。"""
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def make_material(
    name: str,
    base=(0.5, 0.5, 0.5, 1.0),
    metallic: float = 0.0,
    roughness: float = 0.4,
    emission=None,
    emission_strength: float = 0.0,
    alpha: float = 1.0,
    coat: float = 0.0,
    blended: bool = False,
    ior: float = 1.45,
):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*base[:3], 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["IOR"].default_value = ior
    if "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha
    if emission is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emission[:3], 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if coat and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.05
    if blended:
        mat.surface_render_method = "BLENDED"
        mat.use_backface_culling = False
    return mat


def setup_cycles(scene, width: int, height: int, samples: int = 48, exposure: float = 0.0) -> None:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.03
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.use_fast_gi = False

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.render.use_file_extension = True

    scene.view_settings.view_transform = "AgX"
    for look in ("AgX - Medium High Contrast", "AgX - Medium High Contrast Look", "Medium High Contrast"):
        try:
            scene.view_settings.look = look
            break
        except Exception:
            continue
    scene.view_settings.exposure = exposure


def render_still(scene, filepath: str | Path) -> None:
    filepath = str(filepath)
    Path(filepath).parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = filepath
    bpy.ops.render.render(write_still=True)


def export_glb(filepath: str | Path, objects: list[bpy.types.Object], extras: bool = False) -> None:
    """仅导出指定对象为 GLB（Y 轴向上，应用修改器，不含相机与灯光）。

    extras=True 时把对象自定义属性（如分解偏移 explode）写入 glTF node.extras，供前端读取。
    """
    filepath = str(filepath)
    Path(filepath).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.hide_set(False)
        obj.hide_viewport = False
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(
        filepath=filepath,
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_cameras=False,
        export_lights=False,
        export_yup=True,
        export_materials="EXPORT",
        export_texcoords=True,
        export_normals=True,
        export_tangents=False,
        export_extras=extras,
        export_animations=False,
    )


def add_camera(name: str, location, target, lens: float, scene, collection=None):
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens
    cam_data.sensor_width = 36.0
    cam = bpy.data.objects.new(name, cam_data)
    (collection or scene.collection).objects.link(cam)
    cam.location = Vector(location)
    look_at(cam, target)
    scene.camera = cam
    return cam


def add_area_light(name: str, location, target, energy: float, color=(1, 1, 1), size: float = 2.0, collection=None):
    data = bpy.data.lights.new(name, type="AREA")
    data.energy = energy
    data.color = color
    data.shape = "DISK"
    data.size = size
    obj = bpy.data.objects.new(name, data)
    (collection or bpy.context.scene.collection).objects.link(obj)
    obj.location = Vector(location)
    look_at(obj, target)
    return obj


def add_spot_light(
    name: str,
    location,
    target,
    energy: float,
    color=(1, 1, 1),
    size_deg: float = 42.0,
    blend: float = 0.45,
    collection=None,
):
    data = bpy.data.lights.new(name, type="SPOT")
    data.energy = energy
    data.color = color
    data.spot_size = math.radians(size_deg)
    data.spot_blend = blend
    data.shadow_soft_size = 0.25
    obj = bpy.data.objects.new(name, data)
    (collection or bpy.context.scene.collection).objects.link(obj)
    obj.location = Vector(location)
    look_at(obj, target)
    return obj


def add_point_light(name: str, location, energy: float, color=(1, 1, 1), radius: float = 0.3, collection=None):
    data = bpy.data.lights.new(name, type="POINT")
    data.energy = energy
    data.color = color
    data.shadow_soft_size = radius
    obj = bpy.data.objects.new(name, data)
    (collection or bpy.context.scene.collection).objects.link(obj)
    obj.location = Vector(location)
    return obj
