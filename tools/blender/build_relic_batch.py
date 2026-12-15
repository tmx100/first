"""S1 其余 4 件文物批量建模：完整 GLB + 预切碎片 GLB + 预览渲染。

运行（可只跑其中几件）：
    "F:/develop/Blender 5.2/blender.exe" -b --python tools/blender/build_relic_batch.py
    "F:/develop/Blender 5.2/blender.exe" -b --python tools/blender/build_relic_batch.py -- --only R03,R05
    "F:/develop/Blender 5.2/blender.exe" -b --python tools/blender/build_relic_batch.py -- --quick   # 低采样调试

每件文物产出：
    assets/blender/artifacts/<code>.blend
    assets/exports/<code>.glb              完整文物（单网格，原点位于几何中心）
    assets/exports/<code>_fragments.glb    预切碎片（每片独立 mesh，坐标与完整文物同空间）
    assets/review/artifacts/<code>_whole.png / <code>_fragments.png
    assets/tmp/artifacts_stats.json        统计汇总（按 code 累积）
"""
from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bl_common import (  # noqa: E402
    add_area_light,
    ensure_collection,
    export_glb,
    make_material,
    move_to_collection,
    render_still,
    reset_scene,
    setup_cycles,
)

ROOT = Path(__file__).resolve().parents[2]
EXPORT_DIR = ROOT / "assets" / "exports"
BLEND_DIR = ROOT / "assets" / "blender" / "artifacts"
REVIEW_DIR = ROOT / "assets" / "review" / "artifacts"
STATS_FILE = ROOT / "assets" / "tmp" / "artifacts_stats.json"

ARGS = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
QUICK = "--quick" in ARGS
ONLY: set[str] = set()
for i, a in enumerate(ARGS):
    if a == "--only" and i + 1 < len(ARGS):
        ONLY = {s.strip() for s in ARGS[i + 1].split(",") if s.strip()}

# 旋转便捷常量（弧度）
RX90 = (math.radians(90), 0.0, 0.0)
RY90 = (0.0, math.radians(90), 0.0)


