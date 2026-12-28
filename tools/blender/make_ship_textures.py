# -*- coding: utf-8 -*-
"""宋代明州神舟贴图生成：深棕旧木船壳 / 甲板 / 桅栏木 / 竹篾硬帆（底色 + 法线 + 粗糙度）。

产出（assets/textures/ship/）：
    ship_wood_hull_{basecolor.jpg, normal.jpg, metalrough.png}
    ship_wood_deck_{basecolor.jpg, normal.jpg, metalrough.png}
    ship_wood_trim_{basecolor.jpg, normal.jpg, metalrough.png}
    ship_sail_mat_{basecolor.jpg, normal.jpg, metalrough.png}
    assets/tmp/ship_texture_preview.png

全部贴图可平铺（周期噪声 + 周期遮罩），G=粗糙度、B=金属度（glTF 约定），48 级量化。
运行：backend/.venv/Scripts/python.exe tools/blender/make_ship_textures.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "assets" / "textures" / "ship"
TMP_DIR = ROOT / "assets" / "tmp"
PREVIEW = TMP_DIR / "ship_texture_preview.png"

TEX = 1024


def periodic_noise(shape, sigma_x: float, sigma_y: float, seed: int) -> np.ndarray:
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


def normal_from_height(height: np.ndarray, strength: float) -> np.ndarray:
    hx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5
    hy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5
    nx = -hx * strength
    ny = hy * strength
    nz = np.ones_like(nx)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    n = np.stack([nx / ln, ny / ln, nz / ln], axis=-1)
    return np.clip(n * 0.5 + 0.5, 0.0, 1.0)


def q48(v: np.ndarray) -> np.ndarray:
    return np.round(np.clip(v, 0.0, 1.0) * 47.0) / 47.0


def save_set(stem: str, col: np.ndarray, height: np.ndarray, rough: np.ndarray, metal: np.ndarray,
             ao: np.ndarray, normal_strength: float) -> dict[str, Path]:
    normal = normal_from_height(height, normal_strength)
    mr = np.stack([q48(ao), q48(rough), q48(metal)], axis=-1)
    base_u8 = np.clip(col * 255.0 + 0.5, 0, 255).astype(np.uint8)
    n_u8 = np.clip(normal * 255.0 + 0.5, 0, 255).astype(np.uint8)
    mr_u8 = np.clip(mr * 255.0 + 0.5, 0, 255).astype(np.uint8)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    p_base = OUT_DIR / f"{stem}_basecolor.jpg"
    p_norm = OUT_DIR / f"{stem}_normal.jpg"
    p_mr = OUT_DIR / f"{stem}_metalrough.png"
    Image.fromarray(base_u8, "RGB").save(p_base, quality=93, subsampling=0, optimize=True)
    Image.fromarray(n_u8, "RGB").save(p_norm, quality=94, subsampling=0, optimize=True)
    Image.fromarray(mr_u8, "RGB").save(p_mr, optimize=True)
    print(f"[ship-tex] {stem}: base {p_base.stat().st_size} B, normal {p_norm.stat().st_size} B, mr {p_mr.stat().st_size} B")
    return {"base": p_base, "normal": p_norm, "mr": p_mr, "base_arr": base_u8}


def plank_masks(planks: int, plank_len: int, seed: int):
    """返回（plank 缝遮罩 seam、板端竖缝 butt、板号随机色调 tone、钉眼 nail）。"""
    h = w = TEX
    ph = TEX / planks
    rows = np.arange(h, dtype=np.float32)[:, None]
    cols = np.arange(w, dtype=np.float32)[None, :]
    pidx = np.floor(rows / ph).astype(np.int32)
    # 板缝（横向）
    dy = np.minimum(rows % ph, ph - (rows % ph))
    seam_h = 1.0 - smoothstep(0.0, 2.4, dy)
    # 板端竖缝（每块板错缝）
    off = (pidx * 197 + (pidx * pidx * 37) % 311) % plank_len
    dxr = (cols + off) % plank_len
    dx = np.minimum(dxr, plank_len - dxr)
    seam_v = 1.0 - smoothstep(0.0, 2.2, dx)
    # 只在板内出现竖缝（避免与横缝交叠噪声）
    seam_v = seam_v * (1.0 - smoothstep(ph * 0.42, ph * 0.5, dy) * 0.0 + 0.0)
    seam = np.maximum(seam_h, seam_v * 0.85)
    # 钉眼：每块板上下各两排
    nail = np.zeros((h, w), dtype=np.float32)
    rr = 2.2
    for p in range(planks):
        for fy in (0.20, 0.80):
            cy = p * ph + fy * ph
            for k in range(TEX // 64):
                cx = (k * 64 + (p * 29) % 64) % TEX
                for ox in (-w, 0, w):
                    d2 = (cols - (cx + ox)) ** 2 + (rows - cy) ** 2
                    nail = np.maximum(nail, np.exp(-d2 / (2.0 * rr * rr)))
    tone = np.zeros((h, w), dtype=np.float32)
    for p in range(planks):
        rng = np.random.default_rng(seed + 1000 + p)
        tone += (rows >= p * ph) * (rows < (p + 1) * ph) * float(rng.normal())
    return seam, seam_h, nail, tone


def build_wood(stem: str, cfg: dict) -> dict:
    seed = cfg["seed"]
    planks = cfg["planks"]
    ph = TEX / planks

    n_big = periodic_noise((TEX, TEX), 150.0, 150.0, seed + 1)
    n_mid = periodic_noise((TEX, TEX), 26.0, 5.0, seed + 2)
    # 沿 U 方向拉长的木纹（慢变 U、快变 V），叠加轻微波状弯曲
    g1 = periodic_noise((TEX, TEX), 46.0, 1.7, seed + 3)
    g2 = periodic_noise((TEX, TEX), 95.0, 3.4, seed + 4)
    g_warp = periodic_noise((TEX, TEX), 22.0, 4.0, seed + 5)
    grain = 0.62 * g1 + 0.55 * g2 + 0.35 * g_warp
    n_fine = periodic_noise((TEX, TEX), 1.0, 1.0, seed + 6)
    n_streak = periodic_noise((TEX, TEX), 3.0, 70.0, seed + 7)   # 竖向水痕
    n_patch = periodic_noise((TEX, TEX), 48.0, 28.0, seed + 8)   # 风化 / 水渍斑
    n_wear = periodic_noise((TEX, TEX), 8.0, 9.0, seed + 9)

    seam, seam_h, nail, tone = plank_masks(planks, cfg["plank_len"], seed)

    base = np.array(cfg["rgb"], dtype=np.float32) / 255.0
    dark = np.array(cfg["dark"], dtype=np.float32) / 255.0
    light = np.array(cfg["light"], dtype=np.float32) / 255.0
    seam_col = np.array(cfg["seam"], dtype=np.float32) / 255.0

    # 板与板之间的色差 + 大尺度明暗
    shade = 1.0 + cfg["plank_tone"] * tone + 0.055 * n_big + 0.035 * n_mid
    col = base[None, None, :] * shade[..., None]
    # 木纹深浅：高频条纹
    gs = np.clip(grain * 0.5 + 0.5, 0.0, 1.0)
    col = mix(col, dark[None, None, :], np.clip((gs - 0.52) * cfg["grain"] * 2.2, 0.0, 0.62))
    col = mix(col, light[None, None, :], np.clip((0.48 - gs) * cfg["grain"] * 1.4, 0.0, 0.36))
    # 风化褪色斑与竖向水渍
    weather = smoothstep(0.75, 2.1, n_patch) * cfg["weather"]
    col = mix(col, light[None, None, :], np.clip(weather * 0.42, 0.0, 0.5))
    streak = np.clip(0.5 + 0.5 * n_streak, 0.0, 1.0) ** 2.4
    col = col * (1.0 - cfg["streak"] * streak[..., None])
    # 磨损发白（板边、钉眼附近）
    edge = np.clip(1.0 - np.minimum(np.arange(TEX)[:, None] % ph, ph - (np.arange(TEX)[:, None] % ph)) / 7.0, 0.0, 1.0)
    wear_s = np.clip(smoothstep(1.55, 2.35, n_wear) * cfg["wear"] + 0.35 * edge * cfg["wear"] + 0.5 * nail, 0.0, 1.0)
    col = mix(col, light[None, None, :] * 1.06, np.clip(wear_s * 0.28, 0.0, 0.4))
    # 板缝：深色嵌缝 + 缝边积垢
    grime = np.clip(1.0 - np.minimum(np.arange(TEX)[:, None] % ph, ph - (np.arange(TEX)[:, None] % ph)) / 13.0, 0.0, 1.0) ** 1.6
    col = col * (1.0 - 0.20 * grime[..., None])
    col = mix(col, seam_col[None, None, :], np.clip(seam * 0.88, 0.0, 0.9))
    # 钉眼
    col = mix(col, seam_col[None, None, :] * 0.8, np.clip(nail * 0.85, 0.0, 0.85))
    col = col * (1.0 + 0.018 * n_fine[..., None])
    col = np.clip(col, 0.0, 1.0)

    # 高度：板缝下凹、钉眼下凹、木纹凹凸、板面微拱
    dish = np.sin(np.pi * (np.arange(TEX)[:, None] % ph) / ph) * 0.9
    height = (
        0.30 * dish
        + 0.55 * grain
        + 0.16 * n_fine
        + 0.22 * n_mid
        - 3.4 * seam
        - 2.2 * nail
        + 0.22 * n_wear
    )
    rough = cfg["rough"] + 0.055 * n_mid + 0.05 * n_patch + 0.10 * seam + 0.08 * wear_s - 0.045 * streak
    rough = np.clip(rough, 0.12, 0.96)
    metal = np.full((TEX, TEX), cfg["metal"], dtype=np.float32)
    ao = np.clip(1.0 - 0.5 * seam - 0.3 * grime - 0.25 * nail, 0.0, 1.0)
    out = save_set(stem, col, height, rough, metal, ao, cfg["normal_strength"])
    out["base_arr"] = np.clip(col * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return out


def build_sail_mat(seed: int = 7100) -> dict:
    """竹篾硬帆：横向细竹条 + 纵向编绳 + 缝补与日晒水渍。"""
    ys, xs = np.mgrid[0:TEX, 0:TEX].astype(np.float32)
    strip = 16.0                         # 竹篾条间距（px）
    d_strip = np.minimum(ys % strip, strip - (ys % strip))
    strip_groove = 1.0 - smoothstep(0.0, 1.7, d_strip)
    in_strip = np.floor(ys / strip).astype(np.int32)
    # 每根竹条有轻微色差
    rng = np.random.default_rng(seed + 3)
    strip_tone = rng.normal(0, 1, size=int(TEX / strip) + 2).astype(np.float32)
    tone = strip_tone[in_strip % len(strip_tone)]
    # 编绳：竖向细线，每 20 px 一道，左右交替穿过竹条
    weave_x = 20.0
    dx = np.minimum((xs + 0.5 * strip * (in_strip % 2)) % weave_x, weave_x - ((xs + 0.5 * strip * (in_strip % 2)) % weave_x))
    weave = np.exp(-(dx * dx) / (2.0 * 1.45 * 1.45))

    n_big = periodic_noise((TEX, TEX), 160.0, 160.0, seed + 1)
    n_fine = periodic_noise((TEX, TEX), 1.1, 1.1, seed + 2)
    n_patch = periodic_noise((TEX, TEX), 52.0, 40.0, seed + 4)
    n_streak = periodic_noise((TEX, TEX), 3.0, 80.0, seed + 5)
    # 纵向拼幅缝（每 256 px 一道）
    seam_d = np.minimum((xs + 64.0) % 256.0, 256.0 - ((xs + 64.0) % 256.0))
    seam = 1.0 - smoothstep(0.0, 2.6, seam_d)
    # 横向竹篾压条（每 128 px 一道较粗的压篾）
    band_d = np.minimum((ys + 32.0) % 128.0, 128.0 - ((ys + 32.0) % 128.0))
    band = 1.0 - smoothstep(0.0, 3.2, band_d)
    # 补丁：局部方形深色补丁
    patch_mask = np.zeros((TEX, TEX), dtype=np.float32)
    for (cx, cy, w, hh) in ((300, 380, 92, 70), (740, 760, 70, 100), (540, 180, 110, 54)):
        px = smoothstep(0, 3, np.minimum(xs - (cx - w / 2), (cx + w / 2) - xs))
        py = smoothstep(0, 3, np.minimum(ys - (cy - hh / 2), (cy + hh / 2) - ys))
        patch_mask = np.maximum(patch_mask, px * py)

    base = np.array([176, 131, 66], dtype=np.float32) / 255.0
    dark = np.array([116, 80, 36], dtype=np.float32) / 255.0
    light = np.array([206, 164, 94], dtype=np.float32) / 255.0
    seam_col = np.array([74, 50, 24], dtype=np.float32) / 255.0

    shade = 1.0 + 0.055 * tone + 0.05 * n_big
    col = base[None, None, :] * shade[..., None]
    col = col * (1.0 - 0.34 * strip_groove[..., None])
    col = col * (1.0 - 0.22 * weave[..., None])
    col = mix(col, light[None, None, :], 0.22 * smoothstep(1.2, 2.6, n_patch) * 0.6)
    streak = np.clip(0.5 + 0.5 * n_streak, 0.0, 1.0) ** 2.2
    col = col * (1.0 - 0.10 * streak[..., None])
    col = mix(col, dark[None, None, :] * (1.0 + 0.6 * patch_mask[..., None]), np.clip(0.55 * patch_mask + 0.45 * band + 0.75 * seam, 0.0, 0.85))
    col = col * (1.0 + 0.02 * n_fine[..., None])
    col = np.clip(col, 0.0, 1.0)

    height = (
        0.42 * (np.sin(np.pi * (ys % strip) / strip) - 0.3)
        + 0.5 * weave
        - 2.8 * strip_groove
        - 2.4 * seam
        - 1.8 * band
        + 0.35 * n_patch
        + 0.12 * n_fine
    )
    rough = 0.64 + 0.05 * n_big + 0.06 * n_patch + 0.10 * strip_groove - 0.06 * weave + 0.15 * patch_mask
    rough = np.clip(rough, 0.2, 0.96)
    metal = np.zeros((TEX, TEX), dtype=np.float32)
    ao = np.clip(1.0 - 0.55 * strip_groove - 0.3 * seam - 0.35 * band - 0.2 * weave, 0.0, 1.0)
    out = save_set("ship_sail_mat", col, height, rough, metal, ao, 0.72)
    out["base_arr"] = np.clip(col * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return out


WOODS = {
    "ship_wood_hull": {
        "planks": 8, "plank_len": 512,
        "rgb": (82, 47, 25), "dark": (44, 24, 12), "light": (124, 79, 46), "seam": (26, 15, 9),
        "plank_tone": 0.075, "grain": 0.58, "weather": 0.85, "streak": 0.16, "wear": 0.65,
        "rough": 0.60, "metal": 0.0, "normal_strength": 0.58, "seed": 1100,
    },
    "ship_wood_deck": {
        "planks": 10, "plank_len": 512,
        "rgb": (126, 98, 69), "dark": (84, 62, 42), "light": (164, 134, 98), "seam": (42, 30, 20),
        "plank_tone": 0.085, "grain": 0.45, "weather": 0.95, "streak": 0.06, "wear": 0.72,
        "rough": 0.72, "metal": 0.0, "normal_strength": 0.5, "seed": 2200,
    },
    "ship_wood_trim": {
        "planks": 6, "plank_len": 512,
        "rgb": (112, 60, 31), "dark": (66, 32, 16), "light": (158, 98, 52), "seam": (40, 22, 12),
        "plank_tone": 0.045, "grain": 0.62, "weather": 0.42, "streak": 0.10, "wear": 0.45,
        "rough": 0.44, "metal": 0.0, "normal_strength": 0.5, "seed": 3300,
    },
}


def main() -> None:
    outs = []
    for stem, cfg in WOODS.items():
        res = build_wood(stem, cfg)
        outs.append((stem, res["base_arr"]))
    res = build_sail_mat()
    outs.append(("ship_sail_mat", res["base_arr"]))

    # 预览拼图 2×2
    cell = 384
    sheet = Image.new("RGB", (cell * 2, cell * 2), (20, 20, 20))
    draw = ImageDraw.Draw(sheet)
    for i, (stem, arr) in enumerate(outs):
        im = Image.fromarray(arr, "RGB").resize((cell, cell), Image.LANCZOS)
        x, y = (i % 2) * cell, (i // 2) * cell
        sheet.paste(im, (x, y))
        draw.text((x + 8, y + 6), stem, fill=(255, 240, 200))
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    sheet.save(PREVIEW)
    print("[ship-tex] preview ->", PREVIEW)


if __name__ == "__main__":
    main()
