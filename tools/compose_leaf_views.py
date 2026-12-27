# -*- coding: utf-8 -*-
"""把 Blender 渲染的金叶子正/侧/俯三视正交线稿排成带尺寸标注的工程图纸。

输入（由 tools/blender/build_leaf.py 生成）：
    assets/review/leaf/line_front.png  1500x1900   正交视野 0.132 m（以长边 1900 px 计），视点位于包围盒中心高度
    assets/review/leaf/line_side.png   1500x1900
    assets/review/leaf/line_top.png    1500x1200
    assets/tmp/leaf_stats.json         各片包围盒实测值（用于把世界坐标换算成图纸坐标）
输出：
    docs/南宋金叶子-三视图.png

运行：
    backend/.venv/Scripts/python.exe tools/compose_leaf_views.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "assets" / "review" / "leaf"
STATS = ROOT / "assets" / "tmp" / "leaf_stats.json"
OUT = ROOT / "docs" / "南宋金叶子-三视图.png"

# ---- 与 build_leaf.py 一致的渲染常量 ----
ORTHO_SCALE = 0.132
RES_F = (1500, 1900)
RES_S = (1500, 1900)
RES_T = (1500, 1200)

# ---- 图纸版式（像素） ----
W, H = 3500, 1440
S = 0.50                      # 三张线稿统一缩放
FX0, FY0 = 140, 270           # 正视粘贴左上角
SX0, SY0 = 1010, 270          # 侧视
TX0, TY0 = 1880, 270 + (int(RES_F[1] * S) - int(RES_T[1] * S)) // 2   # 俯视（垂直居中）

INK = (20, 20, 20)
DIM = (158, 54, 42)
DIM_TEXT = (128, 38, 28)
GRAY = (125, 125, 125)
CAP = (32, 32, 32)
NOTE = (105, 105, 105)
LEAD = (70, 70, 70)

FONT_TITLE = "C:/Windows/Fonts/STSONG.TTF"
FONT_SANS = "C:/Windows/Fonts/msyh.ttc"
FONT_BOLD = "C:/Windows/Fonts/msyhbd.ttc"


def font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.truetype(FONT_SANS, size)


# ---- 读取模型实测包围盒 ----
st = json.loads(STATS.read_text(encoding="utf-8"))
bbs = st["leaves_bbox"]
mins = np.array([b["min"] for b in bbs], dtype=np.float64)
maxs = np.array([b["max"] for b in bbs], dtype=np.float64)
z_min0 = mins[:, 2].min()
mins[:, 2] -= z_min0
maxs[:, 2] -= z_min0
bb_min = mins.min(axis=0)
bb_max = maxs.max(axis=0)
center = (bb_min + bb_max) / 2.0
TOTAL_W = (bb_max[0] - bb_min[0]) * 100.0
TOTAL_D = (bb_max[1] - bb_min[1]) * 100.0
TOTAL_H = (bb_max[2] - bb_min[2]) * 100.0

leaf4_min = mins[4]
leaf4_max = maxs[4]

PPM_F = RES_F[1] / ORTHO_SCALE     # 正/侧视：竖长边 1900 px 对应 0.132 m
PPM_T = RES_T[0] / ORTHO_SCALE     # 俯视：横长边 1500 px 对应 0.132 m


def fx(x: float) -> float:
    return FX0 + (RES_F[0] / 2.0 + (x - center[0]) * PPM_F) * S


def fy(z: float) -> float:
    return FY0 + (RES_F[1] / 2.0 - (z - center[2]) * PPM_F) * S


def sx(y: float) -> float:
    return SX0 + (RES_S[0] / 2.0 + (y - center[1]) * PPM_F) * S


def sy(z: float) -> float:
    return SY0 + (RES_S[1] / 2.0 - (z - center[2]) * PPM_F) * S


def tx(x: float) -> float:
    return TX0 + (RES_T[0] / 2.0 + (x - center[0]) * PPM_T) * S


def ty(y: float) -> float:
    return TY0 + (RES_T[1] / 2.0 - (y - center[1]) * PPM_T) * S


# ---- 基础绘图 ----
def paste_lineart(canvas: Image.Image, path: Path, pos, size) -> None:
    im = Image.open(path).convert("L")
    im = im.resize(size, Image.LANCZOS)
    im = im.point(lambda v: 0 if v <= 150 else (255 if v >= 240 else int((v - 150) * 255 / 90)))
    canvas.paste(Image.merge("RGB", (im, im, im)), pos)


def arrow(draw: ImageDraw.ImageDraw, tip, direction: str, length=17, half=4.6, fill=DIM) -> None:
    x, y = tip
    if direction == "left":
        pts = [(x, y), (x + length, y - half), (x + length, y + half)]
    elif direction == "right":
        pts = [(x, y), (x - length, y - half), (x - length, y + half)]
    elif direction == "up":
        pts = [(x, y), (x - half, y + length), (x + half, y + length)]
    else:
        pts = [(x, y), (x - half, y - length), (x + half, y - length)]
    draw.polygon(pts, fill=fill)


def text_center(draw: ImageDraw.ImageDraw, xy, text: str, fnt, fill) -> None:
    draw.text(xy, text, font=fnt, fill=fill, anchor="mm")


def text_rot90(canvas: Image.Image, center_xy, text: str, fnt, fill) -> None:
    x, y = center_xy
    tmp = Image.new("RGBA", (560, 100), (255, 255, 255, 0))
    d = ImageDraw.Draw(tmp)
    d.text((280, 50), text, font=fnt, fill=fill, anchor="mm")
    rot = tmp.rotate(90, expand=True, resample=Image.BICUBIC)
    canvas.paste(rot, (int(x - rot.width / 2), int(y - rot.height / 2)), rot)


def dim_h(draw: ImageDraw.ImageDraw, x1: float, x2: float, y: float, text: str, fnt, ext_lines=None, text_dy=-34, text_dx=0) -> None:
    if ext_lines:
        for ex, ey in ext_lines:
            sgn = 1 if y >= ey else -1
            draw.line([(ex, ey), (ex, y + sgn * 8)], fill=DIM, width=2)
    draw.line([(x1, y), (x2, y)], fill=DIM, width=2)
    arrow(draw, (x1, y), "left")
    arrow(draw, (x2, y), "right")
    text_center(draw, ((x1 + x2) / 2.0 + text_dx, y + text_dy), text, fnt, DIM_TEXT)


def dim_v(canvas: Image.Image, draw: ImageDraw.ImageDraw, x: float, y_top: float, y_bot: float, text: str, fnt, ext_lines=None, text_dx=-32) -> None:
    if ext_lines:
        for ex, ey in ext_lines:
            sgn = 1 if x >= ex else -1
            draw.line([(ex, ey), (x + sgn * 8, ey)], fill=DIM, width=2)
    draw.line([(x, y_top), (x, y_bot)], fill=DIM, width=2)
    arrow(draw, (x, y_top), "up")
    arrow(draw, (x, y_bot), "down")
    text_rot90(canvas, (x + text_dx, (y_top + y_bot) / 2.0), text, fnt, DIM_TEXT)


def leader(draw: ImageDraw.ImageDraw, target, knee, label_xy, text: str, fnt, fill=LEAD, anchor="lm") -> None:
    """引线：目标点画小圆圈 → 折点 → 文字。"""
    tx_, ty_ = target
    draw.ellipse([tx_ - 5, ty_ - 5, tx_ + 5, ty_ + 5], outline=DIM, width=2)
    draw.line([(tx_, ty_), knee[0], knee[1]], fill=fill, width=2)
    draw.line([(knee[0], knee[1]), (label_xy[0], label_xy[1])], fill=fill, width=2)
    draw.text((label_xy[0] + (10 if anchor == "lm" else -10), label_xy[1]), text, font=fnt, fill=fill, anchor=anchor)


# ==========================================================================
canvas = Image.new("RGB", (W, H), (255, 255, 255))
draw = ImageDraw.Draw(canvas)

# ---- 三视线稿 ----
paste_lineart(canvas, SRC / "line_front.png", (FX0, FY0), (int(RES_F[0] * S), int(RES_F[1] * S)))
paste_lineart(canvas, SRC / "line_side.png", (SX0, SY0), (int(RES_S[0] * S), int(RES_S[1] * S)))
paste_lineart(canvas, SRC / "line_top.png", (TX0, TY0), (int(RES_T[0] * S), int(RES_T[1] * S)))

# ---- 字体 ----
f_title = font(FONT_TITLE, 70)
f_sub = font(FONT_SANS, 30)
f_small = font(FONT_SANS, 25)
f_cap = font(FONT_BOLD, 36)
f_dim = font(FONT_BOLD, 31)
f_note = font(FONT_SANS, 23)
f_lead = font(FONT_SANS, 24)
f_spec_k = font(FONT_SANS, 26)
f_spec_v = font(FONT_BOLD, 36)

# ---- 标题区 ----
draw.text((84, 44), "南宋·金叶子", font=f_title, fill=INK)
draw.text((88, 138), "文物三视图 · 工程线稿（正交投影 / 考古测绘线稿）", font=f_sub, fill=(70, 70, 70))
draw.text((88, 182), "正视图、侧视图、俯视图并排　·　无阴影　·　尺寸单位：cm　·　薄片折叠金版，五片错落叠放", font=f_small, fill=(120, 120, 120))

# ---- 右上角规格栏 ----
spec_lines = [
    ("单片长", f"{10.40:.2f}"),
    ("单片宽", f"{2.52:.2f}"),
    ("片厚", f"{0.09:.2f}"),
    ("叠放片数", "5"),
    ("叠放总宽", f"{TOTAL_W:.2f}"),
    ("整体高", f"{TOTAL_H:.2f}"),
]
sx0 = 2780
draw.line([(sx0 - 28, 56), (sx0 - 28, 212)], fill=(170, 170, 170), width=2)
for i, (k, v) in enumerate(spec_lines):
    col = i % 2
    row = i // 2
    cx = sx0 + col * 290
    cy = 58 + row * 50
    draw.text((cx, cy), k, font=f_spec_k, fill=(90, 90, 90))
    wv = draw.textlength(v, font=f_spec_v)
    draw.text((cx + 286 - wv - 40, cy - 6), v, font=f_spec_v, fill=INK)
    draw.text((cx + 286 - wv - 32, cy + 6), "cm" if k != "叠放片数" else "片", font=font(FONT_SANS, 21), fill=(120, 120, 120))
draw.text((sx0, 216), "注：片厚为折叠多层后的厚度；总宽/高/进深为模型包围盒实测。", font=font(FONT_SANS, 21), fill=(140, 140, 140))

# ---- 正视图尺寸 ----
ink_bot_f = fy(bb_min[2])
# 1) 总高（左侧竖直）
dim_v(
    canvas, draw,
    fx(bb_min[0]) - 78, fy(bb_max[2]), fy(bb_min[2]), f"总高 {TOTAL_H:.2f}",
    f_dim,
    ext_lines=[(fx(bb_min[0]) - 6, fy(bb_max[2])), (fx(bb_min[0]) - 6, fy(bb_min[2]))],
    text_dx=-30,
)
# 2) 单片长（最前一片右侧竖直）
dim_v(
    canvas, draw,
    fx(leaf4_max[0]) + 84, fy(leaf4_max[2]), fy(leaf4_min[2]), "单片长 10.40",
    f_dim,
    ext_lines=[(fx(leaf4_max[0]) + 4, fy(leaf4_max[2])), (fx(leaf4_max[0]) + 4, fy(leaf4_min[2]))],
    text_dx=-30,
)
# 3) 单片宽（最前一片下方）
y_dim1 = ink_bot_f + 68
dim_h(
    draw, fx(leaf4_min[0]), fx(leaf4_max[0]), y_dim1, "单片宽 2.52", f_dim,
    ext_lines=[(fx(leaf4_min[0]), fy(leaf4_min[2]) + 4), (fx(leaf4_max[0]), fy(leaf4_min[2]) + 4)],
)
# 4) 叠放总宽（下方第二行）
y_dim2 = ink_bot_f + 122
dim_h(
    draw, fx(bb_min[0]), fx(bb_max[0]), y_dim2, f"叠放总宽 {TOTAL_W:.2f}", f_dim,
    ext_lines=[(fx(bb_min[0]), fy(bb_min[2]) + 4), (fx(bb_max[0]), fy(bb_max[2]) + 4)],
)

# 折角引线（最前一片顶左折角）
fold_pt = (fx(leaf4_min[0] + 0.0068), fy(leaf4_max[2] - 0.0062))
draw.ellipse([fold_pt[0] - 6, fold_pt[1] - 6, fold_pt[0] + 6, fold_pt[1] + 6], outline=DIM, width=2)
draw.line([(fold_pt[0], fold_pt[1]), (fold_pt[0] - 26, 238)], fill=LEAD, width=2)
draw.line([(fold_pt[0] - 26, 238), (fold_pt[0] - 300, 238)], fill=LEAD, width=2)
draw.text((fold_pt[0] - 294, 238), "折角：顶角沿斜线折向背面并翘起", font=f_lead, fill=LEAD, anchor="lm")

# ---- 侧视图尺寸 ----
# 叠放进深（下方）
dim_h(
    draw, sx(bb_min[1]), sx(bb_max[1]), y_dim1, f"叠放进深 {TOTAL_D:.2f}", f_dim,
    ext_lines=[(sx(bb_min[1]), fy(bb_min[2]) + 4), (sx(bb_max[1]), fy(bb_min[2]) + 4)],
    text_dy=36,
)
# 片厚引线（最前一片在侧视图中的上端边缘，位于最左侧；文字置于左侧空白）
th_pt = (sx(leaf4_min[1]) - 1, fy(leaf4_max[2] - 0.016))
draw.ellipse([th_pt[0] - 6, th_pt[1] - 6, th_pt[0] + 6, th_pt[1] + 6], outline=DIM, width=2)
draw.line([(th_pt[0] - 5, th_pt[1]), (th_pt[0] - 44, th_pt[1] - 26)], fill=LEAD, width=2)
draw.line([(th_pt[0] - 44, th_pt[1] - 26), (th_pt[0] - 66, th_pt[1] - 26)], fill=LEAD, width=2)
tx_ = th_pt[0] - 74
draw.text((tx_, th_pt[1] - 52), "片厚 0.09（多层折叠）", font=f_lead, fill=LEAD, anchor="rm")
draw.text((tx_, th_pt[1] - 14), "侧视呈一条很细的线", font=f_lead, fill=LEAD, anchor="rm")
draw.text((tx_, th_pt[1] + 24), "五片错落可见五道细线", font=f_lead, fill=LEAD, anchor="rm")

# ---- 俯视图尺寸 ----
# 单片宽（最前一片下方）
top_bottom = ty(bb_min[1]) + 46
dim_h(
    draw, tx(leaf4_min[0]), tx(leaf4_max[0]), top_bottom, "单片宽 2.52", f_dim,
    ext_lines=[(tx(leaf4_min[0]), ty(leaf4_min[1]) + 4), (tx(leaf4_max[0]), ty(leaf4_min[1]) + 4)],
    text_dy=34,
)
# 叠放进深（右侧竖直）
dim_v(
    canvas, draw,
    tx(bb_max[0]) + 62, ty(bb_max[1]), ty(bb_min[1]), f"进深 {TOTAL_D:.2f}",
    f_dim,
    ext_lines=[(tx(bb_max[0]) + 4, ty(bb_max[1])), (tx(bb_max[0]) + 4, ty(bb_min[1]))],
    text_dx=-30,
)

# ---- 视图题注 ----
cap_y = max(y_dim2 + 44, 1318)
text_center(draw, (FX0 + RES_F[0] * S / 2.0, cap_y), "正视图（主视）", f_cap, CAP)
text_center(draw, (SX0 + RES_S[0] * S / 2.0, cap_y), "侧视图（右视）", f_cap, CAP)
text_center(draw, (TX0 + RES_T[0] * S / 2.0, top_bottom + 88), "俯视图（阶梯叠放与折角）", f_cap, CAP)

# ---- 底部说明 ----
draw.line([(84, H - 72), (W - 84, H - 72)], fill=(205, 205, 205), width=2)
draw.text(
    (84, H - 54),
    "说明：三视图由 Blender 5.2.2 参数化模型（tools/blender/build_leaf.py）正交投影 + Freestyle 轮廓渲染生成，正面戳记字形为线稿叠加；"
    "模型文件 assets/exports/SS02_GOLD_LEAF.glb。",
    font=f_note, fill=NOTE,
)
draw.text((W - 84, H - 76), "可见比例 1 cm = 7.2 px（正/侧视）　·　2026-12-27", font=f_note, fill=NOTE, anchor="ra")

OUT.parent.mkdir(parents=True, exist_ok=True)
canvas.save(OUT, optimize=True)
print("[compose-leaf] saved:", OUT, canvas.size)