# ==========================================================================
# 通用：单件文物工作区
# ==========================================================================
class RelicSession:
    """为一件文物准备干净场景、部件收集与通用操作。"""

    def __init__(self, code: str, title: str):
        self.code = code
        self.title = title
        reset_scene()
        self.scene = bpy.context.scene
        self.scene.name = f"Relic_{code}"
        self.scene.unit_settings.system = "METRIC"
        self.scene.unit_settings.scale_length = 1.0
        self.col_art = ensure_collection("ARTIFACT")
        self.col_frag = ensure_collection("FRAGMENTS")
        self.col_studio = ensure_collection("STUDIO_Preview")
        self.parts: list[bpy.types.Object] = []
        self.mat_inner: bpy.types.Material | None = None
        self.whole: bpy.types.Object | None = None
        self.fragments: list[bpy.types.Object] = []

    # ---------------- 部件创建 ----------------
    def _finish(self, mat, location, rotation, scale, smooth: bool, name: str):
        obj = bpy.context.active_object
        m = (
            Matrix.Translation(Vector(location))
            @ Euler(rotation, "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal(Vector((scale[0], scale[1], scale[2], 1.0)))
        )
        obj.matrix_world = m
        obj.data.transform(m)  # 把变换烘焙进顶点，便于后续 join / 切割
        obj.matrix_world = Matrix.Identity(4)
        obj.name = name
        obj.data.name = name
        obj.data.materials.append(mat)
        for p in obj.data.polygons:
            p.use_smooth = smooth
        self.parts.append(obj)
        return obj

    def torus(self, mat, major, minor, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), name="Torus", seg=(56, 14)):
        bpy.ops.mesh.primitive_torus_add(major_segments=seg[0], minor_segments=seg[1], major_radius=major, minor_radius=minor)
        return self._finish(mat, loc, rot, scale, True, name)

    def cone(self, mat, r1, r2, depth, verts=24, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), name="Cone", smooth=False):
        bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=depth)
        return self._finish(mat, loc, rot, scale, smooth, name)

    def cylinder(self, mat, radius, depth, verts=24, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), name="Cyl", smooth=True):
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth)
        return self._finish(mat, loc, rot, scale, smooth, name)

    def cube(self, mat, dims, loc=(0, 0, 0), rot=(0, 0, 0), name="Box", smooth=False):
        bpy.ops.mesh.primitive_cube_add(size=1.0)
        return self._finish(mat, loc, rot, dims, smooth, name)

    def ico(self, mat, radius, subdiv=1, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), name="Gem", smooth=False):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=radius)
        return self._finish(mat, loc, rot, scale, smooth, name)

    # ---------------- 合并 / 居中 ----------------
    def join_as_whole(self, name: str):
        bpy.ops.object.select_all(action="DESELECT")
        for o in self.parts:
            o.select_set(True)
        bpy.context.view_layer.objects.active = self.parts[0]
        bpy.ops.object.join()
        whole = bpy.context.view_layer.objects.active
        move_to_collection(whole, self.col_art)
        whole.name = name
        whole.data.name = name

        # 以几何包围盒中心作为原点（前端 transform.position 即物体中心）
        xs = [v.co.x for v in whole.data.vertices]
        ys = [v.co.y for v in whole.data.vertices]
        zs = [v.co.z for v in whole.data.vertices]
        center = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2))
        whole.data.transform(Matrix.Translation(-center))
        whole.data.update()
        whole["artifact_role"] = "whole"
        self.whole = whole
        return whole

    # ---------------- 切割 ----------------
    def _bisect_half(self, src, name, plane_co, plane_no, keep_positive: bool):
        obj = src.copy()
        obj.data = src.data.copy()
        obj.name = name
        obj.data.name = name
        move_to_collection(obj, self.col_frag)

        # 找到 / 追加内层材质槽
        inner_idx = None
        for i, m in enumerate(obj.data.materials):
            if m is self.mat_inner:
                inner_idx = i
                break
        if inner_idx is None:
            inner_idx = len(obj.data.materials)
            obj.data.materials.append(self.mat_inner)

        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.bisect(
            plane_co=plane_co,
            plane_no=plane_no,
            clear_inner=keep_positive,
            clear_outer=not keep_positive,
            use_fill=True,
            threshold=1e-5,
        )
        bpy.ops.object.mode_set(mode="OBJECT")

        # 切面封口位于切割平面上：改用发光内层材质；所有碎片保持硬边
        for poly in obj.data.polygons:
            if abs((poly.center - plane_co).dot(plane_no)) < 3e-3:
                poly.material_index = inner_idx
            poly.use_smooth = False
        obj["artifact_role"] = "fragment"
        return obj

    @staticmethod
    def _bbox_center(obj):
        xs = [v.co.x for v in obj.data.vertices]
        ys = [v.co.y for v in obj.data.vertices]
        zs = [v.co.z for v in obj.data.vertices]
        return Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2))

    @staticmethod
    def _bbox_volume(obj):
        xs = [v.co.x for v in obj.data.vertices]
        ys = [v.co.y for v in obj.data.vertices]
        zs = [v.co.z for v in obj.data.vertices]
        return max((max(xs) - min(xs)) * (max(ys) - min(ys)) * (max(zs) - min(zs)), 1e-9)

    def make_fragments(self, count: int, seed: int):
        base = self.whole.copy()
        base.data = self.whole.data.copy()
        base.name = f"FRAG_{self.code}_00"
        base.data.name = base.name
        move_to_collection(base, self.col_frag)
        base["artifact_role"] = "fragment"

        pieces = [base]
        rng = random.Random(seed)
        attempts = 0
        while len(pieces) < count and attempts < count * 14:
            attempts += 1
            # 每次切体积最大的碎片，保证碎片大小相对均匀
            idx = max(range(len(pieces)), key=lambda i: self._bbox_volume(pieces[i]))
            piece = pieces.pop(idx)
            if len(piece.data.polygons) < 8:
                pieces.append(piece)
                continue

            cut_ok = False
            for _ in range(10):
                normal = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
                if normal.length < 0.25:
                    continue
                normal.normalize()
                center = self._bbox_center(piece)
                center += Vector((rng.uniform(-0.03, 0.03), rng.uniform(-0.03, 0.03), rng.uniform(-0.03, 0.03)))
                pos = self._bisect_half(piece, piece.name + "_p", center, normal, True)
                neg = self._bisect_half(piece, piece.name + "_n", center, normal, False)
                if not (pos.data.polygons and neg.data.polygons):
                    bpy.data.objects.remove(pos, do_unlink=True)
                    bpy.data.objects.remove(neg, do_unlink=True)
                    continue
                if self._bbox_volume(pos) < 3e-5 or self._bbox_volume(neg) < 3e-5:
                    bpy.data.objects.remove(pos, do_unlink=True)
                    bpy.data.objects.remove(neg, do_unlink=True)
                    continue
                bpy.data.objects.remove(piece, do_unlink=True)
                pieces.extend([pos, neg])
                cut_ok = True
                break
            if not cut_ok:
                pieces.append(piece)

        pieces.sort(key=lambda o: (round(self._bbox_center(o).x, 2), round(self._bbox_center(o).z, 2)))
        for i, obj in enumerate(pieces):
            obj.name = f"FRAG_{self.code}_{i:02d}"
            obj.data.name = obj.name
        self.fragments = pieces
        return pieces

    # ---------------- 摄影棚与渲染 ----------------
    def setup_studio(self, radius: float, z_floor: float):
        """与零点核心同风格的深空摄影棚：深蓝背景 + 冷主光 + 蓝轮廓 + 暖补光。"""
        bpy.ops.mesh.primitive_plane_add(size=radius * 12, location=(0, 0, z_floor))
        floor = bpy.context.active_object
        floor.name = "STUDIO_Floor"
        move_to_collection(floor, self.col_studio)
        mat_floor = make_material("STUDIO_FloorMat", base=(0.012, 0.02, 0.038, 1.0), metallic=0.72, roughness=0.16)
        floor.data.materials.append(mat_floor)

        world = bpy.data.worlds.new("WORLD_DeepSpaceStudio")
        world.use_nodes = True
        nt = world.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputWorld")
        bg = nt.nodes.new("ShaderNodeBackground")
        bg.inputs["Color"].default_value = (0.003, 0.007, 0.017, 1.0)
        bg.inputs["Strength"].default_value = 0.55
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
        self.scene.world = world

        k = radius / 0.45  # 以零点核心（半径 0.45）为基准等比缩放灯光位置与功率
        d = k
        add_area_light("LGT_Key_Cool", (-1.7 * d, -2.0 * d, 2.0 * d), (0, 0, 0), 420.0 * k * k, (0.72, 0.9, 1.0), 1.2 * k, self.col_studio)
        add_area_light("LGT_Rim_Blue", (1.9 * d, 1.2 * d, 1.0 * d), (0, 0, 0), 620.0 * k * k, (0.22, 0.55, 1.0), 0.8 * k, self.col_studio)
        add_area_light("LGT_Kicker_Warm", (1.4 * d, -1.8 * d, 0.1 * d), (0, 0, 0), 200.0 * k * k, (1.0, 0.55, 0.25), 0.7 * k, self.col_studio)
        add_area_light("LGT_Top_Soft", (0.0, 0.3 * d, 2.8 * d), (0, 0, 0), 60.0 * k * k, (0.55, 0.75, 1.0), 1.6 * k, self.col_studio)
        add_area_light("LGT_BackWhite", (-0.6 * d, 2.6 * d, 1.9 * d), (0, 0, 0), 180.0 * k * k, (0.85, 0.94, 1.0), 1.0 * k, self.col_studio)

        cam_data = bpy.data.cameras.new("CAM_Product")
        cam_data.lens = 58.0
        cam = bpy.data.objects.new("CAM_Product", cam_data)
        self.col_studio.objects.link(cam)
        cam.location = Vector((0.95 * d, -2.98 * d, 0.66 * d))
        look_at_local(cam, (0.0, 0.0, 0.02))
        self.scene.camera = cam
        return cam, cam_data

    def render_previews(self, cam, cam_data, radius: float, samples_whole: int, samples_frag: int):
        REVIEW_DIR.mkdir(parents=True, exist_ok=True)
        whole_png = REVIEW_DIR / f"{self.code}_whole.png"
        frag_png = REVIEW_DIR / f"{self.code}_fragments.png"

        setup_cycles(self.scene, 960 if QUICK else 1280, 640 if QUICK else 960, samples=18 if QUICK else samples_whole, exposure=0.0)
        render_still(self.scene, whole_png)

        # 碎片观测图：把碎片稍微散开、缩小后渲染（不改 .blend 中的位置）
        self.whole.hide_render = True
        self.whole.hide_set(True)
        rng = random.Random(99)
        for f in self.fragments:
            f.hide_render = False
            f.hide_set(False)
            c = self._bbox_center(f)
            direction = c.normalized() if c.length > 1e-4 else Vector((0, 0, 1))
            spread = rng.uniform(0.26, 0.46)
            f.location = direction * spread + Vector((0, 0, 0.06 + rng.uniform(-0.04, 0.08)))
            f.scale = (0.86, 0.86, 0.86)

        d = radius / 0.45
        cam.location = Vector((1.15 * d, -4.05 * d, 1.02 * d))
        cam_data.lens = 55.0
        look_at_local(cam, (0.0, 0.0, 0.05))
        setup_cycles(self.scene, 960 if QUICK else 1280, 640 if QUICK else 960, samples=14 if QUICK else samples_frag, exposure=0.0)
        render_still(self.scene, frag_png)
        return whole_png, frag_png


