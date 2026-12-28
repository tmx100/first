# -*- coding: utf-8 -*-
"""1958 岸桥贴图生成：蓝/黄/白三套可平铺漆面（底色 / 法线 / 粗糙金属度）+ 机房侧面馆名贴图。

产出（assets/textures/crane/）：
    crane_paint_blue_basecolor.jpg / _normal.jpg / _metalrough.png
    crane_paint_yellow_basecolor.jpg / _normal.jpg / _metalrough.png
    crane_paint_white_basecolor.jpg / _normal.jpg / _metalrough.png
    crane_house_side.png        机房长侧面：白漆板缝 + 港口博物馆馆徽 + CHINA PORT MUSEUM 蓝字
    assets/tmp/crane_texture_preview.png   检查用拼图

运行：
    backend/.venv/Scripts/python.exe tools/blender/make_crane_textures.py
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "assets" / "textures" / "crane"
TMP_DIR = ROOT / "assets" / "tmp"
PREVIEW = TMP_DIR / "crane_texture_preview.png"

TEX = 1024
SEAM = 512                     # 板缝间距（像素，2×2 板）
RIVET_STEP = 32                # 铆钉间距（像素）
RIVET_OFFS = 26                # 铆钉距板缝（像素）

FONT_SERIF_BD = "C:/Windows/Fonts/timesbd.ttf"
FONT_SANS = "C:/Windows/Fonts/msyh.ttc"

# 三套漆面（sRGB 0-255, 粗糙度, 金属度, 磨损强度, 污渍强度）
PAINTS = {
    "blue": {
        "rgb": (28, 80, 130),
        "rough": 0.44,
        "metal": 0.10,
        "wear": 0.80,
        "streak": 0.032,
        "grime": 0.26,
        "seed": 4100,
    },
    "yellow": {
        "rgb": (226, 172, 28),
        "rough": 0.42,
        "metal": 0.08,
        "wear": 0.95,
        "streak": 0.028,
        "grime": 0.28,
        "seed": 5200,
    },
    "white": {
        "rgb": (228, 228, 221),
        "rough": 0.50,
        "metal": 0.03,
        "wear": 0.50,
        "streak": 0.020,
        "grime": 0.22,
        "seed": 6300,
    },
}


# ---------------------------------------------------------------------------
# 周期噪声工具
# ---------------------------------------------------------------------------
def periodic_noise(shape, sigma_x: float, sigma_y: float, seed: int) -> np.ndarray:
    """周期性（可平铺）高斯滤波白噪声，均值 0、标准差 1。"""
    h, w = shape
    rng = np.random.default_rng(seed)
    a = rng.normal(size=(h, w)).astype(np.float32)
    f = np.fft.fft2(a)
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    g = np.exp(-2.0 * (np.pi ** 2) * ((fx * sigma_x) ** 2 + (fy * sigma_y) ** 2))
    out = np.fft.ifft2(f * g).real.astype(np.float32)
    out -= out.mean()
    out /= out.std() + 1e-9
    return out


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def mix(a: np.ndarray, b: np.ndarray, t: np.ndarray) -> np.ndarray:
    if a.ndim == 3 and t.ndim == 2:
        t = t[..., None]
    return a * (1.0 - t) + b * t


# ---------------------------------------------------------------------------
# 钢板漆面
# ---------------------------------------------------------------------------
def seam_and_rivets() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """返回 seam（板缝）、rivet（铆钉）、grime（板缝附近积垢）三个遮罩。"""
    ys, xs = np.mgrid[0:TEX, 0:TEX].astype(np.float32)
    dx = np.minimum(xs % SEAM, SEAM - (xs % SEAM))
    dy = np.minimum(ys % SEAM, SEAM - (ys % SEAM))
    d = np.minimum(dx, dy)
    seam = np.clip(1.0 - d / 2.2, 0.0, 1.0)
    grime = np.clip(1.0 - d / 26.0, 0.0, 1.0) ** 1.6

    rivet = np.zeros((TEX, TEX), dtype=np.float32)
    rr = 4.2
    for k in range(TEX // SEAM):
        base = k * SEAM
        for i in range(0, SEAM, RIVET_STEP):
            pos = i + 14
            if pos >= SEAM:
                continue
            for (cx, cy) in ((base + RIVET_OFFS, base + pos), (base + SEAM - RIVET_OFFS, base + pos),
                             (base + pos, base + RIVET_OFFS), (base + pos, base + SEAM - RIVET_OFFS)):
                x0, x1 = int(cx - rr - 2), int(cx + rr + 3)
                y0, y1 = int(cy - rr - 2), int(cy + rr + 3)
                gx = np.arange(x0, x1, dtype=np.float32)[None, :] - cx
                gy = np.arange(y0, y1, dtype=np.float32)[:, None] - cy
                dist = np.sqrt(gx * gx + gy * gy)
                blob = np.clip(1.0 - dist / rr, 0.0, 1.0) ** 0.65
                # 半球形铆钉：中心亮、边缘收
                blob = np.sqrt(np.clip(1.0 - (dist / rr) ** 2, 0.0, 1.0))
                ix = np.arange(x0, x1) % TEX
                iy = np.arange(y0, y1) % TEX
                rivet[np.ix_(iy, ix)] = np.maximum(rivet[np.ix_(iy, ix)], blob)
    return seam, rivet, grime


def normal_from_height(height: np.ndarray, strength: float) -> np.ndarray:
    """高度场 → 法线贴图（OpenGL 约定，+Y 向上）。height 单位：像素当量。"""
    hx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5
    hy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5
    nx = -hx * strength
    ny = hy * strength          # 行向下为 +v 的反向
    nz = np.ones_like(nx)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    n = np.stack([nx / ln, ny / ln, nz / ln], axis=-1)
    return np.clip(n * 0.5 + 0.5, 0.0, 1.0)


def build_paint(name: str, cfg: dict) -> dict[str, Path]:
    seed = cfg["seed"]
    base_rgb = np.array(cfg["rgb"], dtype=np.float32) / 255.0

    n_big = periodic_noise((TEX, TEX), 120.0, 120.0, seed + 1)
    n_mid = periodic_noise((TEX, TEX), 24.0, 24.0, seed + 2)
    n_fine = periodic_noise((TEX, TEX), 1.2, 1.2, seed + 3)
    n_streak = periodic_noise((TEX, TEX), 2.6, 70.0, seed + 4)
    n_wear = periodic_noise((TEX, TEX), 5.5, 9.0, seed + 5)
    n_rust = periodic_noise((TEX, TEX), 5.0, 5.0, seed + 7)

    seam, rivet, grime = seam_and_rivets()

    # 磨损：稀疏的掉漆小斑 + 板缝边缘/铆钉处磨白
    wear_s = smoothstep(2.05, 2.55, n_wear) * cfg["wear"]
    wear_s = np.clip(wear_s + 0.38 * rivet * cfg["wear"], 0.0, 1.0)
    rust = smoothstep(1.75, 2.40, n_rust) * smoothstep(0.20, 0.70, wear_s) * cfg["wear"]

    # 底色
    col = base_rgb[None, None, :] * (1.0 + 0.052 * n_big + 0.028 * n_mid + 0.010 * n_streak)[..., None]
    # 竖向流挂污渍
    streak = np.clip(0.5 + 0.5 * n_streak, 0.0, 1.0) ** 2
    col = col * (1.0 - cfg["streak"] * streak[..., None])
    # 板缝积垢与暗缝
    col = col * (1.0 - cfg["grime"] * grime[..., None])
    col = col * (1.0 - 0.42 * seam[..., None])
    # 磨白（底面漆下方浅灰）与锈斑
    light = np.array([0.50, 0.54, 0.57], dtype=np.float32)
    col = mix(col, light[None, None, :], np.clip(wear_s * 0.42, 0.0, 0.55))
    rust_c = np.array([0.38, 0.225, 0.10], dtype=np.float32)
    col = mix(col, rust_c[None, None, :], np.clip(rust * 0.55, 0.0, 0.7))
    # 微细噪点
    col = col * (1.0 + 0.016 * n_fine[..., None])
    col = np.clip(col, 0.0, 1.0)

    # 高度场（像素当量）：板缝下凹、铆钉凸起、漆面细粒与掉漆边
    height = (
        0.55 * n_mid
        + 0.22 * n_fine
        + 2.4 * rivet
        - 3.2 * seam
        - 0.8 * np.clip(wear_s, 0.0, 1.0)
        + 0.25 * n_big
    )
    normal = normal_from_height(height, strength=0.62)

    # 粗糙 / 金属度（G=粗糙度，B=金属度，R=AO）
    rough = cfg["rough"] + 0.055 * n_mid + 0.022 * n_streak + 0.16 * np.clip(wear_s, 0.0, 1.0) + 0.30 * rust
    rough = rough + 0.10 * seam - 0.10 * rivet * cfg["wear"]
    metal = cfg["metal"] + 0.34 * np.clip(wear_s, 0.0, 1.0) + 0.30 * rust + 0.22 * rivet * cfg["wear"]
    rough = np.clip(rough, 0.05, 0.95)
    metal = np.clip(metal, 0.0, 0.92)
    ao = np.clip(1.0 - 0.45 * seam - 0.22 * grime, 0.0, 1.0)

    def q48(v: np.ndarray) -> np.ndarray:
        return np.round(v * 47.0) / 47.0

    mr = np.stack([q48(ao), q48(rough), q48(metal)], axis=-1)
    mr_u8 = np.clip(mr * 255.0 + 0.5, 0, 255).astype(np.uint8)
    base_u8 = np.clip(col * 255.0 + 0.5, 0, 255).astype(np.uint8)
    n_u8 = np.clip(normal * 255.0 + 0.5, 0, 255).astype(np.uint8)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    p_base = OUT_DIR / f"crane_paint_{name}_basecolor.jpg"
    p_norm = OUT_DIR / f"crane_paint_{name}_normal.jpg"
    p_mr = OUT_DIR / f"crane_paint_{name}_metalrough.png"
    Image.fromarray(base_u8, "RGB").save(p_base, quality=93, subsampling=0, optimize=True)
    Image.fromarray(n_u8, "RGB").save(p_norm, quality=94, subsampling=0, optimize=True)
    Image.fromarray(mr_u8, "RGB").save(p_mr, optimize=True)
    print(f"[crane-tex] {name}: base {p_base.stat().st_size} B, normal {p_norm.stat().st_size} B, mr {p_mr.stat().st_size} B")
    return {"base": p_base, "normal": p_norm, "mr": p_mr}


# ---------------------------------------------------------------------------
# 机房侧面（馆徽 + CHINA PORT MUSEUM）
# ---------------------------------------------------------------------------
HOUSE_W, HOUSE_H = 1024, 628
INK_BLUE = (30, 86, 138)
WHITE = (232, 232, 226)


def _tracked_text(draw: ImageDraw.ImageDraw, cx: float, y: float, text: str, font, fill, tracking: float) -> None:
    widths = [draw.textlength(ch, font=font) for ch in text]
    total = sum(widths) + tracking * (len(text) - 1)
    x = cx - total / 2.0
    for ch, w in zip(text, widths):
        draw.text((x, y), ch, font=font, fill=fill)
        x += w + tracking


def _emm_emblem(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, col) -> None:
    """港口博物馆馆徽（示意）：双环 + 太阳 + 门式岸桥 + 三道海浪。"""
    def circle(rr: float, width: int) -> None:
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col, width=width)

    circle(r, max(3, int(r * 0.085)))
    circle(r * 0.84, max(2, int(r * 0.040)))
    # 环内小刻度点
    for i in range(24):
        a = 2.0 * math.pi * i / 24.0
        px, py = cx + math.cos(a) * r * 0.915, cy + math.sin(a) * r * 0.915
        draw.ellipse([px - r * 0.022, py - r * 0.022, px + r * 0.022, py + r * 0.022], fill=col)

    sw = max(3, int(r * 0.060))
    # 太阳
    draw.ellipse([cx - r * 0.20, cy - r * 0.62, cx + r * 0.20, cy - r * 0.22], outline=col, width=sw)
    # 门式岸桥：支腿 + 横梁 + 悬臂 + 吊具
    lw = max(3, int(r * 0.075))
    lx0, lx1 = cx - r * 0.34, cx + r * 0.02
    draw.line([(lx0, cy + r * 0.16), (cx - r * 0.16, cy - r * 0.22)], fill=col, width=lw)
    draw.line([(lx1, cy + r * 0.16), (cx - r * 0.16, cy - r * 0.22)], fill=col, width=lw)
    draw.line([(cx - r * 0.52, cy + r * 0.16), (cx + r * 0.50, cy + r * 0.16)], fill=col, width=lw)
    draw.line([(cx - r * 0.16, cy - r * 0.22), (cx + r * 0.58, cy - r * 0.08)], fill=col, width=lw)
    draw.line([(cx + r * 0.40, cy - r * 0.10), (cx + r * 0.40, cy + r * 0.06)], fill=col, width=max(2, int(lw * 0.7)))
    draw.rectangle([cx + r * 0.28, cy + r * 0.06, cx + r * 0.52, cy + r * 0.11], fill=col)
    # 三道海浪（裁切在圆内）
    def arc_wave(y0: float, amp: float, phase: float, width: int) -> None:
        pts = []
        for k in range(-60, 61):
            t = k / 60.0
            x = cx + t * r * 0.70
            y = cy + y0 + amp * math.sin(t * math.pi * 2.2 + phase)
            if (x - cx) ** 2 + (y - cy) ** 2 <= (r * 0.76) ** 2:
                pts.append((x, y))
            else:
                if len(pts) > 1:
                    draw.line(pts, fill=col, width=width)
                pts = []
        if len(pts) > 1:
            draw.line(pts, fill=col, width=width)

    arc_wave(r * 0.30, r * 0.060, 0.4, max(3, int(r * 0.065)))
    arc_wave(r * 0.43, r * 0.055, 1.9, max(3, int(r * 0.060)))
    arc_wave(r * 0.56, r * 0.050, 0.9, max(3, int(r * 0.055)))


def build_house_side() -> Path:
    SS = 2
    W, H = HOUSE_W * SS, HOUSE_H * SS
    # 白漆底：细噪声 + 板缝
    bg_noise = periodic_noise((H // 4, W // 4), 40.0, 40.0, 7101)
    bg_noise = np.asarray(Image.fromarray(((bg_noise * 24.0) + 128.0).astype(np.uint8)).resize((W, H), Image.BICUBIC), dtype=np.float32)
    bg = np.empty((H, W, 3), dtype=np.float32)
    for i, c in enumerate(WHITE):
        bg[..., i] = np.clip(c + (bg_noise - 128.0) * 0.6, 0, 255)
    # 竖向污渍/晒痕（很轻）
    streak = periodic_noise((H // 4, W // 4), 1.5, 40.0, 7102)
    streak = np.asarray(Image.fromarray(np.clip(streak * 30 + 128, 0, 255).astype(np.uint8)).resize((W, H), Image.BICUBIC), dtype=np.float32) - 128.0
    bg -= streak[..., None] * 0.10
    im = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGB")
    draw = ImageDraw.Draw(im)

    # 板缝与铆钉（蓝灰细线）
    seam_col = (176, 180, 178)
    for x in (int(W * 0.335), int(W * 0.672)):
        draw.line([(x, 0), (x, H)], fill=seam_col, width=3 * SS)
    draw.line([(0, int(H * 0.50)), (W, int(H * 0.50))], fill=seam_col, width=2 * SS)
    rivet_col = (158, 164, 164)
    for x in (int(W * 0.335), int(W * 0.672)):
        for y in range(26 * SS, H, 30 * SS):
            if abs(y - H * 0.5) < 9 * SS:
                continue
            for dx in (-7 * SS, 7 * SS):
                draw.ellipse([x + dx - 2.2 * SS, y - 2.2 * SS, x + dx + 2.2 * SS, y + 2.2 * SS], fill=rivet_col)
    for x in range(22 * SS, W, 30 * SS):
        for dy in (-6 * SS, 6 * SS):
            draw.ellipse([x - 2.2 * SS, H * 0.5 + dy - 2.2 * SS, x + 2.2 * SS, H * 0.5 + dy + 2.2 * SS], fill=rivet_col)

    # 底部踢脚线（浅蓝灰）
    draw.rectangle([0, H - 9 * SS, W, H], fill=(196, 202, 205))

    # 馆徽
    _emm_emblem(draw, 168 * SS, 196 * SS, 86 * SS, INK_BLUE)
    # 文字
    try:
        f_main = ImageFont.truetype(FONT_SERIF_BD, 47 * SS)
        f_sub = ImageFont.truetype(FONT_SERIF_BD, 18 * SS)
    except Exception:
        f_main = ImageFont.truetype(FONT_SANS, 47 * SS)
        f_sub = ImageFont.truetype(FONT_SANS, 18 * SS)
    _tracked_text(draw, 654 * SS, 158 * SS, "CHINA PORT MUSEUM", f_main, INK_BLUE, 4.6 * SS)
    _tracked_text(draw, 654 * SS, 228 * SS, "1958  ·  CONTAINER GANTRY CRANE", f_sub, (92, 124, 154), 2.2 * SS)

    im = im.resize((HOUSE_W, HOUSE_H), Image.LANCZOS)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "crane_house_side.png"
    im.save(out, optimize=True)
    print(f"[crane-tex] house side -> {out} ({out.stat().st_size} B)")
    return out


# ---------------------------------------------------------------------------
# 检查拼图
# ---------------------------------------------------------------------------
def build_preview(house_path: Path) -> None:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    tiles = []
    for name in ("blue", "yellow", "white"):
        tiles.append(Image.open(OUT_DIR / f"crane_paint_{name}_basecolor.jpg").convert("RGB").resize((360, 360), Image.LANCZOS))
    # 法线简单光照预览（蓝色）
    n = np.asarray(Image.open(OUT_DIR / "crane_paint_blue_normal.jpg").convert("RGB"), dtype=np.float32) / 127.5 - 1.0
    L = np.array([-0.45, 0.55, 0.70], dtype=np.float32)
    L /= np.linalg.norm(L)
    shade = np.clip((n * L).sum(-1), 0.0, 1.0)
    shade_im = Image.fromarray((shade * 255).astype(np.uint8)).convert("RGB").resize((360, 360), Image.LANCZOS)
    mr = Image.open(OUT_DIR / "crane_paint_blue_metalrough.png").convert("RGB").resize((360, 360), Image.LANCZOS)
    house = Image.open(house_path).convert("RGB").resize((720, 441), Image.LANCZOS)
    sheet = Image.new("RGB", (1120, 1010), (40, 40, 44))
    sheet.paste(tiles[0], (10, 10))
    sheet.paste(tiles[1], (380, 10))
    sheet.paste(tiles[2], (750, 10))
    sheet.paste(shade_im, (10, 380))
    sheet.paste(mr, (380, 380))
    sheet.paste(house, (10, 760 - 10))
    sheet.save(PREVIEW)
    print("[crane-tex] preview ->", PREVIEW)


def main() -> None:
    for name, cfg in PAINTS.items():
        build_paint(name, cfg)
    hp = build_house_side()
    build_preview(hp)


if __name__ == "__main__":
    main()
