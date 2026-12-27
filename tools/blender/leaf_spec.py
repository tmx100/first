# -*- coding: utf-8 -*-
"""南宋·金叶子 的共享规格（纯 numpy，可被普通 Python 与 Blender 内置 Python 共用）。

被两个脚本共用，不依赖 bpy / PIL：
  - tools/blender/make_leaf_textures.py  生成 5 列贴图图集（底色 / 法线 / 粗糙金属度 / 背面）
  - tools/blender/build_leaf.py          建薄片网格（正反面 + 包边 + 折角）并应用贴图

形制（参照馆藏南宋金叶子实物图）：薄金片折叠成长条，多片错落叠放如扇面；
表面满布锤揲/揉折形成的细密褶皱，边角有折回的折角；正面钤盖竖排朱文戳记「陈二郎十分金」。

模型坐标（Blender）：1 单位 = 1 m；Z 向上；金片正面朝 -Y（-Y 为观者方向）。
单片局部坐标：x ∈ [-W/2, W/2]（向右），y = -w（w 为朝观者的法向位移），z ∈ [0, H]（向上）。

贴图图集：2048×2048，自左向右 5 列，每列 400×1600 px 对应单片 25.2×104.0 mm（等比例像素）。
"""
from __future__ import annotations

import math

import numpy as np

# ---------------------------------------------------------------------------
# 1. 实测 / 设定尺寸（米）
# ---------------------------------------------------------------------------
LEAF_W = 0.0252            # 单片宽 2.52 cm
LEAF_H = 0.1040            # 单片长 10.40 cm
LEAF_T = 0.0009            # 折叠多层后的片厚 0.09 cm（含折层，极薄）
N_LEAVES = 5               # 叠放片数

# 左侧折边（竖条折缝）参数
SEAM_U = 0.060             # 折边宽度占比（自左缘起）
SEAM_RISE = 0.00034        # 折边正面高出量（米）
SEAM_BEVEL = 0.006         # 折缝过渡带（占片宽比例）

# 边沿手工剪裁的轻微不齐（米）
EDGE_WOBBLE_X = 0.00034
EDGE_WOBBLE_Y = 0.00042

# ---------------------------------------------------------------------------
# 2. 叠放布局（参照实物图：左后 → 右前，逐片右移、后移、略降）
# ---------------------------------------------------------------------------
STEP_X = 0.0138            # 相邻片横向错位 ≈ 0.548 W
STEP_Y = 0.0062            # 左侧片位于更后方（+Y）
STEP_Z = 0.0019            # 左侧片略高
FAN_YAW_DEG = 13.0         # 整组绕 Z 轴转角（使正面朝向观者右前方，呈三分之二侧视）
LEAF_YAW_JITTER_DEG = [1.4, -0.9, 1.1, -1.3, 0.5]
LEAF_LEAN_DEG = [-2.0, -1.2, -0.4, 0.6, 1.3]   # 各片绕竖轴之外的前后仰（绕 X 轴），负为略后仰

# 顶部左角折角（dog-ear）：折线自左缘 (H-FH) 连到顶缘 (FW, H)，角部沿折线折向背面并翘起
# （折角 < 90° 时折起的小三角在正面看呈暗金色三角，与实物图一致）
FOLD_PARAMS = [
    # (FW, FH, 折角 φ°)
    (0.0141, 0.0148, 56.0),
    (0.0134, 0.0140, 50.0),
    (0.0146, 0.0153, 60.0),
    (0.0132, 0.0139, 46.0),
    (0.0142, 0.0149, 54.0),
]