def look_at_local(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def mesh_tris(obj) -> int:
    return sum(max(1, len(p.vertices) - 2) for p in obj.data.polygons)


def run_relic(code: str, title: str, builder, frag_count: int, seed: int, samples_whole=56, samples_frag=36):
    """构建 → 导出 → 渲染 → 统计 的完整流水线。"""
    sess = RelicSession(code, title)
    mat_inner = builder(sess)  # builder 返回该文物的内层发光材质
    sess.mat_inner = mat_inner
    whole = sess.join_as_whole(f"ART_{code}_Whole")

    # 尺寸统计
    xs = [v.co.x for v in whole.data.vertices]
    ys = [v.co.y for v in whole.data.vertices]
    zs = [v.co.z for v in whole.data.vertices]
    size = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
    radius = max(size) / 2

    print(f"[batch] {code} built: {len(whole.data.vertices)} verts, {mesh_tris(whole)} tris, size={tuple(round(s, 3) for s in size)}")

    # 预切碎片
    fragments = sess.make_fragments(frag_count, seed)
    print(f"[batch] {code} fragments: {len(fragments)}")

    # 导出 GLB
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    glb = EXPORT_DIR / f"{code}.glb"
    frag_glb = EXPORT_DIR / f"{code}_fragments.glb"
    whole.hide_render = False
    whole.hide_set(False)
    export_glb(glb, [whole])
    export_glb(frag_glb, fragments)

    # 保存工程（碎片默认隐藏）
    for f in fragments:
        f.hide_render = True
        f.hide_set(True)
    whole.hide_render = False
    whole.hide_set(False)
    BLEND_DIR.mkdir(parents=True, exist_ok=True)
    blend = BLEND_DIR / f"{code}.blend"
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(blend), copy=False)

    # 摄影棚与预览
    cam, cam_data = sess.setup_studio(radius, -max(size[2] / 2, radius * 0.8) - 0.04)
    whole_png, frag_png = sess.render_previews(cam, cam_data, radius, samples_whole, samples_frag)

    stats = json.loads(STATS_FILE.read_text(encoding="utf-8")) if STATS_FILE.exists() else {}
    stats[code] = {
        "title": title,
        "size": [round(s, 3) for s in size],
        "radius": round(radius, 3),
        "whole": {"verts": len(whole.data.vertices), "tris": mesh_tris(whole), "glb": str(glb.relative_to(ROOT)).replace("\\", "/"), "glb_bytes": glb.stat().st_size},
        "fragments": {"count": len(fragments), "tris_total": sum(mesh_tris(f) for f in fragments), "glb": str(frag_glb.relative_to(ROOT)).replace("\\", "/"), "glb_bytes": frag_glb.stat().st_size},
        "blend_bytes": blend.stat().st_size,
        "previews": [str(whole_png.relative_to(ROOT)).replace("\\", "/"), str(frag_png.relative_to(ROOT)).replace("\\", "/")],
    }
    STATS_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATS_FILE.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[batch] {code} DONE")


