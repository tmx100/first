# -*- coding: utf-8 -*-
"""生成“南宋·金叶子”贴图图集（不依赖 Blender，用 numpy + Pillow）。

图集 2048×2048，横向 5 列（每列 400×1600 px = 单片 25.2×104.0 mm，等比例像素），逐片独立成图：
  - leaf_gold_basecolor.jpg   sRGB 底色：锤揲金面 + 折痕暗部 + 凹压戳记（深褐积垢）
  - leaf_gold_normal.jpg      切线空间法线（OpenGL 约定，G 向上）：多尺度软 Voronoi 折面 + 戳记 + 折边缝
  - leaf_gold_metalrough.png  glTF 金属/粗糙度贴图：G = 粗糙度，B = 金属度（R 恒 255）
  - leaf_reverse_basecolor.jpg 背面/折边衬底（较暗的暗金斑驳，256×256 平铺）
  - assets/tmp/leaf_texture_preview.png  调试预览（图集 + 戳记局部放大）

运行：
    backend/.venv/Scripts/python.exe tools/blender/make_leaf_textures.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import leaf_spec as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "assets" / "textures" / "leaf"
OUT_BASE = OUT_DIR / "leaf_gold_basecolor.jpg"
OUT_NORMAL = OUT_DIR / "leaf_gold_normal.jpg"
OUT_MR = OUT_DIR / "leaf_gold_metalrough.png"
OUT_REVERSE = OUT_DIR / "leaf_reverse_basecolor.jpg"
PREVIEW = ROOT / "assets" / "tmp" / "leaf_texture_preview.png"

FONT_STAMP = "C:/Windows/Fonts/simkai.ttf"
NORMAL_K = 1.50           # 法线强度系数
SOFT_STAMP = 0.55         # 戳记边缘软化（px）
EDGE_PAD = 6              # 图集列四周外扩像素（防止 mipmap 串色）

# 金色调色板（sRGB 0..1）
C_BRIGHT = np.array([1.000, 0.890, 0.500])
C_MID = np.array([0.920, 0.710, 0.280])
C_DARK = np.array([0.620, 0.400, 0.120])
C_DEEP = np.array([0.310, 0.170, 0.050])
C_WARM = np.array([0.860, 0.600, 0.240])     # 偏橙红的大块色差
C_DIRT = np.array([0.300, 0.155, 0.055])     # 戳记/磕碰处的深褐积垢


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def gauss_blur(arr: np.ndarray, sigma_px: float) -> np.ndarray:
    h, w = arr.shape
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    g = np.exp(-2.0 * (np.pi ** 2) * (sigma_px ** 2) * (fx * fx + fy * fy))
    return np.fft.irfft2(np.fft.rfft2(arr) * g, s=(h, w))


def noise2d(h: int, w: int, beta: float, seed: int, aniso: float = 1.0) -> np.ndarray:
    """频域合成的平滑噪声（均值 0、方差 1），aniso>1 使纹理沿竖向拉长。"""
    rng = np.random.default_rng(seed)
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    k = np.sqrt(fx * fx + (fy * aniso) ** 2)
    k[0, 0] = 1.0
    spec = (rng.normal(size=k.shape) + 1j * rng.normal(size=k.shape)) / (k ** beta)
    spec[0, 0] = 0.0
    n = np.fft.irfft2(spec, s=(h, w))
    n -= n.mean()
    n /= n.std() + 1e-9
    return n


def mix(col: np.ndarray, target: np.ndarray, t: np.ndarray) -> np.ndarray:
    return col + (target - col) * t[..., None]


def smoothstep(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


# ---------------------------------------------------------------------------
# 1. 戳记（竖排朱文戳记，2x 超采样后拼入每列）
# ---------------------------------------------------------------------------
def render_stamp(text: str, w_px: int, h_px: int, ss: int = 3) -> Image.Image:
    """绘制一枚竖排圆角矩形框戳记（文字 + 边框），返回 w_px×h_px 的 L 图。"""
    w4, h4 = max(8, int(round(w_px * ss))), max(8, int(round(h_px * ss)))
    img = Image.new("L", (w4, h4), 0)
    d = ImageDraw.Draw(img)
    bw = max(3, int(round(w4 * 0.085)))
    rad = int(round(w4 * 0.15))
    d.rounded_rectangle([bw // 2, bw // 2, w4 - bw // 2 - 1, h4 - bw // 2 - 1], radius=rad, outline=255, width=bw)
    n = len(text)
    margin = bw * 1.55
    cell = (h4 - 2.0 * margin) / n
    fsize = int(min(cell * 0.96, (w4 - 2.0 * margin) * 1.02))
    fsize = max(8, fsize)
    font = ImageFont.truetype(FONT_STAMP, fsize)
    for i, ch in enumerate(text):
        cy = margin + cell * (i + 0.5)
        # 偏旁/笔画多的字略缩一点，模拟手工钤印的不齐
        f_i = font if i % 2 == 0 else ImageFont.truetype(FONT_STAMP, max(8, int(fsize * 0.95)))
        d.text((w4 / 2.0, cy), ch, font=f_i, fill=255, anchor="mm")
    return img.resize((max(1, int(round(w_px))), max(1, int(round(h_px)))), Image.LANCZOS)


def build_stamp_mask(leaf_idx: int, ss: int = 2) -> np.ndarray:
    cw, ch = S.COL_W * ss, S.COL_H * ss
    col = Image.new("L", (cw, ch), 0)
    for st in S.stamps(leaf_idx):
        w2 = st["w"] / S.LEAF_W * cw
        h2 = st["h"] / S.LEAF_H * ch
        simg = render_stamp(st["text"], w2, h2)
        if abs(st["rot"]) > 1e-6:
            simg = simg.rotate(st["rot"], resample=Image.BICUBIC, expand=True)
        cx = st["u"] * cw
        cy = (1.0 - st["v"]) * ch
        x0 = int(round(cx - simg.width / 2.0))
        y0 = int(round(cy - simg.height / 2.0))
        box = (x0, y0, x0 + simg.width, y0 + simg.height)
        col.paste(ImageChops.lighter(col.crop(box), simg), box)
    col = col.resize((S.COL_W, S.COL_H), Image.LANCZOS)
    arr = np.asarray(col, dtype=np.float32) / 255.0
    return gauss_blur(arr, SOFT_STAMP).astype(np.float64)


# ---------------------------------------------------------------------------
# 2. 单片高度场 + 颜色 + 法线 + 粗糙/金属
# ---------------------------------------------------------------------------
def build_column(leaf_idx: int) -> dict:
    cw, ch = S.COL_W, S.COL_H
    xs = ((np.arange(cw, dtype=np.float32) + 0.5) / cw) * S.LEAF_W
    ys = (1.0 - (np.arange(ch, dtype=np.float32) + 0.5) / ch) * S.LEAF_H
    X = xs[None, :]
    Y = ys[:, None]
    u = X / S.LEAF_W

    # 2.1 揉折褶皱（四层）+ 左折边台阶 + 微起伏
    h = S.wrinkle(X, Y, leaf_idx) + S.seam_w(u)
    micro = noise2d(ch, cw, 1.55, 3100 + leaf_idx, aniso=1.6)
    h = h + 0.0000045 * micro

    # 2.2 戳记下压 + 折边缝线凹槽
    stamp = build_stamp_mask(leaf_idx)
    h = h - S.STAMP_DEPTH * stamp
    seam_c = (S.SEAM_U - u) / 0.0035
    seam_groove = np.exp(-(seam_c ** 2))            # 折缝处一条细凹线
    h = h - 0.00009 * seam_groove

    # 2.3 法线（切线空间，OpenGL：G 向上）
    px = S.LEAF_W / cw
    py = S.LEAF_H / ch
    dhdc = np.zeros_like(h)
    dhd_row = np.zeros_like(h)
    dhdc[:, 1:-1] = (h[:, 2:] - h[:, :-2]) / (2.0 * px)
    dhd_row[1:-1, :] = (h[2:, :] - h[:-2, :]) / (2.0 * py)
    nx = -dhdc * NORMAL_K
    ny = dhd_row * NORMAL_K
    nz = np.ones_like(h)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    normal = np.stack([nx / ln, ny / ln, nz / ln], axis=-1)

    # 2.4 底色
    hb = gauss_blur(h, 9.0)
    conc = hb - h                                    # >0 为凹谷
    conc_s = conc / (conc.std() + 1e-9)
    t = np.clip(0.42 + 0.125 * conc_s, 0.0, 1.0)
    col = np.empty((ch, cw, 3), dtype=np.float64)
    col[:] = C_BRIGHT
    col = mix(col, C_MID, smoothstep(t / 0.42))
    col = mix(col, C_DARK, smoothstep((t - 0.42) / 0.36))
    col = mix(col, C_DEEP, smoothstep((t - 0.78) / 0.22))

    n_big = noise2d(ch, cw, 2.2, 7100 + leaf_idx)
    n_mid = noise2d(ch, cw, 1.5, 7200 + leaf_idx, aniso=1.3)
    n_drip = noise2d(ch, cw, 1.7, 7300 + leaf_idx, aniso=2.6)
    n_spot = noise2d(ch, cw, 1.1, 7400 + leaf_idx)
    col = mix(col, C_WARM, np.clip(0.10 + 0.15 * n_big, 0.0, 0.36))
    col = col * (1.0 + 0.065 * n_mid[..., None] + 0.045 * n_drip[..., None])
    # 稀疏深褐氧化点（如实物上的黑褐小斑点）
    spots = smoothstep((n_spot - 1.95) / 0.45)
    col = mix(col, C_DIRT, 0.72 * spots)
    # 折边缝线处积垢
    col = mix(col, C_DARK, 0.55 * np.clip(gauss_blur(seam_groove, 1.0) * 1.4, 0.0, 1.0))
    # 戳记：凹压处深褐积垢
    stamp_soft = gauss_blur(stamp, 0.8)
    col = mix(col, C_DIRT, np.clip(stamp_soft * 1.02, 0.0, 1.0) * 0.86)
    # 边缘轻微磨暗（剪切边）
    uc = np.minimum(u, 1.0 - u) * cw / 10.0
    vc = np.minimum(Y, S.LEAF_H - Y) / S.LEAF_H * ch / 10.0
    edge = (1.0 - np.clip(np.minimum(uc, vc), 0.0, 1.0)) * 0.35
    col = mix(col, C_DARK, edge)

    base = np.clip(col, 0.0, 1.0)

    # 2.5 粗糙度 / 金属度
    rough = 0.27 + 0.17 * t + 0.05 * n_mid + 0.32 * np.clip(stamp_soft, 0.0, 1.0) + 0.25 * spots
    rough = np.clip(rough, 0.14, 0.86)
    metal = np.clip(1.0 - 0.62 * np.clip(stamp_soft, 0.0, 1.0) - 0.30 * spots, 0.2, 1.0)
    return {"h": h, "base": base, "normal": normal, "rough": rough, "metal": metal, "stamp": stamp}


# ---------------------------------------------------------------------------
# 3. 背面 / 折边衬底（256×256，平铺）
# ---------------------------------------------------------------------------
def build_reverse() -> np.ndarray:
    n = 256
    y, x = np.mgrid[0:n, 0:n].astype(np.float64) / n
    base = np.empty((n, n, 3))
    base[:] = np.array([0.60, 0.42, 0.145])
    wob = np.sin(2 * np.pi * (x * 1.0 + 0.35 * np.sin(2 * np.pi * y))) * 0.5 + 0.5
    n1 = noise2d(n, n, 1.9, 61)
    n2 = noise2d(n, n, 1.2, 62, aniso=2.0)
    col = mix(base, C_DARK, np.clip(0.38 + 0.20 * n1 + 0.16 * (wob - 0.5), 0.0, 1.0))
    col = mix(col, C_MID, np.clip(0.22 + 0.16 * n2, 0.0, 0.5))
    return np.clip(col, 0.0, 1.0)


# ---------------------------------------------------------------------------
# 4. 组装图集
# ---------------------------------------------------------------------------
def pad_col(arr: np.ndarray, pad: int = EDGE_PAD) -> np.ndarray:
    if arr.ndim == 2:
        return np.pad(arr, ((pad, pad), (pad, pad)), mode="edge")
    return np.pad(arr, ((pad, pad), (pad, pad), (0, 0)), mode="edge")


def main() -> int:
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW.parent.mkdir(parents=True, exist_ok=True)

    A = S.ATLAS
    base_atlas = np.empty((A, A, 3), dtype=np.float64)
    base_atlas[:] = C_MID * 0.9
    normal_atlas = np.empty((A, A, 3), dtype=np.float64)
    normal_atlas[:] = np.array([0.5, 0.5, 1.0])
    mr_atlas = np.empty((A, A, 3), dtype=np.float64)
    mr_atlas[:] = np.array([1.0, 0.30, 1.0])

    for i in range(S.N_LEAVES):
        res = build_column(i)
        x0, y0 = S.col_origin(i)
        pb = pad_col(res["base"])[..., :3]
        pn = pad_col(res["normal"])
        pr = pad_col(np.stack([np.ones_like(res["rough"]), res["rough"], res["metal"]], axis=-1))
        base_atlas[y0 - EDGE_PAD:y0 + S.COL_H + EDGE_PAD, x0 - EDGE_PAD:x0 + S.COL_W + EDGE_PAD] = pb
        normal_atlas[y0 - EDGE_PAD:y0 + S.COL_H + EDGE_PAD, x0 - EDGE_PAD:x0 + S.COL_W + EDGE_PAD] = pn * 0.5 + 0.5
        mr_atlas[y0 - EDGE_PAD:y0 + S.COL_H + EDGE_PAD, x0 - EDGE_PAD:x0 + S.COL_W + EDGE_PAD] = pr
        print(f"[leaf-tex] leaf {i}: h range {res['h'].min()*1000:.2f}..{res['h'].max()*1000:.2f} mm  "
              f"base mean {res['base'].mean(axis=(0,1)).round(3)}  rough mean {res['rough'].mean():.3f}  ({time.time()-t0:.1f}s)")

    base_u8 = np.clip(base_atlas * 255.0 + 0.5, 0, 255).astype(np.uint8)
    normal_u8 = np.clip(normal_atlas * 255.0 + 0.5, 0, 255).astype(np.uint8)
    mr_u8 = np.clip(mr_atlas * 255.0 + 0.5, 0, 255).astype(np.uint8)

    Image.fromarray(base_u8, "RGB").save(OUT_BASE, quality=94, subsampling=0, optimize=True)
    Image.fromarray(normal_u8, "RGB").save(OUT_NORMAL, quality=95, subsampling=0, optimize=True)
    # 粗糙/金属度量化到 48 级，PNG 体积可降一个量级
    mr_q = np.round(mr_u8.astype(np.float32) / 255.0 * 47.0) / 47.0 * 255.0
    Image.fromarray(np.clip(mr_q + 0.5, 0, 255).astype(np.uint8), "RGB").save(OUT_MR, optimize=True)
    rev = build_reverse()
    Image.fromarray(np.clip(rev * 255 + 0.5, 0, 255).astype(np.uint8), "RGB").save(OUT_REVERSE, quality=92, optimize=True)

    # 调试预览：左 = 整套图集底色（缩至 1024）；右上 = 第 5 片中部戳记放大；右下 = 同区域法线放大
    pv = Image.new("RGB", (2048, 1024), (245, 245, 245))
    pv.paste(Image.fromarray(base_u8).resize((1024, 1024), Image.LANCZOS), (0, 0))
    x0, y0 = S.col_origin(4)
    box = (x0, y0 + 120, x0 + S.COL_W, y0 + 120 + 400)
    zoom_b = Image.fromarray(base_u8).crop(box).resize((1024, 1024), Image.BICUBIC)
    pv.paste(zoom_b, (1024, 0))
    pv.save(PREVIEW)

    for p in (OUT_BASE, OUT_NORMAL, OUT_MR, OUT_REVERSE):
        print(f"[leaf-tex] {p.name}: {p.stat().st_size/1024:.0f} KB")
    print(f"[leaf-tex] preview: {PREVIEW}")
    print(f"[leaf-tex] done in {time.time()-t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