# ---------------------------------------------------------------------------
# 3. 褶皱高度场（多尺度软 Voronoi 折面叠加，物理单位：米）
#    每层：k 个折面、格胞尺寸 (cx, cy)（cy>cx 使折痕沿竖向拉长）、起伏幅度 amp
# ---------------------------------------------------------------------------
WRINKLE_LAYERS = [
    {"k": 10, "cx": 0.0180, "cy": 0.0300, "amp": 0.00044, "pad": 0.5, "sigma": 0.30, "seed": 101},
    {"k": 28, "cx": 0.0090, "cy": 0.0150, "amp": 0.00032, "pad": 0.35, "sigma": 0.28, "seed": 102},
    {"k": 72, "cx": 0.0046, "cy": 0.0078, "amp": 0.00021, "pad": 0.25, "sigma": 0.27, "seed": 103},
    {"k": 165, "cx": 0.0023, "cy": 0.0038, "amp": 0.000125, "pad": 0.15, "sigma": 0.26, "seed": 104},
]
GEO_LAYER_COUNT = 2        # 几何位移只取前两层（避免网格混叠），贴图法线取全部四层
GEO_LAYER_SCALE = 0.24     # 几何位移相对幅度（只做大势，细节靠法线）

# 戳记（铭文）压入深度与文字
STAMP_DEPTH = 0.00011
STAMP_TEXT_MAIN = "陈二郎十分金"
STAMP_TEXT_SMALL = "十分金"
STAMP_W_MAIN, STAMP_H_MAIN = 0.0050, 0.0240
STAMP_W_SMALL, STAMP_H_SMALL = 0.0040, 0.0146

# 每片戳记位置：(u, v, rot°, 文本类别)；u 为自左缘沿片宽比例，v 为自下缘沿片长比例
STAMP_LAYOUT = [
    [(0.40, 0.802, -3.0, "main"), (0.34, 0.505, 2.0, "main"), (0.28, 0.128, 3.5, "main")],
    [(0.46, 0.826, 2.2, "main"), (0.30, 0.520, -2.0, "main"), (0.40, 0.130, -3.0, "main"), (0.20, 0.300, 1.0, "small")],
    [(0.44, 0.800, 3.0, "main"), (0.40, 0.492, 3.5, "main"), (0.30, 0.126, -2.0, "main")],
    [(0.40, 0.826, -2.0, "main"), (0.28, 0.505, -3.0, "main"), (0.42, 0.130, 2.0, "main"), (0.22, 0.330, -4.0, "small")],
    [(0.74, 0.838, 2.0, "main"), (0.42, 0.500, 3.0, "main"), (0.72, 0.130, -2.0, "main"), (0.18, 0.150, 4.0, "small")],
]

# ---------------------------------------------------------------------------
# 4. 贴图图集布局（像素）
# ---------------------------------------------------------------------------
ATLAS = 2048
COL_W = 400
COL_H = 1600
COL_X0 = 10
COL_Y0 = 24
COL_PITCH = 408
PX_PER_M_X = COL_W / LEAF_W     # ≈ 15873 px/m（6.3e-5 m/px）
PX_PER_M_Y = COL_H / LEAF_H     # ≈ 15385 px/m

assert COL_X0 - 6 >= 0 and COL_X0 + (N_LEAVES - 1) * COL_PITCH + COL_W + 6 <= ATLAS
assert COL_Y0 - 6 >= 0 and COL_Y0 + COL_H + 6 <= ATLAS


def col_origin(leaf_idx: int) -> tuple[int, int]:
    """第 leaf_idx 列在图集中的左上角像素坐标 (x0, y0)。"""
    return COL_X0 + leaf_idx * COL_PITCH, COL_Y0


def atlas_uv(leaf_idx: int, u: float, v: float) -> tuple[float, float]:
    """单片归一化坐标 (u∈[0,1] 自左向右, v∈[0,1] 自下向上) → 图集 UV（Blender 约定 v 向上）。"""
    x0, y0 = col_origin(leaf_idx)
    px = x0 + u * COL_W
    py = y0 + (1.0 - v) * COL_H
    return px / ATLAS, 1.0 - py / ATLAS


# ---------------------------------------------------------------------------
# 5. 叶片位姿（局部 → 世界）
# ---------------------------------------------------------------------------
def leaf_pose(leaf_idx: int) -> dict:
    """返回第 leaf_idx 片的世界位姿：原点（底边中点，fan 居中）与绕 Z 轴 yaw（弧度）。"""
    i = leaf_idx
    x = (i - 2) * STEP_X
    y = (2 - i) * STEP_Y
    z = (2 - i) * STEP_Z
    fan = math.radians(FAN_YAW_DEG)
    xr = x * math.cos(fan) - y * math.sin(fan)
    yr = x * math.sin(fan) + y * math.cos(fan)
    yaw = fan + math.radians(LEAF_YAW_JITTER_DEG[i])
    lean = math.radians(LEAF_LEAN_DEG[i])
    return {"origin": (xr, yr, z), "yaw": yaw, "lean": lean}