# ==========================================================================
# R02 · 环启星盘（Halo-Archive Dial）
# 青铜外环 + 倾斜内环 + 八根辐条 + 琥珀色星图核心
# ==========================================================================
def build_halo_archive(sess: RelicSession):
    mat_bronze = make_material("MAT_Dial_Bronze", base=(0.42, 0.28, 0.13, 1.0), metallic=0.9, roughness=0.28)
    mat_steel = make_material("MAT_Dial_Steel", base=(0.07, 0.09, 0.13, 1.0), metallic=0.85, roughness=0.3)
    mat_amber = make_material("MAT_Dial_AmberGlow", base=(0.25, 0.14, 0.04, 1.0), emission=(1.0, 0.55, 0.15), emission_strength=1.15, metallic=0.1, roughness=0.25)
    mat_inner = make_material("MAT_Dial_FragmentInner", base=(0.55, 0.33, 0.12, 1.0), emission=(1.0, 0.62, 0.24), emission_strength=1.25, roughness=0.3)

    # 外环（竖直，面向 -Y 相机）
    sess.torus(mat_bronze, 0.42, 0.04, rot=RX90, name="Dial_OuterRing", seg=(64, 16))
    # 内环（略微倾斜，增加纵深）
    sess.torus(mat_steel, 0.30, 0.024, rot=(math.radians(90), math.radians(14), 0), name="Dial_InnerRing")
    # 中央轮毂
    sess.cylinder(mat_bronze, 0.095, 0.11, rot=RX90, name="Dial_Hub", smooth=False)
    # 中央星图核心（琥珀发光）
    sess.ico(mat_amber, 0.105, subdiv=1, scale=(1.0, 0.85, 1.15), name="Dial_CoreGem")
    # 8 根辐条：连接轮毂与内环
    for k in range(8):
        a = math.radians(k * 45 + 22.5)
        r = 0.195
        sess.cube(mat_steel, (0.215, 0.028, 0.026), loc=(math.cos(a) * r, 0, math.sin(a) * r), rot=(0, -a, 0), name=f"Dial_Spoke_{k}")
    # 外环上的 4 个刻度块
    for k in range(4):
        a = math.radians(k * 90 + 45)
        sess.cube(mat_bronze, (0.075, 0.085, 0.115), loc=(math.cos(a) * 0.42, 0, math.sin(a) * 0.42), rot=(0, -a, 0), name=f"Dial_Marker_{k}")
    # 顶部小挂环
    sess.torus(mat_bronze, 0.05, 0.016, loc=(0, 0, 0.485), rot=RX90, name="Dial_Crown")
    return mat_inner


