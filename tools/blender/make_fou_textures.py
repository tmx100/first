# -*- coding: utf-8 -*-
"""生成“战国·羽人划船纹青铜缶”的纹饰贴图（不依赖 Blender，用 numpy + Pillow）。

纹饰不再刻进几何：弦纹凹槽 + 四组羽人划船纹 + 四条鱼纹全部绘进高度图，再据此导出
  - fou_bronze_basecolor.jpg  sRGB 底色：青铜锈斑 + 凹槽深绿锈 + 凸线磨亮铜色
  - fou_bronze_normal.png     切线空间法线（OpenGL / glTF 约定，G 向上）
贴图 UV：u 为圆周方向（首尾相接，可平铺），v 为高度方向（v=z/H_UV，第 0 行在顶部）。

运行：
    backend/.venv/Scripts/python.exe tools/blender/make_fou_textures.py
产出：
    assets/textures/fou/fou_bronze_basecolor.jpg
    assets/textures/fou/fou_bronze_normal.png
    assets/tmp/fou_texture_preview.png   （调试预览：底色 + 法线并排）
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fou_spec as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "assets" / "textures" / "fou"
OUT_BASE = OUT_DIR / "fou_bronze_basecolor.jpg"
OUT_NORMAL = OUT_DIR / "fou_bronze_normal.png"
PREVIEW = ROOT / "assets" / "tmp" / "fou_texture_preview.png"

# ---- 贴图尺寸与物理比例 ----
W_OUT, H_OUT = 2048, 1024
CIRC = 2.0 * math.pi * S.R_REF            # 展开圆柱周长（米）
H_PHYS = int(round(S.H_UV / CIRC * W_OUT))  # 等比例（方形像素）高度：约 491 px
SS = 2                                     # 超采样倍数

RELIEF_H = 0.0030   # 凸起纹线高度（米）
NORMAL_K = 1.25     # 法线强度系数（略夸张，便于 Web 端可读）


# ---------------------------------------------------------------------------
# 1. 纹样 + 弦纹 高度图（物理等比例坐标上绘制）
# ---------------------------------------------------------------------------
def render_height_phys() -> np.ndarray:
    W, H = W_OUT * SS, H_PHYS * SS
    pxm = W / CIRC  # 像素/米（横纵相等，因为 H/H_UV 与 W/CIRC 一致）
    mask = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(mask)

    def to_px(phi: float, s: float, z: float) -> tuple[float, float]:
        u = (phi + s / S.R_REF - 0.5 * math.pi) / (2.0 * math.pi)
        return u * W, (1.0 - z / S.H_UV) * H

    copies = (-W, 0, W)  # 水平平铺：同一笔画画三份，保证跨 u=0/1 处连续

    def draw_stroke(phi: float, st: dict) -> None:
        pts = st["pts"]
        hw = st["hw"]
        closed = bool(st.get("closed"))
        taper = st.get("taper")
        if taper == "hull":
            # 变宽笔画：沿中心线两侧偏移成多边形填充
            n = len(pts)
            left, right = [], []
            for i, (s, z) in enumerate(pts):
                if i == 0:
                    tx, tz = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
                elif i == n - 1:
                    tx, tz = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
                else:
                    tx, tz = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
                tl = math.hypot(tx, tz) or 1.0
                tx, tz = tx / tl, tz / tl
                ns, nz = -tz, tx
                w = hw * S.hull_taper(i / (n - 1))
                left.append(to_px(phi, s + ns * w, z + nz * w))
                right.append(to_px(phi, s - ns * w, z - nz * w))
            poly = left + right[::-1]
            r = hw * S.hull_taper(0.0) * pxm
            for k in copies:
                d.polygon([(x + k, y) for x, y in poly], fill=255)
                for s, z in (pts[0], pts[-1]):
                    x, y = to_px(phi, s, z)
                    d.ellipse([x + k - r, y - r, x + k + r, y + r], fill=255)
            return

        width_px = max(2, int(round(2.0 * hw * pxm)))
        p = [to_px(phi, s, z) for s, z in pts]
        if closed:
            p = p + [p[0], p[1]]
        r = width_px / 2.0
        for k in copies:
            q = [(x + k, y) for x, y in p]
            d.line(q, fill=255, width=width_px, joint="curve")
            for x, y in (q[0], q[-1]):
                d.ellipse([x - r, y - r, x + r, y + r], fill=255)

    for phi, st in S.all_pattern_strokes():
        draw_stroke(phi, st)

    # 超采样降回物理分辨率，轻模糊形成圆润的浮雕肩部
    mask = mask.resize((W_OUT, H_PHYS), Image.LANCZOS)
    mask = mask.filter(ImageFilter.GaussianBlur(0.85))
    strokes_h = np.asarray(mask, dtype=np.float32) / 255.0 * RELIEF_H

    # 弦纹凹槽（仅依赖 z）
    z_rows = S.H_UV * (1.0 - (np.arange(H_PHYS, dtype=np.float32) + 0.5) / H_PHYS)
    groove = np.zeros(H_PHYS, dtype=np.float32)
    for zg, depth, hw in S.GROOVES:
        dd = np.abs(z_rows - zg)
        c = np.where(dd < hw, np.cos(0.5 * math.pi * np.minimum(dd / hw, 1.0)), 0.0)
        groove -= (c.astype(np.float32) ** 2) * depth
    height_phys = strokes_h + groove[:, None]

    # 拉伸到最终贴图分辨率（物理高度 491 → 1024，竖向约 2.08x）
    himg = Image.fromarray(height_phys.astype(np.float32), mode="F")
    himg = himg.resize((W_OUT, H_OUT), Image.BICUBIC)
    return np.asarray(himg, dtype=np.float64)


# ---------------------------------------------------------------------------
# 2. 法线图
# ---------------------------------------------------------------------------
def make_normal(height: np.ndarray) -> np.ndarray:
    ds = CIRC / W_OUT
    dz = S.H_UV / H_OUT
    # 水平：首尾相接，用 roll 实现环绕差分
    dh_ds = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) / (2.0 * ds)
    # 行号向下增大即 z 减小：dh/drow = (h[r+1]-h[r-1])/2，故 dh/dz = -dh/drow
    dh_dz = -((np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) / (2.0 * dz))
    nx = -dh_ds * NORMAL_K
    ny = -dh_dz * NORMAL_K
    nz = np.ones_like(height)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx / ln, ny / ln, nz / ln
    rgb = np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# 3. 底色（青铜锈色）
# ---------------------------------------------------------------------------
def periodic_noise(h: int, w: int, beta: float, seed: int, aniso: float = 1.0) -> np.ndarray:
    """频域合成的周期平滑噪声（u 方向首尾相接），均值 0、方差 1。"""
    rng = np.random.default_rng(seed)
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    k = np.sqrt(fx * fx + (fy * aniso) ** 2)
    k[0, 0] = 1.0
    spec = (rng.normal(size=k.shape) + 1j * rng.normal(size=k.shape)) / (k ** beta)
    spec[0, 0] = 0.0
    # 去掉极低频，避免整体明暗漂移
    low = np.sqrt(fx * fx + fy * fy) < 1.5
    spec[low] = 0.0
    n = np.fft.irfft2(spec, s=(h, w))
    n -= n.mean()
    n /= n.std() + 1e-9
    return n.astype(np.float64)


def make_basecolor(height: np.ndarray) -> np.ndarray:
    H, W = height.shape
    n_big = periodic_noise(H, W, beta=2.1, seed=11)              # 大块锈斑
    n_mid = periodic_noise(H, W, beta=1.5, seed=23)              # 中频斑驳
    n_fine = periodic_noise(H, W, beta=1.0, seed=37)             # 细颗粒
    n_drip = periodic_noise(H, W, beta=1.9, seed=53, aniso=0.30)  # 竖向流锈痕
    # 矿物绿/蓝锈点：低频噪声取阈值
    n_spot = periodic_noise(H, W, beta=2.4, seed=71)

    def srgb(r, g, b):
        return np.array([r, g, b], dtype=np.float64) / 255.0

    dark = srgb(40, 54, 48)      # 深绿灰锈（凹陷/暗部）
    mid = srgb(76, 88, 64)       # 主体青铜绿
    light = srgb(112, 110, 78)   # 受蚀浅斑
    worn = srgb(146, 120, 72)    # 凸线磨亮的暖铜色
    verdigris = srgb(50, 92, 84) # 凹槽里积存的蓝绿锈
    vlight = srgb(74, 104, 92)   # 斑块状浅蓝绿锈

    t = np.clip(0.5 + 0.40 * n_big + 0.22 * n_mid + 0.08 * n_fine, 0.0, 1.0)
    col = dark[None, None, :] + (mid - dark)[None, None, :] * np.clip(t[..., None] * 1.6, 0.0, 1.0)
    col = np.clip(col, 0, 1)
    hi = np.clip((t - 0.50) / 0.50, 0.0, 1.0)
    col = col + (light - col) * (hi[..., None] * 0.60)
    # 斑块状浅蓝绿锈
    patch = np.clip((n_big - 0.55) * 0.9, 0.0, 1.0) * 0.45
    col = col * (1.0 - patch[..., None]) + vlight[None, None, :] * patch[..., None]

    h_norm = height / RELIEF_H  # 凸线 >0，凹槽 <0
    # 凸线：磨亮的暖铜色（保留一点基底斑驳）
    up = np.clip(h_norm, 0.0, 1.0)
    worn_amt = np.clip(up * 0.80 * (0.85 + 0.15 * n_mid), 0.0, 0.85)
    col = col * (1.0 - worn_amt[..., None]) + worn[None, None, :] * worn_amt[..., None]
    # 凹槽：深绿/蓝绿锈并压暗
    down = np.clip(-h_norm, 0.0, 1.0)
    col = col * (1.0 - 0.55 * down[..., None]) + verdigris[None, None, :] * (0.45 * down[..., None])
    # 竖向流锈痕
    col = col * (1.0 + 0.07 * n_drip[..., None])
    # 零散蓝绿锈点
    spots = np.clip((n_spot - 0.90) * 1.6, 0.0, 1.0) * 0.55
    col = col * (1.0 - spots[..., None]) + verdigris[None, None, :] * spots[..., None]

    rgb = np.clip(col, 0.0, 1.0) * 255.0 + 0.5
    return rgb.astype(np.uint8)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW.parent.mkdir(parents=True, exist_ok=True)

    height = render_height_phys()
    normal = make_normal(height)
    base = make_basecolor(height)

    Image.fromarray(base, "RGB").save(OUT_BASE, quality=91, subsampling=1, optimize=True)
    Image.fromarray(normal, "RGB").save(OUT_NORMAL, optimize=True)

    # 调试预览：底色 | 法线（各缩到 1024 宽后上下拼）
    pv = Image.new("RGB", (1024, 1024), (255, 255, 255))
    pv.paste(Image.fromarray(base).resize((1024, 512), Image.LANCZOS), (0, 0))
    pv.paste(Image.fromarray(normal).resize((1024, 512), Image.LANCZOS), (0, 512))
    pv.save(PREVIEW)

    print(f"[tex] basecolor: {OUT_BASE} ({OUT_BASE.stat().st_size/1024:.0f} KB)")
    print(f"[tex] normal:    {OUT_NORMAL} ({OUT_NORMAL.stat().st_size/1024:.0f} KB)")
    print(f"[tex] height range (mm): {height.min()*1000:.2f} .. {height.max()*1000:.2f}")
    print(f"[tex] preview:   {PREVIEW}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