# ---------------------------------------------------------------------------
# 6. 褶皱与宏观形变
# ---------------------------------------------------------------------------
def _soft_voronoi_layer(X: np.ndarray, Y: np.ndarray, leaf_idx: int, layer: dict) -> np.ndarray:
    k, cx, cy = layer["k"], layer["cx"], layer["cy"]
    amp, pad, sigma = layer["amp"], layer["pad"], layer["sigma"]
    rng = np.random.default_rng(7919 * (leaf_idx + 1) + layer["seed"] * 31)
    sx = rng.uniform(-pad * cx, LEAF_W + pad * cx, k).astype(np.float32)
    sy = rng.uniform(-pad * cy, LEAF_H + pad * cy, k).astype(np.float32)
    sz = rng.normal(0.0, 1.0, k).astype(np.float32)
    # 域扭曲：把 Voronoi 折线揉成弯曲、不规则的褶皱（沿竖向拉长）
    p = rng.uniform(0.0, 2.0 * math.pi, 4)
    TAU = 2.0 * math.pi
    wx = 0.36 * cx * (np.sin(TAU * Y / (2.6 * cy) + p[0]) + 0.55 * np.sin(TAU * (Y / (1.3 * cy) + X / (2.3 * cx)) + p[1]))
    wy = 0.36 * cy * (np.sin(TAU * X / (2.4 * cx) + p[2]) + 0.50 * np.sin(TAU * (X / (1.2 * cx) - Y / (1.9 * cy)) + p[3]))
    Xa = X + wx.astype(np.float32)
    Ya = Y + wy.astype(np.float32)
    inv_cx, inv_cy = np.float32(1.0 / cx), np.float32(1.0 / cy)
    # 第一遍：最近折面（单位：格胞）；用首个折面确定广播后的形状
    dx = (Xa - sx[0]) * inv_cx
    dy = (Ya - sy[0]) * inv_cy
    d2min = (dx * dx + dy * dy).astype(np.float32, copy=True)
    for j in range(1, k):
        dx = (Xa - sx[j]) * inv_cx
        dy = (Ya - sy[j]) * inv_cy
        np.minimum(d2min, dx * dx + dy * dy, out=d2min)
    # 第二遍：软归属加权
    inv_2s2 = np.float32(1.0 / (2.0 * sigma * sigma))
    num = np.zeros(d2min.shape, dtype=np.float32)
    den = np.zeros(d2min.shape, dtype=np.float32)
    for j in range(k):
        dx = (Xa - sx[j]) * inv_cx
        dy = (Ya - sy[j]) * inv_cy
        w = np.exp(-(dx * dx + dy * dy - d2min) * inv_2s2)
        num += w * sz[j]
        den += w
    return (num / den * amp).astype(np.float64)


def wrinkle(X: np.ndarray, Y: np.ndarray, leaf_idx: int, n_layers: int = len(WRINKLE_LAYERS)) -> np.ndarray:
    """揉折褶皱的法向位移（米，正值朝观者 -Y）。X∈[-W/2,W/2] 或片内坐标（此处 X 取 [0,W]）。"""
    X, Y = np.broadcast_arrays(np.asarray(X, dtype=np.float32), np.asarray(Y, dtype=np.float32))
    out = np.zeros(X.shape, dtype=np.float64)
    for layer in WRINKLE_LAYERS[:n_layers]:
        out += _soft_voronoi_layer(X, Y, leaf_idx, layer)
    return out