# ==========================================================================
# R03 · 曲率仪·三环（Curvature Gyro）
# 三只不同朝向的钛环 + 紫罗兰能量核心 + 上下指针
# ==========================================================================
def build_curvature_gyro(sess: RelicSession):
    mat_titan = make_material("MAT_Gyro_Titanium", base=(0.42, 0.5, 0.6, 1.0), metallic=0.9, roughness=0.22, coat=0.3)
    mat_midnight = make_material("MAT_Gyro_Midnight", base=(0.05, 0.06, 0.1, 1.0), metallic=0.8, roughness=0.3)
    mat_violet = make_material("MAT_Gyro_VioletGlow", base=(0.16, 0.08, 0.3, 1.0), emission=(0.55, 0.32, 1.0), emission_strength=1.25, metallic=0.05, roughness=0.24)
    mat_inner = make_material("MAT_Gyro_FragmentInner", base=(0.3, 0.2, 0.55, 1.0), emission=(0.68, 0.45, 1.0), emission_strength=1.25, roughness=0.3)

    # 环 A：XZ 平面（正对相机）
    sess.torus(mat_titan, 0.36, 0.026, rot=RX90, name="Gyro_RingA", seg=(64, 14))
    # 环 B：YZ 平面（侧向）
    sess.torus(mat_titan, 0.33, 0.024, rot=RY90, name="Gyro_RingB", seg=(64, 14))
    # 环 C：默认水平放置，再倾斜
    sess.torus(mat_midnight, 0.30, 0.022, rot=(math.radians(32), 0, math.radians(18)), name="Gyro_RingC", seg=(64, 12))
    # 能量核心（二十面体细分 1 → 更像多面晶核）
    sess.ico(mat_violet, 0.15, subdiv=1, rot=(0.35, 0.2, 0.1), name="Gyro_Core")
    # 核心外第二层小晶体壳（哑光深色）
    # 上下指针
    sess.cone(mat_titan, 0.05, 0.006, 0.2, verts=12, loc=(0, 0, 0.27), name="Gyro_NeedleTop")
    sess.cone(mat_titan, 0.05, 0.006, 0.2, verts=12, loc=(0, 0, -0.27), rot=(math.radians(180), 0, 0), name="Gyro_NeedleBottom")
    # 环 A 上的四个配重球
    for k in range(4):
        a = math.radians(k * 90)
        sess.ico(mat_violet, 0.032, subdiv=1, loc=(math.cos(a) * 0.36, 0, math.sin(a) * 0.36), name=f"Gyro_Node_{k}")
    return mat_inner


