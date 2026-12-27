# -*- coding: utf-8 -*-
"""把 Blender 渲染的正/侧/俯三视正交线稿排成一张带尺寸标注的工程图纸（白底、单位 cm）。

输入（由 tools/blender/build_fou.py 生成，2x 超采样）：
    assets/review/fou/line_front.png  2000x1600   正交视野 0.62 m，目标中心高度 0.189 m
    assets/review/fou/line_side.png   2000x1600
    assets/review/fou/line_top.png    1600x1600
输出：
    docs/战国羽人划船纹青铜缶-三视图.png

运行：
    backend/.venv/Scripts/python.exe tools/compose_three_views.py
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "assets" / "review" / "fou"
OUT = ROOT / "docs" / "战国羽人划船纹青铜缶-三视图.png"

# ---- 与 build_fou.py 一致的几何常量（米） ----
H_TOTAL = 0.3780
R_MOUTH = 0.1180
R_BELLY = 0.2525
R_FOOT = 0.1275
HALF_W_EARS = 0.2625   # 含双耳半宽（模型实测 52.5 cm）
Z_CENTER = H_TOTAL / 2.0
ORTHO_SCALE = 0.62     # 正交相机视野宽度（米）

# ---- 图纸版式（像素） ----
W, H = 3500, 1500
X_FRONT, Y_FRONT, W_FRONT, H_FRONT = 150, 330, 1000, 800
X_SIDE, Y_SIDE, W_SIDE, H_SIDE = 1320, 330, 1000, 800
W_TOP = 1000           # 与正视同比例：同为 0.62 m 视野
X_TOP, Y_TOP = 2410, 230

PPM_F = W_FRONT / ORTHO_SCALE          # 正/侧视：像素/米
PPM_T = W_TOP / ORTHO_SCALE            # 俯视（缩小后）：像素/米

INK = (20, 20, 20)
DIM = (158, 54, 42)
DIM_TEXT = (128, 38, 28)
GRAY = (125, 125, 125)
CAP = (32, 32, 32)
NOTE = (105, 105, 105)

FONT_TITLE = "C:/Windows/Fonts/STSONG.TTF"
FONT_SANS = "C:/Windows/Fonts/msyh.ttc"
FONT_BOLD = "C:/Windows/Fonts/msyhbd.ttc"
FONT_NUM = "C:/Windows/Fonts/timesbd.ttf"
FONT_NUM_REG = "C:/Windows/Fonts/times.ttf"


def font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.truetype(FONT_SANS, size)


# ---- 世界坐标 → 图纸坐标 ----
def fx(x: float) -> float:
    return X_FRONT + W_FRONT / 2.0 + x * PPM_F


def fy(z: float) -> float:
    return Y_FRONT + H_FRONT / 2.0 + (Z_CENTER - z) * PPM_F


def sx(y_world: float) -> float:
    return X_SIDE + W_SIDE / 2.0 + y_world * PPM_F


def sy(z: float) -> float:
    return Y_SIDE + H_SIDE / 2.0 + (Z_CENTER - z) * PPM_F


def tx(x: float) -> float:
    return X_TOP + W_TOP / 2.0 + x * PPM_T


def ty(y_world: float) -> float:
    return Y_TOP + W_TOP / 2.0 - y_world * PPM_T


# ---- 基础绘图 ----
def paste_lineart(canvas: Image.Image, path: Path, pos, size) -> None:
    """载入线稿、缩放到目标尺寸并增强黑白对比（去底灰、加深线条）。"""
    im = Image.open(path).convert("L")
    im = im.resize(size, Image.LANCZOS)
    im = im.point(lambda v: 0 if v <= 150 else (255 if v >= 240 else int((v - 150) * 255 / 90)))
    canvas.paste(Image.merge("RGB", (im, im, im)), pos)


def dashed_v(draw: ImageDraw.ImageDraw, x: float, y1: float, y2: float, pattern, fill, width=2) -> None:
    """竖直点划线（中心线）。pattern 为 [实, 空, 短划, 空]。"""
    y = min(y1, y2)
    end = max(y1, y2)
    k = 0
    while y < end:
        seg = pattern[k % len(pattern)]
        if k % 2 == 0:
            draw.line([(x, y), (x, min(y + seg, end))], fill=fill, width=width)
        y += seg
        k += 1


def dashed_h(draw: ImageDraw.ImageDraw, y: float, x1: float, x2: float, pattern, fill, width=2) -> None:
    x = min(x1, x2)
    end = max(x1, x2)
    k = 0
    while x < end:
        seg = pattern[k % len(pattern)]
        if k % 2 == 0:
            draw.line([(x, y), (min(x + seg, end), y)], fill=fill, width=width)
        x += seg
        k += 1


def arrow(draw: ImageDraw.ImageDraw, tip, direction: str, length=17, half=4.6, fill=DIM) -> None:
    """在 tip 处画实心箭头；direction: 'left' 箭头指向左（尖端在左）。"""
    x, y = tip
    if direction == "left":
        pts = [(x, y), (x + length, y - half), (x + length, y + half)]
    elif direction == "right":
        pts = [(x, y), (x - length, y - half), (x - length, y + half)]
    elif direction == "up":
        pts = [(x, y), (x - half, y + length), (x + half, y + length)]
    else:  # down
        pts = [(x, y), (x - half, y - length), (x + half, y - length)]
    draw.polygon(pts, fill=fill)


def text_center(draw: ImageDraw.ImageDraw, xy, text: str, fnt, fill) -> None:
    draw.text(xy, text, font=fnt, fill=fill, anchor="mm")


def text_rot90(canvas: Image.Image, center_xy, text: str, fnt, fill) -> None:
    """把文字逆时针旋转 90° 后贴到画布（用于竖直尺寸）。"""
    x, y = center_xy
    tmp = Image.new("RGBA", (420, 90), (255, 255, 255, 0))
    d = ImageDraw.Draw(tmp)
    d.text((210, 45), text, font=fnt, fill=fill, anchor="mm")
    rot = tmp.rotate(90, expand=True, resample=Image.BICUBIC)
    canvas.paste(rot, (int(x - rot.width / 2), int(y - rot.height / 2)), rot)


def dim_h(draw: ImageDraw.ImageDraw, x1: float, x2: float, y: float, text: str, fnt, ext_lines=None, text_dy=-150, tick=None) -> None:
    """水平尺寸：双箭头 + 尺寸界线（ext_lines: [(x, y_start)]，从对象侧画到尺寸线外 8px）。"""
    if ext_lines:
        for ex, ey in ext_lines:
            sgn = 1 if y >= ey else -1
            draw.line([(ex, ey), (ex, y + sgn * 8)], fill=DIM, width=2)
    draw.line([(x1, y), (x2, y)], fill=DIM, width=2)
    arrow(draw, (x1, y), "left")
    arrow(draw, (x2, y), "right")
    text_center(draw, ((x1 + x2) / 2.0, y + text_dy), text, fnt, DIM_TEXT)


def dim_v(canvas: Image.Image, draw: ImageDraw.ImageDraw, x: float, y_top: float, y_bot: float, text: str, fnt, ext_lines=None, text_dx=-28) -> None:
    """竖直尺寸：双箭头 + 水平界线；文字旋转 90°。"""
    if ext_lines:
        for ex, ey in ext_lines:
            sgn = 1 if x >= ex else -1
            draw.line([(ex, ey), (x + sgn * 8, ey)], fill=DIM, width=2)
    draw.line([(x, y_top), (x, y_bot)], fill=DIM, width=2)
    arrow(draw, (x, y_top), "up")
    arrow(draw, (x, y_bot), "down")
    text_rot90(canvas, (x + text_dx, (y_top + y_bot) / 2.0), text, fnt, DIM_TEXT)


# ==========================================================================
canvas = Image.new("RGB", (W, H), (255, 255, 255))
draw = ImageDraw.Draw(canvas)

# ---- 三视线稿 ----
paste_lineart(canvas, SRC / "line_front.png", (X_FRONT, Y_FRONT), (W_FRONT, H_FRONT))
paste_lineart(canvas, SRC / "line_side.png", (X_SIDE, Y_SIDE), (W_SIDE, H_SIDE))
paste_lineart(canvas, SRC / "line_top.png", (X_TOP, Y_TOP), (W_TOP, W_TOP))

# ---- 中心线（点划线） ----
CL = [24, 7, 4, 7]
dashed_v(draw, fx(0.0), fy(0.420), fy(-0.040), CL, GRAY, 2)
dashed_v(draw, sx(0.0), sy(0.420), sy(-0.040), CL, GRAY, 2)
dashed_h(draw, ty(0.0), tx(-0.300), tx(0.300), CL, GRAY, 2)
dashed_v(draw, tx(0.0), ty(0.300), ty(-0.300), CL, GRAY, 2)

# ---- 标题区 ----
f_title = font(FONT_TITLE, 68)
f_sub = font(FONT_SANS, 30)
f_spec = font(FONT_SANS, 28)
f_spec2 = font(FONT_SANS, 24)
f_cap = font(FONT_BOLD, 36)
f_dim = font(FONT_BOLD, 33)
f_note = font(FONT_SANS, 24)

draw.text((84, 48), "战国·羽人划船纹青铜缶", font=f_title, fill=INK)
draw.text((88, 140), "文物三视图 · 工程线稿（正交投影 / 考古测绘线稿）", font=f_sub, fill=(70, 70, 70))
draw.text((88, 184), "正视图、侧视图、俯视图并排　·　无阴影　·　尺寸单位：cm", font=font(FONT_SANS, 25), fill=(120, 120, 120))

# 右上角规格栏
spec_lines = [
    ("通高", "37.8"),
    ("口径", "23.6"),
    ("腹径", "50.5"),
    ("底径", "25.5"),
    ("含双耳宽", "52.5"),
]
sx0 = 2560
draw.line([(sx0 - 26, 58), (sx0 - 26, 190)], fill=(170, 170, 170), width=2)
for i, (k, v) in enumerate(spec_lines):
    col = i % 2 if i < 4 else 0
    row = i // 2 if i < 4 else 2
    cx = sx0 + col * 390
    cy = 62 + row * 44
    draw.text((cx, cy), k, font=font(FONT_SANS, 25), fill=(90, 90, 90))
    draw.text((cx + 122, cy - 6), v, font=font(FONT_BOLD, 34), fill=INK)
    draw.text((cx + 122 + 96, cy + 6), "cm", font=font(FONT_SANS, 21), fill=(120, 120, 120))
draw.text((sx0, 196), "注：含双耳宽为模型实测值；器腹口径为盖下口沿内径。", font=font(FONT_SANS, 21), fill=(140, 140, 140))

# ---- 正视图尺寸 ----
# 1) 通高 37.8（右侧竖直）
x_dim_h = fx(0.335)
dim_v(
    canvas, draw,
    x_dim_h, fy(H_TOTAL), fy(0.0), "通高 37.8",
    f_dim,
    ext_lines=[(fx(0.022), fy(H_TOTAL)), (fx(0.131), fy(0.0))],
)
# 2) 口径 23.6（上方水平，盖下口沿）
dim_h(
    draw, fx(-R_MOUTH), fx(R_MOUTH), fy(0.392), "口径 23.6", f_dim,
    ext_lines=[(fx(-R_MOUTH), fy(0.339)), (fx(R_MOUTH), fy(0.339))],
    text_dy=-34,
)
# 3) 含耳宽 52.5（下方第一行）
dim_h(
    draw, fx(-HALF_W_EARS), fx(HALF_W_EARS), 1192, "含耳宽 52.5", f_dim,
    ext_lines=[(fx(-HALF_W_EARS), fy(0.269)), (fx(HALF_W_EARS), fy(0.269))],
    text_dy=-34,
)
# 4) 底径 25.5（下方第二行）
dim_h(
    draw, fx(-R_FOOT), fx(R_FOOT), 1256, "底径 25.5", f_dim,
    ext_lines=[(fx(-R_FOOT), fy(0.005)), (fx(R_FOOT), fy(0.005))],
    text_dy=-34,
)

# ---- 俯视图尺寸：腹径 φ50.5 ----
y_top_dim = 1192
dim_h(
    draw, tx(-R_BELLY), tx(R_BELLY), y_top_dim, "腹径 φ50.5", f_dim,
    ext_lines=[(tx(-R_BELLY), ty(0.0) - 5), (tx(R_BELLY), ty(0.0) - 5)],
    text_dy=-34,
)

# ---- 视图题注 ----
text_center(draw, (X_FRONT + W_FRONT / 2.0, 1345), "正视图（主视）", f_cap, CAP)
text_center(draw, (X_SIDE + W_SIDE / 2.0, 1345), "侧视图（右视）", f_cap, CAP)
text_center(draw, (X_TOP + W_TOP / 2.0, 1345), "俯视图", f_cap, CAP)

# ---- 底部说明 ----
draw.line([(84, 1398), (W - 84, 1398)], fill=(205, 205, 205), width=2)
draw.text(
    (84, 1418),
    "说明：三视图由 Blender 5.2.2 参数化模型（tools/blender/build_fou.py）正交投影 + Freestyle 轮廓渲染生成；"
    "模型文件 assets/exports/CN01_FEATHER_BOAT_FOU.glb。",
    font=f_note, fill=NOTE,
)
draw.text((W - 84, 1418), "比例 1 cm = 16.1 px（正/侧视）　·　2026-12-22", font=f_note, fill=NOTE, anchor="ra")

OUT.parent.mkdir(parents=True, exist_ok=True)
canvas.save(OUT, optimize=True)
print("[compose] saved:", OUT, canvas.size)