def _macro_params(leaf_idx: int) -> list[float]:
    """每片的宏观弯曲参数（确定性随机）。"""
    rng = np.random.default_rng(4200 + leaf_idx * 13)
    return [
        float(rng.uniform(0.00022, 0.00052)),          # 横向鼓凸（中心朝观者）
        float(rng.uniform(-0.00040, 0.00040)),         # 横向侧倾
        float(rng.uniform(-0.00042, 0.00042)),         # 纵向 S 弯
        float(rng.uniform(0.00020, 0.00042)),          # 纵向扭转
        float(rng.uniform(0.0, 2.0 * math.pi)),        # 相位
        float(rng.uniform(-0.00032, 0.00032)),         # 整体前后偏移
    ]


def macro_w(leaf_idx: int, x: np.ndarray, v: np.ndarray) -> np.ndarray:
    """宏观弯曲法向位移（米）。x 为片内横向坐标（[-W/2, W/2]），v∈[0,1] 为自下向上。"""
    a, b, c, d, ph, e = _macro_params(leaf_idx)
    xn = np.asarray(x, dtype=np.float64) / (0.5 * LEAF_W)       # [-1, 1]
    v = np.asarray(v, dtype=np.float64)
    return a * (1.0 - xn * xn) + b * xn + c * np.sin(math.pi * v * 1.15 + ph) + d * xn * (v - 0.5) + e


def seam_w(u: np.ndarray) -> np.ndarray:
    """左侧折边的台阶（u 为 0..1 片宽比例，自左缘起）。"""
    u = np.asarray(u, dtype=np.float64)
    t = np.clip((SEAM_U - u) / SEAM_BEVEL, 0.0, 1.0)
    return SEAM_RISE * (t * t * (3.0 - 2.0 * t))


def wobble_x(u: np.ndarray, v: np.ndarray, leaf_idx: int) -> np.ndarray:
    """左右边沿的轻微不齐（对 x 的修正，米）。"""
    u = np.asarray(u, dtype=np.float64)
    v = np.asarray(v, dtype=np.float64)
    rng = np.random.default_rng(880 + leaf_idx)
    p1, p2, p3 = rng.uniform(0, 2 * math.pi, 3)
    f = (u ** 10 + (1.0 - u) ** 10)
    n = 0.60 * np.sin(2 * math.pi * 1.7 * v + p1) + 0.28 * np.sin(2 * math.pi * 3.4 * v + p2) + 0.12 * np.sin(2 * math.pi * 5.6 * v + p3)
    side = 1.0 - 2.0 * u          # 左缘取 +，右缘取 -
    return EDGE_WOBBLE_X * f * (0.55 * n + 0.45 * np.sign(side) * 0.6)


def wobble_y(u: np.ndarray, v: np.ndarray, leaf_idx: int) -> np.ndarray:
    """上下边沿的轻微不齐（对 y 的修正，米）。"""
    u = np.asarray(u, dtype=np.float64)
    v = np.asarray(v, dtype=np.float64)
    rng = np.random.default_rng(990 + leaf_idx)
    p1, p2 = rng.uniform(0, 2 * math.pi, 2)
    f = (v ** 10 + (1.0 - v) ** 10)
    n = 0.6 * np.sin(2 * math.pi * 2.2 * u + p1) + 0.4 * np.sin(2 * math.pi * 4.6 * u + p2)
    return EDGE_WOBBLE_Y * f * n


def fold_line(leaf_idx: int) -> tuple[float, float, float, float]:
    """折线：A（左缘上距顶 FH 的点）与 B（顶缘上距左缘 FW 的点），片内坐标 (x, z)。"""
    fw, fh, _ = FOLD_PARAMS[leaf_idx]
    A = (-0.5 * LEAF_W, LEAF_H - fh)
    B = (-0.5 * LEAF_W + fw, LEAF_H)
    return A[0], A[1], B[0], B[1]


def stamps(leaf_idx: int) -> list[dict]:
    """第 leaf_idx 片上的戳记列表。"""
    out = []
    for u, v, rot, kind in STAMP_LAYOUT[leaf_idx]:
        if kind == "main":
            text, w, h = STAMP_TEXT_MAIN, STAMP_W_MAIN, STAMP_H_MAIN
        else:
            text, w, h = STAMP_TEXT_SMALL, STAMP_W_SMALL, STAMP_H_SMALL
        out.append({"text": text, "u": u, "v": v, "rot": rot, "w": w, "h": h, "kind": kind})
    return out