# ==========================================================================
# R04 · 棱镜碑（Prism Obelisk）
# 六棱晶体方尖碑 + 青铜基座 + 三枚悬浮碎晶
# ==========================================================================
def build_prism_obelisk(sess: RelicSession):
    mat_prism = make_material("MAT_Prism_Crystal", base=(0.08, 0.05, 0.2, 1.0), metallic=0.3, roughness=0.08, emission=(0.45, 0.22, 0.95), emission_strength=0.22, coat=0.9)
    mat_gold = make_material("MAT_Prism_GoldTrim", base=(0.48, 0.34, 0.12, 1.0), metallic=0.9, roughness=0.25)
    mat_magenta = make_material("MAT_Prism_MagentaGlow", base=(0.3, 0.08, 0.25, 1.0), emission=(1.0, 0.3, 0.8), emission_strength=1.15, metallic=0.05, roughness=0.25)
    mat_inner = make_material("MAT_Prism_FragmentInner", base=(0.36, 0.24, 0.6, 1.0), emission=(0.78, 0.45, 1.0), emission_strength=1.25, roughness=0.3)

    # 主碑体：六棱锥台
    sess.cone(mat_prism, 0.2, 0.055, 0.78, verts=6, loc=(0, 0, 0.10), rot=(0, 0, math.radians(30)), name="Obelisk_Body")
    # 基座：两层六棱台
    sess.cone(mat_gold, 0.27, 0.22, 0.14, verts=6, loc=(0, 0, -0.36), rot=(0, 0, math.radians(30)), name="Obelisk_Plinth")
    # 束带金环
    sess.torus(mat_gold, 0.19, 0.02, loc=(0, 0, -0.2), rot=(0, 0, math.radians(30)), name="Obelisk_Collar", seg=(6, 10))
    # 碑身中部镶嵌发光晶片（小八面体）
    sess.ico(mat_magenta, 0.055, subdiv=1, loc=(0.0, -0.175, 0.12), rot=(0.2, 0.3, 0.0), scale=(0.9, 0.55, 1.5), name="Obelisk_Rune")
    # 三枚悬浮碎晶
    sess.ico(mat_prism, 0.06, subdiv=1, loc=(-0.3, 0.02, 0.18), rot=(0.2, 0.3, 0.5), scale=(0.6, 0.6, 1.25), name="Obelisk_ShardA")
    sess.ico(mat_magenta, 0.048, subdiv=1, loc=(0.29, -0.02, 0.3), rot=(-0.3, 0.4, 0.2), scale=(0.6, 0.6, 1.3), name="Obelisk_ShardB")
    sess.ico(mat_prism, 0.04, subdiv=1, loc=(0.07, 0.03, 0.55), rot=(0.5, 0.1, 0.3), scale=(0.6, 0.6, 1.2), name="Obelisk_ShardC")
    return mat_inner


