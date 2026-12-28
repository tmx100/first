# -*- coding: utf-8 -*-
"""把 Blender 渲染的宋代明州神舟正 / 侧 / 俯三视正交线稿排成带尺寸与结构注记的工程图纸。

输入（由 tools/blender/build_ship.py 生成，构建坐标为展示模型米）：
    assets/review/ship/line_front.png   2600x1600   右舷侧视（自 -Y 望向 +Y），图右为船艏
    assets/review/ship/line_side.png     700x1600   艏视（自 +X 望向 -X），图右为左舷
    assets/review/ship/line_top.png     2600x820    俯视（自 +Z 向下），图右为船艏、图上为左舷
    assets/tmp/ship_stats.json
输出：
    docs/宋代明州神舟-三视图.png

运行：backend/.venv/Scripts/python.exe tools/compose_ship_views.py
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "assets" / "review" / "ship"
STATS = ROOT / "assets" / "tmp" / "ship_stats.json"
OUT = ROOT / "docs" / "宋代明州神舟-三视图.png"

ST = json.loads(STATS.read_text(encoding="utf-8"))
K = float(ST["line"]["k_px"])                       # 渲染比例 170 px/m
BMIN = ST["bbox_pre"]["min"]
BMAX = ST["bbox_pre"]["max"]
CX, CY, CZ = ST["center_pre"]
DIMS = ST["dimensions_m"]
RES_F = tuple(ST["line"]["front"]["res"])
RES_S = tuple(ST["line"]["side"]["res"])
RES_T = tuple(ST["line"]["top"]["res"])

# ---- 图纸版式 ----
W, H = 3840, 2120
SC = 0.60
FX0, FY0 = 140, 300
SX0, SY0 = 1770, 300
TX0, TY0 = 140, 1400
PANEL_X = 2280

INK = (20, 20, 20)
DIMC = (158, 54, 42)
DIM_TEXT = (128, 38, 28)
GRAY = (125, 125, 125)
NOTE = (105, 105, 105)
WL = (70, 110, 150)

FONT_TITLE = "C:/Windows/Fonts/STSONG.TTF"
FONT_SANS = "C:/Windows/Fonts/msyh.ttc"
FONT_BOLD = "C:/Windows/Fonts/msyhbd.ttc"
FONT_NUM = "C:/Windows/Fonts/arialbd.ttf"


def font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.truetype(FONT_SANS, size)


# ---- 模型坐标 → 图纸坐标 ----
def fx(x: float) -> float:
    return FX0 + (RES_F[0] / 2.0 + (x - CX) * K) * SC


def fy(z: float) -> float:
    return FY0 + (RES_F[1] / 2.0 - (z - CZ) * K) * SC


def sx(y: float) -> float:
    return SX0 + (RES_S[0] / 2.0 + (y - CY) * K) * SC


def sy(z: float) -> float:
    return SY0 + (RES_S[1] / 2.0 - (z - CZ) * K) * SC


def tx(x: float) -> float:
    return TX0 + (RES_T[0] / 2.0 + (x - CX) * K) * SC


def ty(y: float) -> float:
    return TY0 + (RES_T[1] / 2.0 - (y - CY) * K) * SC


def paste_lineart(canvas: Image.Image, path: Path, pos, size) -> None:
    im = Image.open(path).convert("L")
    im = im.resize(size, Image.LANCZOS)
    im = im.point(lambda v: 0 if v <= 150 else (255 if v >= 240 else int((v - 150) * 255 / 90)))
    canvas.paste(Image.merge("RGB", (im, im, im)), pos)


def arrow(draw: ImageDraw.ImageDraw, tip, direction: str, length=17, half=4.6, fill=DIMC) -> None:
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
    tmp = Image.new("RGBA", (640, 100), (255, 255, 255, 0))
    d = ImageDraw.Draw(tmp)
    d.text((320, 50), text, font=fnt, fill=fill, anchor="mm")
    rot = tmp.rotate(90, expand=True, resample=Image.BICUBIC)
    canvas.paste(rot, (int(x - rot.width / 2), int(y - rot.height / 2)), rot)


def dim_h(draw, x1: float, x2: float, y: float, text: str, fnt, ext_lines=None, text_dy=-30, text_dx=0) -> None:
    if ext_lines:
        for ex, ey in ext_lines:
            sgn = 1 if y >= ey else -1
            draw.line([(ex, ey), (ex, y + sgn * 8)], fill=DIMC, width=2)
    draw.line([(x1, y), (x2, y)], fill=DIMC, width=2)
    arrow(draw, (x1, y), "left")
    arrow(draw, (x2, y), "right")
    text_center(draw, ((x1 + x2) / 2.0 + text_dx, y + text_dy), text, fnt, DIM_TEXT)


def dim_v(canvas, draw, x: float, y_top: float, y_bot: float, text: str, fnt, ext_lines=None, text_dx=-32) -> None:
    if ext_lines:
        for ex, ey in ext_lines:
            sgn = 1 if x >= ex else -1
            draw.line([(ex, ey), (x + sgn * 8, ey)], fill=DIMC, width=2)
    draw.line([(x, y_top), (x, y_bot)], fill=DIMC, width=2)
    arrow(draw, (x, y_top), "up")
    arrow(draw, (x, y_bot), "down")
    text_rot90(canvas, (x + text_dx, (y_top + y_bot) / 2.0), text, fnt, DIM_TEXT)


def marker(canvas, draw, xy, num: int, r: int = 16) -> None:
    x, y = xy
    draw.ellipse([x - r, y - r, x + r, y + r], fill=DIMC, outline=(255, 255, 255), width=2)
    draw.text((x, y - 1), str(num), font=font(FONT_NUM, 23 if num < 10 else 20), fill=(255, 255, 255), anchor="mm")


def dashed_h(draw, x1: float, x2: float, y: float, dash: int = 16, gap: int = 10, fill=WL, width: int = 2) -> None:
    x = x1
    while x < x2:
        draw.line([(x, y), (min(x + dash, x2), y)], fill=fill, width=width)
        x += dash + gap


# ==========================================================================
canvas = Image.new("RGB", (W, H), (255, 255, 255))
draw = ImageDraw.Draw(canvas)

paste_lineart(canvas, SRC / "line_front.png", (FX0, FY0), (int(RES_F[0] * SC), int(RES_F[1] * SC)))
paste_lineart(canvas, SRC / "line_side.png", (SX0, SY0), (int(RES_S[0] * SC), int(RES_S[1] * SC)))
paste_lineart(canvas, SRC / "line_top.png", (TX0, TY0), (int(RES_T[0] * SC), int(RES_T[1] * SC)))

f_title = font(FONT_TITLE, 76)
f_sub = font(FONT_SANS, 30)
f_small = font(FONT_SANS, 24)
f_cap = font(FONT_BOLD, 34)
f_dim = font(FONT_BOLD, 27)
f_spec_k = font(FONT_SANS, 26)
f_spec_v = font(FONT_BOLD, 40)
f_spec_u = font(FONT_SANS, 21)
f_mk = font(FONT_BOLD, 26)
f_mkd = font(FONT_SANS, 21)

# ---- 标题区 ----
draw.text((96, 44), "宋代明州神舟", font=f_title, fill=INK)
draw.text((100, 140), "北宋 · 明州（今宁波）造船与外交远航 · 三视图工程线稿（正交投影）", font=f_sub, fill=(70, 70, 70))
draw.text((100, 186), "尖底宽体　·　首尾高昂　·　三桅竹篾硬帆　·　多层甲板舱室　·　无阴影正交线稿　·　尺寸单位：m（展示船模尺度）", font=f_small, fill=(120, 120, 120))
draw.line([(96, 236), (W - 96, 236)], fill=(190, 190, 190), width=2)

# ---- 设计水线 ----
dashed_h(draw, fx(BMIN[0]) - 14, fx(BMAX[0]) + 14, fy(0.0))
draw.text((fx(BMAX[0]) + 22, fy(0.0) - 14), "WL", font=font(FONT_SANS, 21), fill=WL)
dashed_h(draw, sx(BMIN[1]) - 12, sx(BMAX[1]) + 12, sy(0.0), dash=12, gap=8)
draw.text((sx(BMAX[1]) + 16, sy(0.0) - 14), "WL", font=font(FONT_SANS, 20), fill=WL)

# ---- 右上角规格栏（2 列 × 4 行） ----
spec_lines = [
    ("总长（含艉旗与舵）", f"{DIMS['length']:.2f}", "m"),
    ("船体长（艏艉垂线间）", f"{DIMS['hull_length']:.2f}", "m"),
    ("最大船宽", f"{DIMS['beam']:.2f}", "m"),
    ("总高（龙骨底至桅旗）", f"{DIMS['height']:.2f}", "m"),
    ("水线至船中龙骨", f"{DIMS['draft_below_waterline']:.2f}", "m"),
    ("桅杆（首 / 主 / 尾）", "3", "桅"),
    ("主帆（宽 × 高）", "2.95×2.90", "m"),
    ("水密舱壁 / 肋板", "5 / 10", "道"),
]
sx0, sy0 = PANEL_X, 300
col_w = 720
row_h = 80
for i, (k, v, u) in enumerate(spec_lines):
    col = i % 2
    row = i // 2
    cx = sx0 + col * col_w
    cy = sy0 + row * row_h
    draw.text((cx, cy), k, font=f_spec_k, fill=(100, 100, 100))
    wv = draw.textlength(v, font=f_spec_v)
    vx = cx + 500 - wv
    draw.text((vx, cy + 28), v, font=f_spec_v, fill=INK)
    if u:
        draw.text((vx + wv + 8, cy + 42), u, font=font(FONT_SANS, 20), fill=(125, 125, 125))

# ---- 结构注记 ----
rule_y = sy0 + 4 * row_h + 18
draw.line([(PANEL_X, rule_y), (W - 96, rule_y)], fill=(200, 200, 200), width=2)
draw.text((PANEL_X, rule_y + 14), "结构注记", font=f_mk, fill=INK)
entries = [
    ("艉楼舱室", "高起艉楼三面开窗，内置船舱并伸出大舵柄；重檐翘角屋顶，檐角悬灯笼"),
    ("艉旗", "艉部旗杆悬黄底红边大旗，标示船队旗舰；桅顶另悬红色牙旗"),
    ("竹篾硬帆", "主帆宽 2.95 m、高 2.90 m，设 9 道横向竹撑道；首帆 7 道、尾帆 6 道"),
    ("三桅", "首桅、主桅（桅顶高 5.85 m）、尾桅渐次降低，桅身加铁箍，桅顶设桅冠"),
    ("索具", "前支索、后支索与左右舷侧支索，侧支索带绳梯横档，缆绳通至甲板系固"),
    ("舷侧栏杆", "沿舷墙顶通长设置（首尾随舷弧起翘），立柱带柱头，中设横栏"),
    ("主甲板", "随首尾起翘的弧形甲板，列板铺装并设两侧护木与舷边水沟"),
    ("船壳与骨架", "尖底 V 形横剖面、尖底宽体；左右外板包覆 10 道肋板与 5 道水密舱壁"),
    ("大舵", "艉悬舵叶（高 2.50 m）配深入艉楼的大舵柄，舵杆与舵叶以三道铁箍加固"),
    ("船首石锚", "双锚悬于船首两舷，锚干、锚担、锚臂与锚爪齐备，锚缆系于舷墙"),
    ("货舱口格栅", "主甲板木格栅舱口，围板高出甲板，下通底舱；旁边设绞缆盘与缆桩"),
    ("甲板小艇", "舱面舢板（长 1.36 m），供靠泊与转运；位于绞缆盘与艏楼之间"),
    ("绞缆盘", "甲板绞盘，径向扳杠可推转，用于起锚与收放帆缆"),
    ("艏楼", "高起艏甲板与低矮艏舱，前设卧式绞盘；高翘艏柱与艏旗相呼应"),
]
ey = rule_y + 66
for i, (t, d) in enumerate(entries):
    marker(canvas, draw, (PANEL_X + 17, ey + 14), i + 1, r=16)
    draw.text((PANEL_X + 46, ey - 6), t, font=f_mk, fill=INK)
    draw.text((PANEL_X + 46, ey + 28), d, font=f_mkd, fill=(92, 98, 104))
    ey += 66

# ---- 视图向说明 ----
draw.line([(PANEL_X, ey + 6), (W - 96, ey + 6)], fill=(200, 200, 200), width=2)
draw.text((PANEL_X, ey + 20), "视图向：正视图自右舷（沿 -Y）望向左舷，船艏朝右；侧视图自艏部（沿 -X）望向艉部，图右为左舷；", font=f_mkd, fill=(105, 110, 116))
draw.text((PANEL_X, ey + 50), "俯视图自上方（沿 -Z）俯视，船艏朝右、图上方为左舷；三视同比例 102 px/m（模型米）。", font=f_mkd, fill=(105, 110, 116))
draw.text((PANEL_X, ey + 92), "分解视图：①–⑭ 为 GLB 中的命名部件，可在展厅内点击「分解」按钮拆解查看总体结构。", font=font(FONT_BOLD, 22), fill=(128, 38, 28))

# ---- 正视图尺寸与注记 ----
xmin, xmax = BMIN[0], BMAX[0]
zmin, zmax = BMIN[2], BMAX[2]
# 总高（左侧竖直）
dim_v(canvas, draw, fx(xmin) - 62, fy(zmax), fy(zmin), f"总高 {DIMS['height']:.2f} m", f_dim,
      ext_lines=[(fx(xmin), fy(zmax)), (fx(xmin), fy(zmin))])
# 船体长（下方水平）
y_len = fy(zmin) + 58
dim_h(draw, fx(-6.0), fx(6.08), y_len, f"船体长 {DIMS['hull_length']:.2f} m", f_dim,
      ext_lines=[(fx(-6.0), fy(-0.5)), (fx(6.08), fy(0.2))])
# 艉部旗与舵总长引注
draw.text((fx(xmin) + 8, fy(zmax) - 42), "含艉旗与舵：总长 13.04 m", font=font(FONT_SANS, 21), fill=NOTE, anchor="lm")

# 正视图部件标记
front_marks = [
    (1, -4.68, 1.72), (2, -6.38, 3.28), (3, -0.64, 4.18), (4, 3.35, 4.55),
    (5, 4.55, 3.42), (6, 0.62, 1.42), (8, -2.35, -0.05), (9, -6.36, -0.55),
    (10, 5.28, 0.92), (14, 4.48, 1.82),
]
for num, mx, mz in front_marks:
    marker(canvas, draw, (fx(mx), fy(mz)), num)

# ---- 侧视图尺寸 ----
dim_h(draw, sx(BMIN[1]), sx(BMAX[1]), y_len, f"最大船宽 {DIMS['beam']:.2f} m", f_dim,
      ext_lines=[(sx(BMIN[1]), sy(0.55)), (sx(BMAX[1]), sy(0.55))])

# ---- 俯视图尺寸与注记 ----
draw.text((tx(xmin), TY0 - 44), "俯视图（自上方）· 船艏朝右、图上方为左舷", font=font(FONT_BOLD, 25), fill=NOTE)
dim_h(draw, tx(xmin), tx(xmax), ty(BMIN[1]) + 42, f"总长 {DIMS['length']:.2f} m（含艉旗与舵）", f_dim,
      ext_lines=[(tx(xmin), ty(0.0)), (tx(xmax), ty(0.0))])
dim_v(canvas, draw, tx(xmax) + 46, ty(BMAX[1]), ty(BMIN[1]), f"最大船宽 {DIMS['beam']:.2f} m", f_dim,
      ext_lines=[(tx(xmax), ty(BMAX[1])), (tx(xmax), ty(BMIN[1]))], text_dx=34)
top_marks = [
    (7, 0.95, -0.92), (11, -1.85, 0.02), (12, 2.55, 0.20), (13, 1.30, 0.0),
]
for num, mx, my in top_marks:
    marker(canvas, draw, (tx(mx), ty(my)), num)

# ---- 视图题注 ----
cap_y = FY0 + RES_F[1] * SC + 34
draw.text((FX0, cap_y), "正视图（右舷侧视，沿 -Y）", font=f_cap, fill=INK)
draw.text((SX0, cap_y), "侧视图（艏向，沿 -X）", font=f_cap, fill=INK)
cap_y2 = TY0 + RES_T[1] * SC + 40
draw.text((TX0, cap_y2), "俯视图（自上方，沿 -Z）", font=f_cap, fill=INK)

# ---- 底部题注 ----
foot_y = cap_y2 + 84
draw.line([(96, foot_y - 14), (W - 96, foot_y - 14)], fill=(210, 210, 210), width=2)
draw.text((96, foot_y), "说明：模型为 Blender 参数化复原船模（22 个命名部件 / 约 2.1 万三角面，见 GLB），双面主导的深棕旧木贴图为可平铺 1024² 底色 + 法线 + 粗糙金属度；", font=font(FONT_SANS, 22), fill=(120, 120, 120))
draw.text((96, foot_y + 32), "展厅陈列于大厅正中央的椭圆形潮池中：龙骨以下约 1.77 m 没入池面之下，露出水线以上船体与三桅巨帆；点击「分解」可按 ①–⑭ 的层次拆开船壳、骨架、甲板、舱室、桅帆与舵锚。", font=font(FONT_SANS, 22), fill=(120, 120, 120))
draw.text((W - 96, foot_y + 32), "2026-12-28", font=font(FONT_SANS, 22), fill=(150, 150, 150), anchor="ra")

OUT.parent.mkdir(parents=True, exist_ok=True)
canvas.save(OUT, optimize=True)
print(f"[compose-ship] saved {OUT} ({canvas.size[0]}x{canvas.size[1]}, {OUT.stat().st_size} B)")
