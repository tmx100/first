# -*- coding: utf-8 -*-
"""把 Blender 渲染的 1958 岸桥正/侧/俯三视正交线稿排成带尺寸与结构注记的工程图纸。

输入（由 tools/blender/build_crane.py 生成，真实米 → 像素 33.333 px/m）：
    assets/review/crane/line_front.png  2400x1500   视野 72 m 宽，中心 (x=21, z=20)
    assets/review/crane/line_side.png   1000x1500   视野 45 m 高，中心 (y=0, z=20)
    assets/review/crane/line_top.png    2400x760    视野 72 m 宽，中心 (x=21, y=0)
输出：
    docs/1958岸桥-三视图.png

运行：
    backend/.venv/Scripts/python.exe tools/compose_crane_views.py
"""
from __future__ import annotations

from pathlib import Path

import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "blender"))
import crane_spec as S  # noqa: E402

SRC = ROOT / "assets" / "review" / "crane"
OUT = ROOT / "docs" / "1958岸桥-三视图.png"

# ---- 与 build_crane.py 一致的渲染常量 ----
PPM = 2400 / 72.0               # 33.3333 px / m（三视图同比例）
RES_F = (2400, 1500)
RES_S = (1000, 1500)
RES_T = (2400, 760)
CX_F, CZ_F = 21.0, 20.0
CY_S, CZ_S = 0.0, 20.0
CX_T, CY_T = 21.0, 0.0

# ---- 图纸版式（像素） ----
W, H = 3900, 2140
SC = 0.62                       # 线稿缩放
FX0, FY0 = 150, 320
SX0, SY0 = 1740, 320
TX0, TY0 = 150, 1470

INK = (20, 20, 20)
DIM = (158, 54, 42)
DIM_TEXT = (128, 38, 28)
GRAY = (125, 125, 125)
CAP = (32, 32, 32)
NOTE = (105, 105, 105)
LEAD = (70, 70, 70)
MUTED = (125, 130, 136)

FONT_TITLE = "C:/Windows/Fonts/STSONG.TTF"
FONT_SANS = "C:/Windows/Fonts/msyh.ttc"
FONT_BOLD = "C:/Windows/Fonts/msyhbd.ttc"
FONT_NUM = "C:/Windows/Fonts/timesbd.ttf"


def font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.truetype(FONT_SANS, size)


# ---- 实物坐标 → 图纸坐标 ----
def fx(x: float) -> float:
    return FX0 + (RES_F[0] / 2.0 + (x - CX_F) * PPM) * SC


def fy(z: float) -> float:
    return FY0 + (RES_F[1] / 2.0 - (z - CZ_F) * PPM) * SC


def sx(y: float) -> float:
    return SX0 + (RES_S[0] / 2.0 + (y - CY_S) * PPM) * SC


def sy(z: float) -> float:
    return SY0 + (RES_S[1] / 2.0 - (z - CZ_S) * PPM) * SC


def tx(x: float) -> float:
    return TX0 + (RES_T[0] / 2.0 + (x - CX_T) * PPM) * SC


def ty(y: float) -> float:
    return TY0 + (RES_T[1] / 2.0 - (y - CY_T) * PPM) * SC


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
    tmp = Image.new("RGBA", (640, 100), (255, 255, 255, 0))
    d = ImageDraw.Draw(tmp)
    d.text((320, 50), text, font=fnt, fill=fill, anchor="mm")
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


def marker(canvas: Image.Image, draw: ImageDraw.ImageDraw, xy, num: int, r: int = 17) -> None:
    x, y = xy
    draw.ellipse([x - r, y - r, x + r, y + r], fill=DIM)
    draw.text((x, y), str(num), font=font(FONT_NUM, int(r * 1.25)), fill=(255, 255, 255), anchor="mm")


# ==========================================================================
canvas = Image.new("RGB", (W, H), (255, 255, 255))
draw = ImageDraw.Draw(canvas)

# ---- 三视线稿 ----
paste_lineart(canvas, SRC / "line_front.png", (FX0, FY0), (int(RES_F[0] * SC), int(RES_F[1] * SC)))
paste_lineart(canvas, SRC / "line_side.png", (SX0, SY0), (int(RES_S[0] * SC), int(RES_S[1] * SC)))
paste_lineart(canvas, SRC / "line_top.png", (TX0, TY0), (int(RES_T[0] * SC), int(RES_T[1] * SC)))

# ---- 字体 ----
f_title = font(FONT_TITLE, 74)
f_sub = font(FONT_SANS, 30)
f_small = font(FONT_SANS, 25)
f_cap = font(FONT_BOLD, 36)
f_dim = font(FONT_BOLD, 30)
f_note = font(FONT_SANS, 23)
f_spec_k = font(FONT_SANS, 27)
f_spec_v = font(FONT_BOLD, 34)
f_spec_u = font(FONT_SANS, 21)
f_mk = font(FONT_BOLD, 25)
f_mkd = font(FONT_SANS, 22)