# ==========================================================================
# R05 · 引力锚（Gravity Anchor）
# 深铁重环 + 四只黄铜夹块 + 中轴悬垂的翡翠能量核
# ==========================================================================
def build_gravity_anchor(sess: RelicSession):
    mat_iron = make_material("MAT_Anchor_Iron", base=(0.03, 0.04, 0.06, 1.0), metallic=0.85, roughness=0.32)
    mat_brass = make_material("MAT_Anchor_Brass", base=(0.5, 0.36, 0.15, 1.0), metallic=0.9, roughness=0.24)
    mat_emerald = make_material("MAT_Anchor_EmeraldGlow", base=(0.03, 0.2, 0.14, 1.0), emission=(0.18, 1.0, 0.72), emission_strength=1.3, metallic=0.05, roughness=0.24)
    mat_inner = make_material("MAT_Anchor_FragmentInner", base=(0.12, 0.4, 0.32, 1.0), emission=(0.35, 1.0, 0.8), emission_strength=1.25, roughness=0.3)

    tilt = math.radians(14)
    # 主环（略微倾斜）
    sess.torus(mat_iron, 0.34, 0.085, loc=(0, 0, 0.08), rot=(tilt, 0, 0), name="Anchor_MainRing", seg=(72, 18))
    # 4 只夹块（沿环 45° 分布）
    for k in range(4):
        a = math.radians(45 + k * 90)
        x, y = math.cos(a) * 0.34, math.sin(a) * 0.34
        z = 0.08 + math.sin(tilt) * (-y)
        sess.cube(mat_brass, (0.13, 0.21, 0.22), loc=(x, y, z), rot=(0, 0, a), name=f"Anchor_Clamp_{k}")
    # 中轴柱
    sess.cylinder(mat_iron, 0.055, 0.36, loc=(0, 0, -0.02), name="Anchor_Column", smooth=False)
    # 能量核心（翡翠发光）
    sess.ico(mat_emerald, 0.135, subdiv=1, loc=(0, 0, -0.17), rot=(0.3, 0.2, 0.1), name="Anchor_Core")
    # 核心托架（上下黄铜环）
    sess.torus(mat_brass, 0.155, 0.02, loc=(0, 0, -0.17), rot=(math.radians(12), 0, math.radians(10)), name="Anchor_CradleA", seg=(48, 10))
    # 底部尖锥
    sess.cone(mat_brass, 0.09, 0.008, 0.2, verts=16, loc=(0, 0, -0.39), rot=(math.radians(180), 0, 0), name="Anchor_Finial")
    # 顶部提环帽
    sess.cone(mat_brass, 0.085, 0.02, 0.13, verts=16, loc=(0, 0, 0.24), name="Anchor_CapTop")
    sess.torus(mat_brass, 0.055, 0.018, loc=(0, 0, 0.33), rot=RX90, name="Anchor_Handle", seg=(40, 10))
    return mat_inner


# ==========================================================================
# 执行
# ==========================================================================
JOBS = [
    ("R02_halo_archive", "环启星盘", build_halo_archive, 16, 20260201),
    ("R03_curvature_gyro", "曲率仪·三环", build_curvature_gyro, 16, 20260302),
    ("R04_prism_obelisk", "棱镜碑", build_prism_obelisk, 18, 20260403),
    ("R05_gravity_anchor", "引力锚", build_gravity_anchor, 16, 20260504),
]

for code, title, builder, frag_n, seed in JOBS:
    if ONLY and not any(code.startswith(prefix) for prefix in ONLY):
        continue
    run_relic(code, title, builder, frag_n, seed)

print("[batch] ALL DONE")