# ---- 标题区 ----
draw.text((96, 42), "1958 岸桥", font=f_title, fill=INK)
draw.text((100, 138), "世界第一台岸边集装箱装卸岸桥 · 三视图工程线稿（正交投影）", font=f_sub, fill=(70, 70, 70))
draw.text((100, 184), "正视图、侧视图、俯视图并排　·　无阴影　·　尺寸单位：m（实物尺寸）　·　蓝色 A 型门式钢架 / 机房 / 海侧悬臂　·　展示模型比例 1:40", font=f_small, fill=(120, 120, 120))

# ---- 右上角规格栏 ----
spec_lines = [
    ("总高", "40.00", "m"),
    ("大车轨距", "10.50", "m"),
    ("海侧臂展", "54.00", "m"),
    ("陆侧后伸", "9.00", "m"),
    ("门架轮距", "11.40", "m"),
    ("模型比例", "1:40", ""),
    ("整机全长", "66.66", "m"),
    ("吊具", "12.20×2.44", "m"),
]
sx0, sy0 = 2500, 52
col_w = 460
draw.line([(sx0 - 34, 58), (sx0 - 34, 252)], fill=(170, 170, 170), width=2)
for i, (k, v, u) in enumerate(spec_lines):
    col = i % 2
    row = i // 2
    cx = sx0 + col * col_w
    cy = sy0 + row * 48
    draw.text((cx, cy), k, font=f_spec_k, fill=(90, 90, 90))
    wv = draw.textlength(v, font=f_spec_v)
    if u:
        draw.text((cx + 420 - wv - 34, cy - 4), v, font=f_spec_v, fill=INK)
        draw.text((cx + 420 - wv - 28, cy + 8), u, font=f_spec_u, fill=(120, 120, 120))
    else:
        draw.text((cx + 420 - wv - 2, cy - 4), v, font=f_spec_v, fill=INK)
draw.text((sx0, 262), "注：尺寸为实物标注（单位 m）；展示模型 1:40，模型高约 1.00 m、全长约 1.67 m；臂展自铰点量至臂尖。", font=font(FONT_SANS, 21), fill=(140, 140, 140))

# ---- 结构注记（右侧栏）----
draw.line([(sx0 - 34, 372), (W - 84, 372)], fill=(210, 210, 210), width=2)
draw.text((sx0 - 34, 392), "结构注记", font=f_mk, fill=INK)
entries = [
    ("机房", "白漆钢板房，长侧面蓝字「CHINA PORT MUSEUM」与港口博物馆馆徽"),
    ("塔顶滑轮组", "双滑轮与四组拉杆 / 背拉杆，悬吊整根臂架"),
    ("臂架", "箱形桁架，海侧悬臂 54 m、陆侧后伸 9 m，两侧设走道与栏杆"),
    ("小车", "黄色起升小车，沿臂架下弦轨道运行"),
    ("吊具", "20 ft 集装箱吊具（12.20 × 2.44 m），四绳悬吊"),
    ("司机室", "悬于臂架下方，可俯视吊运作业面"),
    ("A 型门式钢架", "箱形支腿、前后门梁、同侧联杆与 X 斜撑，轮距 11.40 m"),
    ("大车行走机构", "每腿 4 轮台车，沿轨距 10.50 m 的大车轨道行走"),
    ("爬梯与休息平台", "后支腿外侧斜梯，经三层平台通达臂架走道"),
]
ey = 462
for i, (t, d) in enumerate(entries):
    marker(canvas, draw, (sx0 + 2, ey + 16), i + 1, r=17)
    draw.text((sx0 + 32, ey - 4), t, font=f_mk, fill=INK)
    draw.text((sx0 + 32, ey + 30), d, font=f_mkd, fill=(95, 100, 106))
    ey += 86
# 视图向说明
draw.line([(sx0 - 34, ey + 14), (W - 84, ey + 14)], fill=(210, 210, 210), width=2)
draw.text((sx0 - 34, ey + 34), "视图向：正视图自陆侧（沿 -Y）望向海侧，臂架向右前伸；", font=f_mkd, fill=(110, 114, 120))
draw.text((sx0 - 34, ey + 68), "侧视图自海侧（沿 -X）望向门架，门框左右对称；俯视图上为 +Y。", font=f_mkd, fill=(110, 114, 120))

# ---- 正视图尺寸 ----
# 1) 总高（左侧竖直）
dim_v(canvas, draw, fx(-12.0) - 62, fy(S.H_TOTAL), fy(0.0), "总高 40.00", f_dim,
      ext_lines=[(fx(-12.0) - 6, fy(S.H_TOTAL)), (fx(-12.0) - 6, fy(0.0))], text_dx=-30)
# 2) 后伸 9.00（臂架后段下方，文字左移避开后支腿）与 海侧臂展 54.00（臂架下方 z=20.2）
dim_h(draw, fx(S.BOOM_BACK), fx(0.0), fy(23.55), "后伸 9.00", f_dim,
      ext_lines=[(fx(S.BOOM_BACK), fy(S.BOOM_BOT) + 4), (fx(0.0), fy(S.BOOM_BOT) + 4)], text_dy=36, text_dx=-62)
y_arm = fy(20.2)
dim_h(draw, fx(0.0), fx(S.BOOM_TIP), y_arm, "海侧臂展 54.00", f_dim,
      ext_lines=[(fx(0.0), fy(S.BOOM_BOT) - 4), (fx(S.BOOM_TIP), fy(S.BOOM_BOT) - 4)], text_dy=-32)
# 3) 门架轮距 11.40（基座下方）
y_base = fy(0.0)
dim_h(draw, fx(-S.FOOT_X), fx(S.FOOT_X), y_base + 56, "门架轮距 11.40", f_dim,
      ext_lines=[(fx(-S.FOOT_X), y_base + 8), (fx(S.FOOT_X), y_base + 8)], text_dy=32)

# 结构编号（对应右侧栏）
for num, (x, z) in enumerate([
    (-6.2, 36.1),      # ① 机房
    (0.15, 39.55),     # ② 塔顶滑轮组
    (36.0, 22.95),     # ③ 臂架（引线指向桁架底弦）
    (17.5, 24.62),     # ④ 小车
    (21.6, 12.05),     # ⑤ 吊具
    (10.3, 22.55),     # ⑥ 司机室
    (4.75, 8.2),       # ⑦ A 型门式钢架（前支腿）
    (5.7, 1.9),        # ⑧ 大车台车
    (-5.85, 15.35),    # ⑨ 爬梯（引线指向后支腿外侧斜梯）
], start=1):
    marker(canvas, draw, (fx(x), fy(z)), num)
# 引线
draw.line([(fx(36.0), fy(23.25)), (fx(36.0), fy(S.BOOM_BOT) - 5)], fill=DIM, width=2)
draw.line([(fx(-5.55), fy(15.35)), (fx(-3.75), fy(15.35))], fill=DIM, width=2)

# ---- 侧视图尺寸 ----
y_base_s = sy(0.0)
dim_h(draw, sx(-S.RAIL_Y), sx(S.RAIL_Y), y_base_s + 56, "大车轨距 10.50", f_dim,
      ext_lines=[(sx(-S.RAIL_Y), y_base_s + 8), (sx(S.RAIL_Y), y_base_s + 8)], text_dy=32)
dim_v(canvas, draw, sx(8.2) + 66, sy(S.H_TOTAL), sy(0.0), "总高 40.00", f_dim,
      ext_lines=[(sx(8.2) + 6, sy(S.H_TOTAL)), (sx(8.2) + 6, sy(0.0))], text_dx=-30)

# ---- 俯视图尺寸 ----
dim_h(draw, tx(-12.0), tx(54.66), ty(-10.2), "整机全长 66.66", f_dim,
      ext_lines=[(tx(-12.0), ty(-8.2) + 4), (tx(54.66), ty(-8.2) + 4)], text_dy=-30)
dim_v(canvas, draw, tx(57.2), ty(S.RAIL_Y), ty(-S.RAIL_Y), "大车轨距 10.50", f_dim,
      ext_lines=[(tx(55.4), ty(S.RAIL_Y)), (tx(55.4), ty(-S.RAIL_Y))], text_dx=30)

# ---- 视图题注 ----
cap_y = FY0 + int(RES_F[1] * SC) + 98
text_center(draw, (FX0 + RES_F[0] * SC / 2.0, cap_y), "正视图（主视 · 臂架与 A 型门架）", f_cap, CAP)
text_center(draw, (SX0 + RES_S[0] * SC / 2.0, cap_y), "侧视图（海侧视向）", f_cap, CAP)
top_bottom = TY0 + int(RES_T[1] * SC)
text_center(draw, (TX0 + RES_T[0] * SC / 2.0, top_bottom + 64), "俯视图（轨道、门架、机房、悬臂与小车位置）", f_cap, CAP)

# ---- 底部说明 ----
draw.line([(96, H - 72), (W - 84, H - 72)], fill=(205, 205, 205), width=2)
draw.text(
    (96, H - 52),
    "说明：三视图由 Blender 5.2 参数化模型（tools/blender/build_crane.py）正交投影 + Freestyle 轮廓渲染生成；尺寸为实物标注，模型文件 assets/exports/MOD01_CONTAINER_CRANE.glb。",
    font=f_note, fill=NOTE,
)
draw.text((W - 84, H - 52), "可见比例 1 m = 20.7 px（三视同比例）　·　2026-12-28", font=f_note, fill=NOTE, anchor="ra")

OUT.parent.mkdir(parents=True, exist_ok=True)
canvas.save(OUT, optimize=True)
print("[compose-crane] saved:", OUT, canvas.size)
