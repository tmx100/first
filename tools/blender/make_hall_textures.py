"""生成“港通天下”海洋叙事展厅的 PBR 贴图（砂岩浮雕墙、木地板、星空穹顶、导览屏）。

由 build_hall_maritime.py 调用或单独运行：
    backend/.venv/Scripts/python.exe tools/blender/make_hall_textures.py

产出 assets/textures/hall/：
    wall_{z1..z5,feat}_basecolor.jpg / wall_*_normal.jpg   2048x1024 砂岩浮雕刻纹
    floor_wood_basecolor.jpg / floor_wood_normal.jpg        1024x1024 深色胡桃木地板（平铺）
    dome_stars.jpg                                          2048x1024 深蓝星空
    kiosk_screen.png                                        1280x720 导览屏 UI
    assets/tmp/hall_texture_preview.png                     贴图自检拼图
"""
from __future__ import annotations

import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets" / "textures" / "hall"
TMP = ROOT / "assets" / "tmp"
OUT.mkdir(parents=True, exist_ok=True)
TMP.mkdir(parents=True, exist_ok=True)

FONT_DIR = Path("C:/Windows/Fonts")
GALLERY_NAME = "港通天下 · 中国港口历史陈列"
SAND_LIGHT = np.array([0.93, 0.845, 0.69], dtype=np.float32)
SAND_DARK = np.array([0.26, 0.19, 0.12], dtype=np.float32)


def frange(a: float, b: float, n: int):
    return [a + (b - a) * i / (n - 1) for i in range(n)]


def gauss_np(a: np.ndarray, sigma: float) -> np.ndarray:
    """FFT 高斯模糊（float32，周期边界）。"""
    if sigma <= 0:
        return a.astype(np.float32, copy=False)
    h, w = a.shape
    fy = np.fft.fftfreq(h, d=1.0)[:, None].astype(np.float32)
    fx = np.fft.rfftfreq(w, d=1.0)[None, :].astype(np.float32)
    g = np.exp(-2.0 * (math.pi ** 2) * (sigma ** 2) * (fx * fx + fy * fy)).astype(np.float32)
    return np.fft.irfft2(np.fft.rfft2(a.astype(np.float32)) * g, s=a.shape).astype(np.float32)


# ---------------------------------------------------------------------------
# 手绘式浮雕图层画布
# ---------------------------------------------------------------------------
class Panel:
    """四层高度遮罩（low / mid / high / fine）+ 凹刻层 groove，坐标用 (fx, fy)，fy=0 墙脚、1 墙顶。"""

    def __init__(self, w: int, h: int, ss: int = 2):
        self.w0, self.h0 = w, h
        self.W, self.H = w * ss, h * ss
        self.masks = {n: Image.new("L", (self.W, self.H), 0) for n in ("low", "mid", "high", "fine")}
        self.groove = Image.new("L", (self.W, self.H), 0)
        self.D = {n: ImageDraw.Draw(im) for n, im in self.masks.items()}
        self.Dg = ImageDraw.Draw(self.groove)

    @property
    def k(self) -> float:
        return self.H / self.W  # 高度单位 → fx 的换算

    def ix(self, cx: float, u: float) -> float:
        return cx + u * self.k

    def _xy(self, fx: float, fy: float):
        return (fx * self.W, (1.0 - fy) * self.H)

    def _iso(self, cx: float, cy: float, pts):
        k = self.k
        return [(cx + u * k, cy + v) for u, v in pts]

    # ---- 基本绘制 ----
    def poly(self, layer: str, pts, val: int = 255):
        d = self.Dg if layer == "groove" else self.D[layer]
        d.polygon([self._xy(x, y) for x, y in pts], fill=val)

    def iso_poly(self, layer: str, cx: float, cy: float, pts, val: int = 255):
        self.poly(layer, self._iso(cx, cy, pts), val)

    def stroke(self, layer: str, pts, thick: float = 0.02, val: int = 255, caps: bool = True, closed: bool = False):
        d = self.D[layer]
        w = max(1, int(round(thick * self.H)))
        pp = [self._xy(x, y) for x, y in pts]
        if closed:
            pp = pp + [pp[0]]
        if len(pp) < 2:
            return
        d.line(pp, fill=val, width=w, joint="curve")
        if caps:
            r = w / 2.0
            for x, y in {pp[0], pp[-1]}:
                d.ellipse([x - r, y - r, x + r, y + r], fill=val)

    def iso_stroke(self, layer: str, cx: float, cy: float, pts, thick: float = 0.02, val: int = 255,
                   caps: bool = True, closed: bool = False):
        self.stroke(layer, self._iso(cx, cy, pts), thick, val, caps, closed)

    def circle(self, layer: str, fx: float, fy: float, r: float, fill: bool = True,
               thick: float | None = None, line_layer: str | None = None):
        x, y = self._xy(fx, fy)
        rr = r * self.H
        if fill:
            self.D[layer].ellipse([x - rr, y - rr, x + rr, y + rr], fill=255)
        else:
            w = max(1, int(round((thick or r * 0.3) * self.H)))
            self.D[line_layer or layer].ellipse([x - rr, y - rr, x + rr, y + rr], outline=255, width=w)

    def arc_math(self, layer: str, cx: float, cy: float, r: float, a0: float, a1: float, thick: float = 0.012):
        """数学角（度，逆时针，0=右，90=上）画圆弧。"""
        x, y = self._xy(cx, cy)
        rr = r * self.H
        w = max(1, int(round(thick * self.H)))
        # PIL 角度顺时针，0=右
        self.D[layer].arc([x - rr, y - rr, x + rr, y + rr], start=-a1, end=-a0, fill=255, width=w)

    def cuts(self, pts, thick: float = 0.016):
        """在凹刻层画阴线（槽）。"""
        self.stroke("fine", pts, thick, 0)  # no-op 占位（保持 API 简单）
        w = max(1, int(round(thick * self.H)))
        pp = [self._xy(x, y) for x, y in pts]
        if len(pp) < 2:
            return
        self.Dg.line(pp, fill=255, width=w, joint="curve")
        r = w / 2.0
        for x, y in {pp[0], pp[-1]}:
            self.Dg.ellipse([x - r, y - r, x + r, y + r], fill=255)

    def iso_cuts(self, cx: float, cy: float, pts, thick: float = 0.016):
        self.cuts(self._iso(cx, cy, pts), thick)

    # ---- 通用纹样 ----
    def scallops(self, layer: str = "mid", base: float = 0.17, rows: int = 3, r: float = 0.05,
                 spacing: float = 0.058, thick: float = 0.012, x0: float = -0.08, x1: float = 1.08):
        """层叠半圆鳞纹（海水纹）。"""
        for row in range(rows):
            fy = base - row * r * 0.44
            off = (row % 2) * spacing * 0.5
            fx = x0 - off
            while fx < x1 + spacing:
                x, y = self._xy(fx, fy)
                rr = r * self.H
                w = max(1, int(round(thick * self.H)))
                for kk in (1.0, 0.62):
                    rk = rr * kk
                    self.D[layer].arc([x - rk, y - rk, x + rk, y + rk], 180, 360, fill=255, width=w)
                fx += spacing

    def flow(self, layer: str, y: float, amp: float = 0.02, freq: float = 1.4, phase: float = 0.0,
             thick: float = 0.02, x0: float = -0.03, x1: float = 1.03):
        pts = [(x, y + amp * math.sin(freq * 2 * math.pi * x + phase)) for x in frange(x0, x1, 110)]
        self.stroke(layer, pts, thick)

    def swells(self, layer: str = "low", ys=(0.12, 0.22, 0.32), amps=(0.03, 0.04, 0.035), freqs=(0.9, 1.3, 1.1),
               thick=0.07, phases=(0.0, 1.4, 2.6)):
        for y, a, f, ph in zip(ys, amps, freqs, phases):
            pts = [(x, y + a * math.sin(f * 2 * math.pi * x + ph)) for x in frange(-0.05, 1.05, 90)]
            self.stroke(layer, pts, thick)


# ---------------------------------------------------------------------------
# 复用主题图案
# ---------------------------------------------------------------------------
def draw_clouds(p: Panel, items, layer: str = "low"):
    for cx, cy, s, flip in items:
        f = -1 if flip else 1
        # 如意云：三团卷云 + 拖尾
        p.iso_stroke(layer, cx, cy, [(-0.26 * s * f, 0.0), (-0.10 * s * f, 0.035 * s), (0.10 * s * f, -0.02 * s), (0.30 * s * f, 0.015 * s)], 0.05 * s)
        for u, v, r in ((-0.10, 0.05, 0.045), (0.0, 0.075, 0.055), (0.11, 0.045, 0.043)):
            p.circle(layer, p.ix(cx, u * s * f), cy + v * s, r * s)
        p.iso_stroke("mid", cx, cy, [(-0.05 * s * f, 0.055 * s), (-0.01 * s * f, 0.02 * s), (0.04 * s * f, 0.045 * s)], 0.02 * s)


def draw_birds(p: Panel, items, layer: str = "fine"):
    for cx, cy, s in items:
        p.iso_stroke(layer, cx, cy, [(-0.05 * s, 0.02 * s), (0.0, -0.005 * s), (0.005 * s, 0.012 * s), (0.02 * s, 0.0), (0.055 * s, 0.025 * s)], 0.012 * s)


def draw_dugout(p: Panel, cx: float, cy: float, s: float = 1.0, figures: int = 4):
    hull = [(-0.66, 0.13), (-0.52, 0.03), (-0.26, -0.04), (0.20, -0.04), (0.50, 0.03), (0.68, 0.15),
            (0.54, 0.07), (0.24, 0.02), (-0.22, 0.02), (-0.48, 0.06)]
    p.iso_poly("high", cx, cy, [(u * s, v * s) for u, v in hull])
    p.iso_cuts(cx, cy, [(-0.50 * s, 0.08 * s), (-0.22 * s, 0.048 * s), (0.22 * s, 0.048 * s), (0.52 * s, 0.10 * s)], 0.028 * s)
    xs = np.linspace(-0.38, 0.34, figures)
    for i, u in enumerate(xs):
        u = float(u)
        # 躯干
        p.iso_stroke("high", cx, cy, [(u * s, 0.055 * s), ((u + 0.025) * s, 0.155 * s)], 0.062 * s)
        # 头与羽冠
        hx = cx + (u + 0.035) * s * p.k
        p.circle("high", hx, cy + 0.19 * s, 0.030 * s)
        p.iso_stroke("fine", cx, cy, [((u + 0.05) * s, 0.205 * s), ((u + 0.10) * s, 0.27 * s), ((u + 0.16) * s, 0.285 * s)], 0.017 * s)
        # 桨
        ang = 0.55 if i % 2 == 0 else 0.42
        tipu = (u - 0.15 * math.cos(ang)) * s
        tipv = (0.15 - 0.21 * math.sin(ang)) * s
        p.iso_stroke("mid", cx, cy, [(u * s, 0.14 * s), (tipu, tipv)], 0.024 * s)
        p.iso_stroke("mid", cx, cy, [(tipu, tipv), (tipu - 0.035 * s, tipv - 0.055 * s)], 0.055 * s)


def batten_sail(p: Panel, cx: float, cy: float, mx: float, top: float, w: float, h: float, side: float, s: float):
    pts = [(mx, top), (mx + side * w, top - 0.06), (mx + side * w * 0.94, top - h), (mx + side * 0.05, top - h * 0.93)]
    p.iso_poly("mid", cx, cy, [(u * s, v * s) for u, v in pts])
    n = 6
    for i in range(1, n):
        t = i / n
        a = (mx + side * 0.03 * (1 - i / np.sqrt((i / n) + 1e-9) * 0 + 0), top - h * 0.92 * t)
        b = (mx + side * w * (0.97 - 0.03 * t), top - 0.055 + (0.055 - h) * t)
        p.iso_cuts(cx, cy, [(a[0] * s, a[1] * s), (b[0] * s, b[1] * s)], 0.016 * s)
    p.iso_stroke("fine", cx, cy, [(u * s, v * s) for u, v in pts], 0.015 * s, caps=False, closed=True)


def draw_junk(p: Panel, cx: float, cy: float, s: float = 1.0, flagship: bool = False, flip: float = 1.0):
    hull = [(-0.62, 0.20), (-0.50, 0.07), (-0.30, 0.00), (0.22, 0.00), (0.48, 0.06), (0.70, 0.24),
            (0.58, 0.08), (0.30, -0.05), (-0.05, -0.07), (-0.38, -0.05), (-0.56, 0.05)]
    p.iso_poly("high", cx, cy, [(u * s * flip, v * s) for u, v in hull])
    # 尾楼与舷窗
    p.iso_poly("mid", cx, cy, [(-0.44 * s * flip, 0.11 * s), (-0.05 * s * flip, 0.11 * s), (-0.05 * s * flip, 0.21 * s), (-0.44 * s * flip, 0.21 * s)])
    for i in range(5):
        u = (-0.40 + i * 0.07) * flip
        p.iso_cuts(cx, cy, [(u * s, 0.135 * s), (u * s, 0.185 * s)], 0.030 * s)
    # 船板线
    for i in range(2):
        pts = [(-0.52 * flip, 0.06 - 0.028 * i), (-0.10 * flip, 0.005 - 0.032 * i), (0.30 * flip, 0.01 - 0.026 * i), (0.58 * flip, 0.13 - 0.032 * i)]
        p.iso_cuts(cx, cy, [(u * s, v * s) for u, v in pts], 0.016 * s)
    if flagship:
        xs = [(-0.36, 0.50), (-0.14, 0.60), (0.10, 0.65), (0.30, 0.58), (0.47, 0.43)]
        widths = [0.20, 0.24, 0.25, 0.22, 0.16]
    else:
        xs = [(-0.30, 0.52), (0.01, 0.60), (0.30, 0.49)]
        widths = [0.24, 0.25, 0.21]
    for i, ((mx, mh), bw) in enumerate(zip(xs, widths)):
        if i > 0:
            batten_sail(p, cx, cy, mx * flip, mh, bw, mh - 0.27, side=flip, s=s)
        p.iso_stroke("mid", cx, cy, [(mx * flip * s, 0.05 * s), (mx * flip * s, mh * s)], 0.032 * s)
        p.iso_poly("high", cx, cy, [(mx * flip * s, mh * s), ((mx + 0.10) * flip * s, (mh - 0.03) * s), (mx * flip * s, (mh - 0.075) * s)])
    # 船首斜桅与龙首
    p.iso_stroke("mid", cx, cy, [(0.56 * flip * s, 0.15 * s), (0.86 * flip * s, 0.30 * s)], 0.026 * s)
    # 船身吃水波
    p.iso_stroke("fine", cx, cy, [(-0.70 * flip * s, 0.01 * s), (-0.25 * flip * s, -0.085 * s), (0.25 * flip * s, -0.085 * s), (0.72 * flip * s, 0.02 * s)], 0.026 * s)


def draw_compass(p: Panel, cx: float, cy: float, r: float):
    p.circle("mid", cx, cy, r, fill=False, thick=0.022)
    p.circle("fine", cx, cy, r * 0.84, fill=False, thick=0.008)
    p.circle("fine", cx, cy, r * 0.56, fill=False, thick=0.006)
    for i in range(32):
        a = i * math.pi / 16
        long = i % 4 == 0
        r0 = r * 0.84
        r1 = r * (1.0 if long else 0.93 if i % 2 == 0 else 0.88)
        p.iso_stroke("fine", cx, cy, [(math.cos(a) * r0, math.sin(a) * r0), (math.cos(a) * r1, math.sin(a) * r1)], 0.013 if long else 0.007)
    for i in range(8):
        a = i * math.pi / 4
        L = r * (0.80 if i % 2 == 0 else 0.48)
        half = math.pi / 18 if i % 2 == 0 else math.pi / 22
        wbase = r * 0.17
        p.iso_poly("high", cx, cy, [(0.0, 0.0), (math.cos(a - half) * wbase, math.sin(a - half) * wbase),
                                   (math.cos(a) * L, math.sin(a) * L), (math.cos(a + half) * wbase, math.sin(a + half) * wbase)])
    # 方向刻度
    for k, (du, dv) in enumerate([(0, 1.12), (1.12, 0), (0, -1.12), (-1.12, 0)]):
        p.circle("high", p.ix(cx, du * r), cy + dv * r, 0.022)


def draw_pagoda(p: Panel, cx: float, cy: float, s: float = 1.0, tiers: int = 3):
    for t in range(tiers):
        w = (0.27 - 0.045 * t) * s
        y0 = t * 0.235 * s
        h = 0.185 * s
        p.iso_poly("high", cx, cy, [(-w, y0), (-w * 0.90, y0 + h), (w * 0.90, y0 + h), (w, y0)])
        eave = [(-w * 1.42, y0 + h + 0.035 * s), (-w * 0.85, y0 + h - 0.012 * s), (0, y0 + h + 0.010 * s),
                (w * 0.85, y0 + h - 0.012 * s), (w * 1.42, y0 + h + 0.035 * s)]
        p.iso_stroke("mid", cx, cy, eave, 0.038 * s)
        # 门洞/窗
        p.iso_poly("groove", cx, cy, [(-0.04 * s, y0), (-0.04 * s, y0 + 0.095 * s), (0.04 * s, y0 + 0.095 * s), (0.04 * s, y0)])
        p.iso_cuts(cx, cy, [(-w * 0.76, y0 + h * 0.55), (w * 0.76, y0 + h * 0.55)], 0.012 * s)
    top = tiers * 0.235 * s
    p.iso_stroke("mid", cx, cy, [(0, top), (0, top + 0.15 * s)], 0.028 * s)
    p.circle("mid", p.ix(cx, 0), cy + top + 0.16 * s, 0.032 * s)


def draw_bridge(p: Panel, cx: float, cy: float, s: float = 1.0, layer: str = "mid"):
    """拱桥/栈桥轮廓。"""
    pts = [(-0.42 * s, 0), (-0.30 * s, 0.09 * s), (-0.12 * s, 0.14 * s), (0.12 * s, 0.14 * s), (0.30 * s, 0.09 * s), (0.42 * s, 0)]
    p.iso_stroke(layer, cx, cy, pts, 0.04 * s)
    p.iso_stroke(layer, cx, cy, [(-0.40 * s, 0.055 * s), (-0.28 * s, 0.125 * s), (-0.10 * s, 0.165 * s), (0.10 * s, 0.165 * s), (0.28 * s, 0.125 * s), (0.40 * s, 0.055 * s)], 0.022 * s)
    for u in (-0.3, -0.15, 0.0, 0.15, 0.3):
        p.iso_stroke("fine", cx, cy, [(u * s, 0.09 * s + 0.05 * s * (1 - abs(u) / 0.42)), (u * s, 0.19 * s)], 0.012 * s)


def draw_meiping(p: Panel, cx: float, cy: float, s: float = 1.0):
    right = [(0.055, 1.02), (0.10, 0.99), (0.085, 0.93), (0.13, 0.84), (0.24, 0.70), (0.27, 0.58), (0.25, 0.44), (0.16, 0.28), (0.11, 0.1), (0.11, 0.0)]
    left = [(-u, v) for u, v in reversed(right)]
    p.iso_poly("high", cx, cy, [(u * s, v * s) for u, v in right + left])
    # 肩部弦纹与缠枝刻线
    for v in (0.86, 0.80, 0.62, 0.52, 0.16):
        w = 0.115 if v > 0.8 else 0.235 if v > 0.45 else 0.13
        p.iso_cuts(cx, cy, [(-w * s, v * s), (w * s, v * s)], 0.022 * s)
    # 凤纹/云纹
    for i, (u, v, r) in enumerate([(-0.07, 0.66, 0.065), (0.07, 0.60, 0.07), (-0.05, 0.42, 0.07), (0.07, 0.35, 0.06), (0.0, 0.70, 0.05)]):
        p.iso_stroke("fine", cx, cy, [(u * s, v * s), ((u + r) * s, (v + r * 0.8) * s), ((u + r * 0.4) * s, (v + r * 1.5) * s), ((u - r * 0.5) * s, (v + r * 1.1) * s)], 0.02 * s)


def draw_fou(p: Panel, cx: float, cy: float, s: float = 1.0):
    # 器身（鼓腹、外撇圈足）+ 圆盖 + 立环钮
    body = [(-0.20, 0.68), (-0.29, 0.60), (-0.33, 0.44), (-0.29, 0.28), (-0.20, 0.16), (-0.22, 0.06), (-0.17, 0.0),
            (0.17, 0.0), (0.22, 0.06), (0.20, 0.16), (0.29, 0.28), (0.33, 0.44), (0.29, 0.60), (0.20, 0.68)]
    p.iso_poly("high", cx, cy, [(u * s, v * s) for u, v in body])
    # 盖
    lid = [(-0.23, 0.68), (-0.19, 0.76), (-0.09, 0.80), (0.0, 0.81), (0.09, 0.80), (0.19, 0.76), (0.23, 0.68)]
    p.iso_stroke("high", cx, cy, [(u * s, v * s) for u, v in lid], 0.055 * s)
    p.iso_stroke("mid", cx, cy, [(0, 0.81 * s), (0, 0.88 * s)], 0.04 * s)
    p.circle("mid", p.ix(cx, 0), cy + 0.90 * s, 0.05 * s, fill=False, thick=0.045 * s)
    p.circle("mid", p.ix(cx, 0), cy + 0.90 * s, 0.035 * s)
    # 铺首衔耳（左右）
    for f in (-1, 1):
        p.iso_stroke("mid", cx, cy, [(f * 0.30 * s, 0.52 * s), (f * 0.38 * s, 0.50 * s)], 0.07 * s)
        p.circle("mid", p.ix(cx, f * 0.41 * s), cy + 0.44 * s, 0.055 * s, fill=False, thick=0.03 * s)
    # 纹饰带：弦纹 + 羽人划船纹（小）
    for v in (0.60, 0.56, 0.30, 0.26, 0.14):
        w = 0.27 if v > 0.5 else 0.30 if v > 0.2 else 0.20
        p.iso_cuts(cx, cy, [(-w * s, v * s), (w * s, v * s)], 0.02 * s)
    for k in range(4):
        u0 = -0.24 + k * 0.13
        p.iso_stroke("fine", cx, cy, [(u0 * s, 0.40 * s), ((u0 + 0.10) * s, 0.40 * s)], 0.035 * s)
        for j in range(3):
            p.iso_stroke("fine", cx, cy, [((u0 + 0.02 + j * 0.028) * s, 0.405 * s), ((u0 + 0.028 + j * 0.028) * s, 0.46 * s)], 0.018 * s)


def draw_basket(p: Panel, cx: float, cy: float, s: float = 1.0):
    # 提梁
    p.circle("mid", cx, p.ix(cx, 0), 0.0, fill=False)  # 占位
    pts = []
    for a in np.linspace(0.0, math.pi, 26):
        pts.append((math.cos(a) * 0.27 * s, 0.52 * s + math.sin(a) * 0.36 * s))
    p.iso_stroke("high", cx, cy, pts, 0.055 * s, caps=False)
    # 篮身（上宽下窄、弧形底）
    body = [(-0.34, 0.52), (-0.36, 0.36), (-0.30, 0.16), (-0.18, 0.03), (0.0, 0.0), (0.18, 0.03), (0.30, 0.16), (0.36, 0.36), (0.34, 0.52)]
    p.iso_poly("high", cx, cy, [(u * s, v * s) for u, v in body])
    # 镂空网格（凹刻）
    for i in range(7):
        u = -0.30 + i * 0.10
        p.iso_cuts(cx, cy, [(u * s, 0.50 * s), ((u * 0.9) * s, 0.07 * s)], 0.022 * s)
    for v in (0.46, 0.39, 0.32, 0.25, 0.18, 0.11):
        w = 0.33 - (0.52 - v) * 0.15
        p.iso_cuts(cx, cy, [(-w * s, v * s), (w * s, v * s)], 0.022 * s)
    # 篮沿
    rim = [(-0.36, 0.52), (-0.10, 0.555), (0.10, 0.555), (0.36, 0.52)]
    p.iso_stroke("mid", cx, cy, [(u * s, v * s) for u, v in rim], 0.05 * s)
    # 圈足
    p.iso_stroke("mid", cx, cy, [(-0.16 * s, 0.015 * s), (0.16 * s, 0.015 * s)], 0.045 * s)


def draw_crate(p: Panel, cx: float, cy: float, s: float = 1.0):
    for i, (u, v, w, h) in enumerate([(-0.06, 0.12, 0.30, 0.24), (-0.14, 0.0, 0.26, 0.20), (0.16, 0.02, 0.24, 0.22)]):
        p.iso_poly("high", cx, cy, [((u - w / 2) * s, v * s), ((u - w / 2) * s, (v + h) * s), ((u + w / 2) * s, (v + h) * s), ((u + w / 2) * s, v * s)])
        p.iso_cuts(cx, cy, [((u - w / 2) * s, (v + h * 0.5) * s), ((u + w / 2) * s, (v + h * 0.5) * s)], 0.016 * s)
        p.iso_cuts(cx, cy, [(((u - w / 2) + (w / 2) * 0.0) * s, (v + h * 0.5) * s), ((u) * s, (v + h * 0.5) * s)], 0.014 * s)


def draw_skyline(p: Panel, x0: float, x1: float, base: float, peak: float, n: int, seed: int, layer: str = "low", windows: bool = True):
    rng = random.Random(seed)
    xs = np.linspace(x0, x1, n)
    for i in range(n - 1):
        xa, xb = xs[i], xs[i + 1]
        gap = (xb - xa) * 0.12
        h = peak * (0.35 + 0.65 * rng.random()) * (0.7 + 0.3 * math.sin((i + 0.5) / n * math.pi))
        w = max(0.012, (xb - xa) * 0.95 - gap)
        p.poly(layer, [(xa + gap, base), (xa + gap, base + h), (xa + gap + w, base + h), (xa + gap + w, base)])
        if windows and h > 0.06:
            p.poly("fine", [(xa + gap + w * 0.18, base + h * 0.12), (xa + gap + w * 0.18, base + h * 0.88),
                            (xa + gap + w * 0.30, base + h * 0.88), (xa + gap + w * 0.30, base + h * 0.12)])
            p.poly("fine", [(xa + gap + w * 0.55, base + h * 0.12), (xa + gap + w * 0.55, base + h * 0.88),
                            (xa + gap + w * 0.67, base + h * 0.88), (xa + gap + w * 0.67, base + h * 0.12)])


def draw_gantry(p: Panel, cx: float, cy: float, s: float = 1.0, flip: float = 1.0, drop: float = 0.0):
    def U(u):
        return u * flip

    # 门腿与横梁
    for u in (-0.20, 0.20):
        p.iso_stroke("high", cx, cy, [(U(u) * s, 0.0), (U(u) * s, 0.60 * s)], 0.055 * s)
    p.iso_stroke("high", cx, cy, [(U(-0.31) * s, 0.06 * s), (U(0.31) * s, 0.06 * s)], 0.05 * s)
    p.iso_stroke("high", cx, cy, [(U(-0.24) * s, 0.56 * s), (U(0.24) * s, 0.56 * s)], 0.05 * s)
    # 大梁（前伸后伸）
    p.iso_stroke("high", cx, cy, [(U(-0.74) * s, 0.62 * s), (U(0.46) * s, 0.62 * s)], 0.055 * s)
    # 人字塔架
    p.iso_stroke("high", cx, cy, [(U(-0.22) * s, 0.60 * s), (U(0.0) * s, 0.98 * s), (U(0.22) * s, 0.60 * s)], 0.045 * s)
    # 拉索
    p.iso_stroke("fine", cx, cy, [(U(0) * s, 0.98 * s), (U(-0.70) * s, 0.64 * s)], 0.018 * s)
    p.iso_stroke("fine", cx, cy, [(U(0) * s, 0.98 * s), (U(0.44) * s, 0.64 * s)], 0.018 * s)
    p.iso_stroke("fine", cx, cy, [(U(0) * s, 0.98 * s), (U(0) * s, 0.63 * s)], 0.020 * s)
    # 门腿斜撑
    for v0 in (0.10, 0.26, 0.42):
        p.iso_stroke("fine", cx, cy, [(U(-0.20) * s, v0 * s), (U(0.20) * s, (v0 + 0.13) * s)], 0.018 * s)
        p.iso_stroke("fine", cx, cy, [(U(-0.20) * s, (v0 + 0.13) * s), (U(0.20) * s, v0 * s)], 0.018 * s)
    # 小车、吊绳与吊具
    tx = -0.34 * flip
    p.iso_poly("high", cx, cy, [((tx - 0.06) * s, 0.62 * s), ((tx + 0.06) * s, 0.62 * s), ((tx + 0.05) * s, 0.665 * s), ((tx - 0.05) * s, 0.665 * s)])
    for dx in (-0.05, 0.05):
        p.iso_stroke("fine", cx, cy, [((tx + dx) * s, 0.62 * s), ((tx + dx) * s, (0.43 - drop) * s)], 0.014 * s)
    p.iso_poly("high", cx, cy, [((tx - 0.09) * s, (0.43 - drop) * s), ((tx + 0.09) * s, (0.43 - drop) * s), ((tx + 0.09) * s, (0.36 - drop) * s), ((tx - 0.09) * s, (0.36 - drop) * s)])
    for k in range(3):
        p.iso_cuts(cx, cy, [((tx - 0.07 + k * 0.05) * s, (0.42 - drop) * s), ((tx - 0.07 + k * 0.05) * s, (0.37 - drop) * s)], 0.012 * s)


def draw_container_stack(p: Panel, cx: float, cy: float, s: float = 1.0, cols: int = 5, rows: int = 3, cw: float = 0.11, ch: float = 0.085):
    for r in range(rows):
        for c in range(cols - (r % 2)):
            u0 = (-cols * cw / 2.0) + c * cw + (cw * 0.5 if r % 2 else 0.0)
            v0 = r * ch
            p.iso_poly("high", cx, cy, [(u0 * s, v0 * s), ((u0 + cw * 0.92) * s, v0 * s), ((u0 + cw * 0.92) * s, (v0 + ch * 0.86) * s), (u0 * s, (v0 + ch * 0.86) * s)])
            for k in range(1, 4):
                u = u0 + cw * 0.92 * k / 4
                p.iso_cuts(cx, cy, [(u * s, (v0 + 0.01) * s), (u * s, (v0 + ch * 0.84 - 0.008) * s)], 0.009 * s)


def draw_container_ship(p: Panel, cx: float, cy: float, s: float = 1.0, flip: float = 1.0):
    hull = [(-0.58, 0.06), (-0.50, 0.0), (0.32, 0.0), (0.60, 0.10), (0.52, 0.14), (-0.45, 0.14)]
    p.iso_poly("high", cx, cy, [(u * s * flip, v * s) for u, v in hull])
    # 船艏楼 + 烟囱
    p.iso_poly("high", cx, cy, [(-0.40 * s * flip, 0.14 * s), (-0.16 * s * flip, 0.14 * s), (-0.16 * s * flip, 0.33 * s), (-0.40 * s * flip, 0.33 * s)])
    p.iso_poly("mid", cx, cy, [(-0.30 * s * flip, 0.33 * s), (-0.24 * s * flip, 0.33 * s), (-0.24 * s * flip, 0.43 * s), (-0.30 * s * flip, 0.43 * s)])
    for k in range(4):
        v = 0.18 + k * 0.035
        p.iso_cuts(cx, cy, [(-0.38 * s * flip, v * s), (-0.18 * s * flip, v * s)], 0.014 * s)
    # 集装箱堆
    for i in range(5):
        for j in range(2 + (i % 2)):
            u0 = (-0.10 + i * 0.115) * flip
            v0 = 0.14 + j * 0.088
            p.iso_poly("mid", cx, cy, [(u0 * s, v0 * s), ((u0 + 0.10 * flip) * s, v0 * s), ((u0 + 0.10 * flip) * s, (v0 + 0.08) * s), (u0 * s, (v0 + 0.08) * s)])
            p.iso_cuts(cx, cy, [(u0 * s + 0.015 * flip * s, (v0 + 0.01) * s), (u0 * s + 0.015 * flip * s, (v0 + 0.07) * s)], 0.008 * s)
    p.iso_stroke("fine", cx, cy, [(-0.60 * flip * s, 0.02 * s), (-0.20 * flip * s, -0.05 * s), (0.25 * flip * s, -0.05 * s), (0.62 * flip * s, 0.03 * s)], 0.024 * s)


def draw_pagoda_cluster(p: Panel, items):
    for cx, cy, s, tiers in items:
        draw_pagoda(p, cx, cy, s, tiers)


# ---------------------------------------------------------------------------
# 各篇章画面
# ---------------------------------------------------------------------------
def wall_z1():
    """序厅：先民泛舟、独木舟、羽人竞渡、青铜缶。"""
    p = Panel(2048, 1024)
    # 远岸与山影
    p.poly("low", [(-0.02, 0.42), (0.05, 0.56), (0.13, 0.48), (0.22, 0.60), (0.30, 0.46), (0.38, 0.40), (0.38, 0.10), (-0.02, 0.10)])
    p.poly("low", [(0.62, 0.36), (0.70, 0.50), (0.80, 0.44), (0.90, 0.55), (1.02, 0.42), (1.02, 0.10), (0.62, 0.10)])
    # 太阳
    p.circle("low", 0.10, 0.70, 0.095)
    for i in range(12):
        a = i * math.pi / 6
        p.iso_stroke("low", 0.10, 0.70, [(math.cos(a) * 0.12, math.sin(a) * 0.12), (math.cos(a) * 0.155, math.sin(a) * 0.155)], 0.02)
    # 云
    draw_clouds(p, [(0.20, 0.76, 0.85, 0), (0.82, 0.78, 0.75, 1), (0.92, 0.62, 0.55, 0)], "low")
    draw_birds(p, [(0.30, 0.66, 1.0), (0.36, 0.70, 0.8), (0.42, 0.65, 0.7), (0.70, 0.68, 0.9), (0.76, 0.72, 0.7)])
    # 水面起伏
    p.swells("low", ys=(0.30, 0.22, 0.13), amps=(0.028, 0.038, 0.026), freqs=(0.9, 1.2, 1.5), thick=0.06)
    # 主景：独木舟（左中）
    draw_dugout(p, 0.34, 0.30, 0.95, figures=4)
    # 右侧：青铜缶
    draw_fou(p, 0.80, 0.27, 0.62)
    # 海水鳞纹与流线
    p.scallops("mid", base=0.20, rows=3, r=0.050, spacing=0.056, thick=0.011)
    p.scallops("fine", base=0.145, rows=1, r=0.038, spacing=0.044, thick=0.007)
    p.flow("fine", 0.235, 0.018, 1.5, 0.6, 0.012)
    p.flow("fine", 0.105, 0.013, 2.0, 1.4, 0.010)
    p.flow("mid", 0.345, 0.015, 1.1, 2.0, 0.020)
    # 芦苇水草（左下）
    for i in range(9):
        u = 0.02 + i * 0.018
        h = 0.14 + 0.05 * math.sin(i * 1.7)
        p.stroke("fine", [(u, 0.10), (u + 0.012, 0.10 + h)], 0.011)
    return p


def wall_z2():
    """第一篇章：明州港、帆船、罗盘、瓷器贸易。"""
    p = Panel(2048, 1024)
    # 远山
    p.poly("low", [(0.0, 0.34), (0.08, 0.46), (0.18, 0.40), (0.28, 0.50), (0.40, 0.40), (0.50, 0.44), (0.50, 0.1), (0.0, 0.1)])
    # 城楼与塔（左侧港口）
    draw_pagoda(p, 0.11, 0.25, 0.78, tiers=3)
    draw_pagoda(p, 0.24, 0.24, 0.62, tiers=2)
    draw_pagoda(p, 0.335, 0.22, 0.50, tiers=2)
    # 城门台基与城墙
    p.poly("mid", [(0.02, 0.24), (0.02, 0.33), (0.42, 0.33), (0.42, 0.24)])
    for i in range(11):
        x = 0.03 + i * 0.036
        p.poly("high", [(x, 0.33), (x, 0.355), (x + 0.020, 0.355), (x + 0.020, 0.33)])
    for i in range(3):
        x = 0.15 + i * 0.075
        p.iso_poly("groove", x, 0.24, [(-0.022, 0), (-0.022, 0.055), (0, 0.072), (0.022, 0.055), (0.022, 0)])
    # 码头栈桥
    p.poly("mid", [(0.40, 0.24), (0.72, 0.24), (0.72, 0.285), (0.40, 0.285)])
    for i in range(7):
        x = 0.43 + i * 0.042
        p.stroke("fine", [(x, 0.24), (x, 0.13)], 0.018)
    # 商船（中左与中右）
    draw_junk(p, 0.52, 0.265, 0.86)
    draw_junk(p, 0.72, 0.33, 0.58, flip=-1)
    draw_junk(p, 0.61, 0.44, 0.38, flip=1)
    # 罗盘（右侧）
    draw_compass(p, 0.895, 0.34, 0.155)
    # 帆影、云
    draw_clouds(p, [(0.30, 0.72, 0.9, 0), (0.66, 0.74, 0.72, 1), (0.57, 0.60, 0.55, 0)], "low")
    p.swells("low", ys=(0.27, 0.19, 0.11), amps=(0.026, 0.036, 0.025), freqs=(1.0, 1.3, 1.6), thick=0.06)
    # 瓷瓶与货物（左下角前景）
    draw_crate(p, 0.06, 0.10, 0.8)
    draw_meiping(p, 0.30, 0.09, 0.42)
    # 海水纹
    p.scallops("mid", base=0.19, rows=3, r=0.050, spacing=0.056, thick=0.011)
    p.scallops("fine", base=0.14, rows=1, r=0.038, spacing=0.044, thick=0.007)
    p.flow("fine", 0.225, 0.018, 1.4, 0.5, 0.012)
    p.flow("fine", 0.095, 0.013, 2.0, 0.8, 0.010)
    # 帆船尾迹
    p.flow("mid", 0.30, 0.012, 1.8, 2.2, 0.018, 0.42, 0.9)
    return p


def wall_z3():
    """第二篇章：郑和宝船、远洋船队、云气与航路。"""
    p = Panel(2048, 1024)
    # 远处岛影与云
    p.poly("low", [(0.72, 0.28), (0.80, 0.38), (0.88, 0.34), (0.96, 0.42), (1.02, 0.36), (1.02, 0.10), (0.72, 0.10)])
    draw_clouds(p, [(0.16, 0.74, 0.95, 0), (0.84, 0.72, 0.85, 1), (0.74, 0.58, 0.55, 0)], "low")
    draw_birds(p, [(0.70, 0.55, 0.9), (0.76, 0.59, 0.7)])
    # 星点（航路）
    for i in range(9):
        p.circle("fine", 0.72 + (i % 3) * 0.05, 0.60 + (i // 3) * 0.045, 0.008)
    # 宝船（主景，略偏左）
    draw_junk(p, 0.37, 0.225, 1.02, flagship=True)
    # 远洋船队
    draw_junk(p, 0.77, 0.31, 0.70, flip=-1)
    draw_junk(p, 0.90, 0.37, 0.44, flip=-1)
    draw_junk(p, 0.68, 0.42, 0.40)
    # 水波
    p.swells("low", ys=(0.27, 0.18, 0.10), amps=(0.030, 0.040, 0.028), freqs=(0.9, 1.25, 1.5), thick=0.065)
    p.scallops("mid", base=0.185, rows=3, r=0.052, spacing=0.058, thick=0.011)
    p.scallops("fine", base=0.135, rows=1, r=0.038, spacing=0.045, thick=0.007)
    p.flow("fine", 0.225, 0.020, 1.3, 0.4, 0.012)
    p.flow("fine", 0.09, 0.014, 2.1, 1.2, 0.010)
    # 海图经纬/风带线（左上）
    for i in range(4):
        y = 0.58 + i * 0.035
        p.stroke("fine", [(0.04, y + 0.012 * math.sin(i)), (0.15, y + 0.02 * math.sin(i + 1)), (0.26, y)], 0.010)
    return p


def wall_z4():
    """第三篇章：外销工艺、象牙提篮、货舱与外销瓷。"""
    p = Panel(2048, 1024)
    # 背景：货栈/云
    p.poly("low", [(0.0, 0.34), (0.05, 0.42), (0.15, 0.38), (0.26, 0.46), (0.38, 0.36), (0.55, 0.40), (0.70, 0.34), (0.70, 0.10), (0.0, 0.10)])
    draw_clouds(p, [(0.18, 0.74, 0.8, 0), (0.72, 0.72, 0.92, 1)], "low")
    # 主景左：象牙提篮（放大、镂空）
    draw_basket(p, 0.24, 0.20, 1.05)
    # 提篮旁的盖/托与雕件座
    p.iso_stroke("mid", 0.24, 0.20 + 0.20, [(-0.42 * 1.05, -0.20 * 1.05), (0.42 * 1.05, -0.20 * 1.05)], 0.035)
    # 中景：梅瓶与茶箱
    draw_meiping(p, 0.51, 0.20, 0.62)
    draw_meiping(p, 0.60, 0.20, 0.48)
    draw_crate(p, 0.46, 0.21, 0.72)
    # 右侧：欧洲式商船（多桅横帆）
    draw_trade_ship(p, 0.79, 0.25, 0.95)
    # 水波
    p.swells("low", ys=(0.24, 0.167, 0.09), amps=(0.024, 0.034, 0.024), freqs=(1.1, 1.4, 1.7), thick=0.06)
    p.scallops("mid", base=0.18, rows=3, r=0.050, spacing=0.056, thick=0.011)
    p.scallops("fine", base=0.132, rows=1, r=0.036, spacing=0.043, thick=0.007)
    p.flow("fine", 0.215, 0.016, 1.5, 1.2, 0.012)
    # 缠枝花边（装饰带）
    for i in range(14):
        u = 0.05 + i * 0.068
        p.arc_math("fine", u, 0.585, 0.024, 0, 360, 0.010)
        p.arc_math("fine", u + 0.034, 0.585, 0.014, 0, 360, 0.008)
    return p


def draw_trade_ship(p: Panel, cx: float, cy: float, s: float = 1.0):
    hull = [(-0.56, 0.18), (-0.42, 0.03), (-0.10, -0.04), (0.30, -0.03), (0.56, 0.10), (0.68, 0.22),
            (0.52, 0.10), (0.16, 0.055), (-0.28, 0.05), (-0.50, 0.10)]
    p.iso_poly("high", cx, cy, [(u * s, v * s) for u, v in hull])
    for i in range(2):
        p.iso_cuts(cx, cy, [(-0.44 * s, (0.10 - i * 0.035) * s), (-0.05 * s, (0.01 - i * 0.04) * s), (0.25 * s, (0.01 - i * 0.04) * s), (0.55 * s, (0.13 - i * 0.035) * s)], 0.016 * s)
    # 尾楼
    p.iso_poly("mid", cx, cy, [(-0.50 * s, 0.19 * s), (-0.28 * s, 0.19 * s), (-0.30 * s, 0.31 * s), (-0.48 * s, 0.31 * s)])
    for i in range(3):
        p.iso_cuts(cx, cy, [(-0.46 * s + i * 0.05 * s, 0.22 * s), (-0.46 * s + i * 0.05 * s, 0.27 * s)], 0.02 * s)
    # 三根桅杆 + 方形横帆
    masts = [(-0.20, 0.78, 0.26, 0.18), (0.06, 0.92, 0.32, 0.24), (0.30, 0.72, 0.24, 0.16)]
    for mx, mh, sw, sh in masts:
        p.iso_stroke("mid", cx, cy, [(mx * s, 0.06 * s), (mx * s, mh * s)], 0.030 * s)
        for row in range(2):
            top = mh - 0.02 - row * sh * 0.95
            quad = [(mx - sw * 0.5, top), (mx + sw * 0.5, top), (mx + sw * 0.46, top - sh * 0.86), (mx - sw * 0.46, top - sh * 0.86)]
            p.iso_poly("mid", cx, cy, [(u * s, v * s) for u, v in quad])
            p.iso_stroke("fine", cx, cy, [(mx - sw * 0.5 * s, top * s), (mx + sw * 0.5 * s, top * s)], 0.022 * s)
            p.iso_cuts(cx, cy, [((mx - sw * 0.42) * s, (top - sh * 0.86) * s), ((mx + sw * 0.42) * s, (top - sh * 0.86) * s)], 0.018 * s)
        p.iso_poly("high", cx, cy, [(mx * s, mh * s), ((mx + 0.09) * s, (mh - 0.025) * s), (mx * s, (mh - 0.065) * s)])
    p.iso_stroke("mid", cx, cy, [(0.57 * s, 0.14 * s), (0.88 * s, 0.30 * s)], 0.030 * s)
    p.iso_stroke("fine", cx, cy, [(0.74 * s, 0.30 * s), (0.60 * s, 0.20 * s)], 0.014 * s)
    p.iso_stroke("fine", cx, cy, [(-0.66 * s, 0.01 * s), (-0.2 * s, -0.075 * s), (0.28 * s, -0.07 * s), (0.68 * s, 0.02 * s)], 0.024 * s)


def wall_z5():
    """终章：现代港区、集装箱船、岸桥与skyline。"""
    p = Panel(2048, 1024)
    # 天空云带与远岸城市
    draw_skyline(p, 0.02, 0.62, 0.22, 0.24, 12, 5, "low", windows=False)
    p.swells("low", ys=(0.27, 0.19, 0.11), amps=(0.020, 0.030, 0.022), freqs=(1.1, 1.4, 1.7), thick=0.055)
    # 港口岸线（右半）
    p.poly("mid", [(0.44, 0.20), (0.44, 0.30), (1.02, 0.30), (1.02, 0.20)])
    p.poly("low", [(0.02, 0.16), (0.02, 0.235), (0.46, 0.235), (0.46, 0.16)])
    # 集装箱船（左侧靠泊）
    draw_container_ship(p, 0.255, 0.215, 0.92, flip=1.0)
    # 岸桥（右侧两组）
    draw_gantry(p, 0.60, 0.29, 0.86, flip=-1.0, drop=0.10)
    draw_gantry(p, 0.80, 0.29, 0.86, flip=-1.0, drop=0.20)
    draw_gantry(p, 0.95, 0.29, 0.70, flip=-1.0, drop=0.0)
    # 集装箱堆场（右下）
    draw_container_stack(p, 0.50, 0.285, 1.0, cols=5, rows=4, cw=0.105, ch=0.088)
    draw_container_stack(p, 0.74, 0.285, 1.0, cols=6, rows=3, cw=0.105, ch=0.088)
    draw_container_stack(p, 0.92, 0.285, 0.9, cols=3, rows=2, cw=0.095, ch=0.080)
    # 岸线吊机小剪影 + 浪
    p.scallops("mid", base=0.175, rows=2, r=0.046, spacing=0.054, thick=0.010)
    p.scallops("fine", base=0.128, rows=1, r=0.034, spacing=0.041, thick=0.007)
    p.flow("fine", 0.215, 0.016, 1.6, 0.7, 0.012, -0.02, 0.46)
    p.flow("fine", 0.10, 0.012, 2.2, 1.3, 0.010, -0.02, 0.46)
    # 数字化的港口数据弧线（主题：智慧港口）
    for i in range(4):
        y0 = 0.60 + i * 0.065
        pts = [(x, y0 + 0.025 * math.sin(x * 9.0 + i * 1.2)) for x in frange(0.04, 0.32, 30)]
        p.stroke("low", pts, 0.035)
    return p


def wall_feat():
    """入口主墙：古船与岸桥并置的“港通天下”长卷。"""
    p = Panel(2048, 1024)
    # 远景：左侧古岸城郭、右侧现代天际线
    p.poly("low", [(0.0, 0.36), (0.06, 0.50), (0.14, 0.44), (0.24, 0.56), (0.32, 0.45), (0.42, 0.38), (0.42, 0.12), (0.0, 0.12)])
    draw_skyline(p, 0.58, 1.02, 0.27, 0.27, 12, 21, "low", windows=False)
    draw_clouds(p, [(0.22, 0.74, 0.95, 0), (0.78, 0.74, 0.95, 1)], "low")
    draw_birds(p, [(0.30, 0.66, 0.9), (0.36, 0.69, 0.7)])
    # 左侧：古帆船
    draw_junk(p, 0.175, 0.265, 0.92)
    # 中景：罗盘（古船与岸桥之间的过渡）
    draw_compass(p, 0.475, 0.28, 0.105)
    # 右侧：岸桥 + 集装箱船
    draw_gantry(p, 0.66, 0.255, 0.72, flip=-1.0, drop=0.16)
    draw_gantry(p, 0.81, 0.255, 0.72, flip=-1.0, drop=0.06)
    draw_gantry(p, 0.95, 0.255, 0.62, flip=-1.0, drop=0.20)
    draw_container_ship(p, 0.64, 0.175, 0.62, flip=1.0)
    draw_container_stack(p, 0.92, 0.255, 0.88, cols=4, rows=3, cw=0.100, ch=0.084)
    # 波浪
    p.swells("low", ys=(0.25, 0.175, 0.10), amps=(0.026, 0.035, 0.024), freqs=(1.0, 1.3, 1.6), thick=0.062)
    p.scallops("mid", base=0.185, rows=3, r=0.050, spacing=0.056, thick=0.011)
    p.scallops("fine", base=0.135, rows=1, r=0.036, spacing=0.043, thick=0.007)
    p.flow("fine", 0.22, 0.017, 1.45, 0.5, 0.012)
    p.flow("fine", 0.09, 0.013, 2.0, 1.0, 0.010)
    return p


# ---------------------------------------------------------------------------
# 高度合成 → 底色 + 法线
# ---------------------------------------------------------------------------
def blur_l(im: Image.Image, radius: float) -> np.ndarray:
    return np.asarray(im.filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32) / 255.0


def smoothstep(a: float, b: float, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def compose_panel(name: str, p: Panel, width: int, height: int, seed: int, normal_k: float = 26.0):
    rng = np.random.default_rng(seed)
    H = 0.46 + 0.10 * blur_l(p.masks["low"], 9.0) + 0.13 * blur_l(p.masks["mid"], 4.6) \
        + 0.17 * blur_l(p.masks["high"], 2.2) + 0.085 * blur_l(p.masks["fine"], 0.9) \
        - 0.15 * blur_l(p.groove, 1.5)
    # 下采样至目标尺寸
    Himg = Image.fromarray(H, mode="F").resize((width, height), Image.LANCZOS)
    H = np.asarray(Himg, dtype=np.float32)
    # 归一化到 0.05..0.95
    lo, hi = np.percentile(H, 1.0), np.percentile(H, 99.5)
    H = np.clip((H - lo) / max(hi - lo, 1e-6), 0.0, 1.0) * 0.9 + 0.05
    # 砂岩凿痕微起伏
    micro = gauss_np(rng.normal(0.0, 1.0, (height, width)).astype(np.float32), 0.8)
    micro /= max(float(micro.std()), 1e-6)
    H = H + micro * 0.012

    # 法线（先算，兼顾烘焙明暗）
    gy, gx = np.gradient(H)
    nx = -gx * normal_k
    ny = gy * normal_k
    nz = np.ones_like(nx)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx / ln, ny / ln, nz / ln

    # 中频大起伏用于凹陷/凸起
    Hb = gauss_np(H, 10.0)
    cavity = np.clip((H - Hb) * 7.5, -1.0, 1.0)  # 凹处以负为主
    convex = np.clip((Hb - H) * 7.5, -1.0, 1.0)

    # 低频沙岩色斑
    low = gauss_np(rng.normal(0.0, 1.0, (height // 16, width // 16)).astype(np.float32), 2.2)
    low_img = Image.fromarray(low, mode="F").resize((width, height), Image.BICUBIC)
    low = np.asarray(low_img, dtype=np.float32)
    low = (low - low.min()) / max(low.max() - low.min(), 1e-6) - 0.5

    yy = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]  # 0 顶 → 1 底
    warm_top = (1.0 - yy) ** 1.8

    # 顶光方向烘焙（凹槽下沿受光、上沿落影），让底色本身就有凿刻层次
    L = np.array([0.16, 0.60, 0.78], dtype=np.float32)
    L = L / np.linalg.norm(L)
    ndl = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0.0, 1.0)

    t = np.clip(0.20 + 0.56 * H + 0.32 * cavity + 0.10 * low, 0.0, 1.0)
    col = SAND_DARK[None, None, :] + (SAND_LIGHT - SAND_DARK)[None, None, :] * t[..., None]
    # 凿刻明暗：凸面受光提亮、背光面压暗
    shade = 0.50 + 0.72 * ndl
    col = col * shade[..., None]
    # 近灯槽的墙顶染暖金
    col[..., 0] += 0.055 * warm_top
    col[..., 1] += 0.028 * warm_top
    col[..., 2] += 0.004 * warm_top
    # 砂岩冷灰阴影里带一点青灰，避免整体发红
    col[..., 2] += 0.018 * np.clip(-cavity, 0, 1)
    # 细颗粒
    grain = rng.normal(0.0, 0.010, (height, width)).astype(np.float32)
    col = np.clip(col + grain[..., None], 0.0, 1.0)
    Image.fromarray((col * 255).astype(np.uint8), "RGB").save(OUT / f"wall_{name}_basecolor.jpg", quality=85, subsampling=2)

    nrm = np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=-1)
    nimg = Image.fromarray((np.clip(nrm, 0, 1) * 255).astype(np.uint8), "RGB")
    # Web 轻量：法线降为 1536x768（约 1cm/px），JPEG q88
    nimg = nimg.resize((1536, 768), Image.LANCZOS)
    nimg.save(OUT / f"wall_{name}_normal.jpg", quality=88, subsampling=2)
    return H


def make_wall_panel(name: str, builder, seed: int, normal_k: float = 26.0):
    print(f"[tex] wall_{name} ...", flush=True)
    p = builder()
    H = compose_panel(name, p, 2048, 1024, seed, normal_k)
    print(f"[tex] wall_{name} height range {H.min():.2f}..{H.max():.2f}", flush=True)


# ---------------------------------------------------------------------------
# 木地板
# ---------------------------------------------------------------------------
def make_wood_floor():
    print("[tex] floor_wood ...", flush=True)
    W = H = 1024
    rng = np.random.default_rng(11)
    planks = 12
    ph = H // planks
    xs = np.arange(W, dtype=np.float32)
    ys = np.arange(H, dtype=np.float32)
    grain = np.zeros((H, W), dtype=np.float32)
    seams = np.zeros((H, W), dtype=np.float32)
    tone = np.zeros((H, W), dtype=np.float32)
    for i in range(planks):
        r = float(rng.uniform(-1, 1))
        phase = float(rng.uniform(0, 6.28))
        f1 = float(rng.uniform(0.006, 0.012))
        f2 = float(rng.uniform(0.03, 0.06))
        y0, y1 = i * ph, (i + 1) * ph
        yy = (ys[y0:y1] - y0)[:, None]
        # 年轮/纹理沿 X 拉伸
        row = np.sin(ys[y0:y1, None] * f2 + xs[None, :] * f1 * 0.4 + phase)
        row = row * 0.5 + 0.5 * np.sin(ys[y0:y1, None] * f2 * 2.3 + phase * 1.7)
        row += 0.35 * np.sin(xs[None, :] * 0.02 + ys[y0:y1, None] * 0.09 + r * 3)
        grain[y0:y1] = row
        tone[y0:y1] = r * 0.5
        seams[y0:y1 + 1, :] = 1.0
        # 端缝：每条板 1–2 处错位
        for _ in range(int(rng.integers(1, 3))):
            bx = int(rng.integers(60, W - 60))
            seams[y0:y1, bx:bx + 2] = 1.0
    g = gauss_np(np.abs(grain).astype(np.float32), 0.8)
    g = np.clip(1.0 - g / (np.percentile(g, 99) + 1e-6), 0, 1)  # 深色条纹
    seams_b = gauss_np(seams.astype(np.float32), 0.9)

    # 底色：深胡桃木
    dark = np.array([0.165, 0.105, 0.066], dtype=np.float32)
    mid = np.array([0.33, 0.215, 0.135], dtype=np.float32)
    light = np.array([0.47, 0.325, 0.205], dtype=np.float32)
    v = np.clip(0.45 + tone * 0.28 + g * 0.28, 0, 1)
    col = dark + (mid - dark) * v[..., None]
    hi = np.clip((v - 0.62) / 0.38, 0, 1)[..., None]
    col = col + (light - mid) * hi * 0.6
    col = col * (1.0 - 0.78 * seams_b[..., None])
    col += rng.normal(0, 0.008, (H, W, 1)).astype(np.float32)
    Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8), "RGB").save(OUT / "floor_wood_basecolor.jpg", quality=90, subsampling=1)

    # 法线：板缝下凹 + 木纹微起伏（平铺）
    Hh = 0.5 + 0.10 * (g - 0.5) - 0.45 * seams_b
    gy, gx = np.gradient(Hh)
    k = 20.0
    nx, ny, nz = -gx * k, gy * k, np.ones_like(gx)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    nrm = np.stack([nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5], axis=-1)
    Image.fromarray((np.clip(nrm, 0, 1) * 255).astype(np.uint8), "RGB").save(OUT / "floor_wood_normal.jpg", quality=93, subsampling=1)


# ---------------------------------------------------------------------------
# 星空穹顶
# ---------------------------------------------------------------------------
def make_dome_stars():
    print("[tex] dome_stars ...", flush=True)
    W, H = 2048, 1024
    rng = np.random.default_rng(7)
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]  # 0 顶（穹顶顶点）→ 1 边缘
    # 顶点深蓝 → 边缘略亮的宝蓝
    c_top = np.array([0.010, 0.022, 0.075], dtype=np.float32)
    c_mid = np.array([0.020, 0.055, 0.160], dtype=np.float32)
    c_rim = np.array([0.030, 0.085, 0.220], dtype=np.float32)
    t = (yy ** 1.25)[..., None]  # (H,1,1)
    col = c_top[None, None, :] * (1 - t) + c_mid[None, None, :] * t  # (H,1,3)
    t2 = (np.clip((yy - 0.62) / 0.38, 0, 1) ** 1.5)[..., None]
    col = col * (1 - t2) + c_rim[None, None, :] * t2
    col = np.broadcast_to(col, (H, W, 3)).astype(np.float32).copy()
    # 星云 / 银河带
    xs = np.linspace(0, 1, W, dtype=np.float32)[None, :]
    band = np.exp(-((yy - (0.58 + 0.20 * np.sin(xs * math.pi * 2 - 0.8))) / 0.14) ** 2)
    neb = gauss_np(rng.normal(0, 1, (H // 8, W // 8)).astype(np.float32), 2.5)
    neb = np.asarray(Image.fromarray(neb, mode="F").resize((W, H), Image.BICUBIC), dtype=np.float32)
    neb = (neb - neb.min()) / (neb.max() - neb.min() + 1e-6)
    col = col + (band * (0.25 + 0.75 * neb))[..., None] * np.array([0.06, 0.10, 0.20], dtype=np.float32)
    img = Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8), "RGB")
    d = ImageDraw.Draw(img)
    # 星星：银河带更密
    for _ in range(2600):
        x = rng.integers(0, W)
        y = int(rng.integers(0, H))
        accept = rng.random() < (0.35 + 0.65 * band[y, x])
        if not accept:
            continue
        b = float(rng.random() ** 2.2)
        r = 1 if b < 0.82 else 2 if b < 0.97 else 3
        colv = (int(160 + 95 * b), int(190 + 65 * b), 255)
        if r == 1:
            img.putpixel((x, y), colv)
        else:
            d.ellipse([x - r, y - r, x + r, y + r], fill=colv)
            if b > 0.93:
                d.line([x - 6, y, x + 6, y], fill=(120, 160, 230), width=1)
                d.line([x, y - 6, x, y + 6], fill=(120, 160, 230), width=1)
    # 柔光星点（高斯叠加）
    arr = np.asarray(img).astype(np.float32) / 255.0
    for _ in range(20):
        sx, sy = int(rng.integers(0, W)), int(rng.integers(0, H))
        r = float(rng.uniform(3, 8))
        x0, x1 = max(0, sx - 18), min(W, sx + 19)
        y0, y1 = max(0, sy - 18), min(H, sy + 19)
        gy, gx = np.mgrid[y0:y1, x0:x1]
        g = np.exp(-((gx - sx) ** 2 + (gy - sy) ** 2) / (2 * r * r))
        arr[y0:y1, x0:x1] += g[..., None] * np.array([0.32, 0.52, 0.95], dtype=np.float32) * 0.40
    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8), "RGB")
    img.save(OUT / "dome_stars.jpg", quality=92, subsampling=1)


# ---------------------------------------------------------------------------
# 导览屏 UI
# ---------------------------------------------------------------------------
def font(name: str, size: int):
    return ImageFont.truetype(str(FONT_DIR / name), size)


def make_kiosk_screen():
    print("[tex] kiosk_screen ...", flush=True)
    W, H = 1280, 720
    # 深蓝渐变背景 + 波纹装饰
    y = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    x = np.linspace(0, 1, W, dtype=np.float32)[None, :]
    top = np.array([6, 20, 38], dtype=np.float32)
    bot = np.array([3, 10, 22], dtype=np.float32)
    base = top[None, None, :] * (1 - y[..., None]) + bot[None, None, :] * y[..., None]
    base = np.repeat(base, W, axis=1) if base.shape[1] != W else base
    wave = (np.sin(x * 12 + y * 5) * 0.5 + 0.5) * 0.05 * (y ** 1.5)
    base = base + wave[..., None] * np.array([18, 52, 88], dtype=np.float32) * 0.6
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB")
    d = ImageDraw.Draw(img)
    gold = (214, 174, 104)
    cream = (240, 231, 212)
    faint = (118, 150, 180)

    # 左侧标题区
    d.text((64, 54), "港通天下", font=font("STXINGKA.TTF", 108), fill=(236, 196, 118))
    d.text((68, 178), "中国港口历史陈列", font=font("STZHONGS.TTF", 34), fill=cream)
    d.text((70, 224), "MARITIME CIVILIZATION NARRATIVE GALLERY", font=font("msyh.ttc", 16), fill=faint)
    d.line([(68, 260), (520, 260)], fill=gold, width=2)
    # 主题句
    d.text((68, 284), "从先民泛舟启航，到巨舰驶向深蓝", font=font("STSONG.TTF", 26), fill=(206, 219, 233))
    d.text((68, 324), "一条时间长河，串起港口与海洋的千年记忆", font=font("STSONG.TTF", 22), fill=faint)

    # 左下装饰：罗盘
    cx, cy, r = 150, 540, 86
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=gold, width=3)
    d.ellipse([cx - r + 14, cy - r + 14, cx + r - 14, cy + r - 14], outline=(120, 96, 58), width=2)
    for i in range(16):
        a = i * math.pi / 8
        L = r - 8 if i % 4 == 0 else r - 22 if i % 2 == 0 else r - 30
        d.line([(cx + math.sin(a) * 18, cy - math.cos(a) * 18), (cx + math.sin(a) * L, cy - math.cos(a) * L)],
               fill=gold if i % 2 == 0 else (150, 120, 70), width=3 if i % 4 == 0 else 1)
    d.polygon([(cx, cy - 58), (cx - 11, cy), (cx, cy + 58), (cx + 11, cy)], fill=(196, 158, 92))
    d.polygon([(cx, cy - 58), (cx, cy), (cx + 11, cy), (cx, cy + 58), (cx, cy)], fill=(120, 92, 54))
    d.text((cx - 6, cy - r - 26), "N", fill=gold, font=font("msyhbd.ttc", 18))

    # 右侧时间线
    x0 = 610
    d.line([(x0 + 16, 96), (x0 + 16, 566)], fill=(70, 96, 124), width=3)
    zones = [
        ("序", "序厅", "海起洪荒 · 舟始先民", "远古先民刳木为舟，羽人竞渡"),
        ("壹", "第一篇章", "丝路帆影 · 明州通商", "唐宋明州港，罗盘、金叶子与外销瓷"),
        ("贰", "第二篇章", "巨舰远航 · 海邦万国", "元明郑和船队，扬帆四海"),
        ("叁", "第三篇章", "洋货东来 · 海贸余韵", "清代外销工艺，走向世界"),
        ("终", "终章", "潮向现代 · 港通天下", "集装箱革命与现代大港"),
    ]
    y = 116
    step = 102
    for i, (num, tag, title, sub) in enumerate(zones):
        cyy = y + i * step
        d.ellipse([x0, cyy - 4, x0 + 34, cyy + 30], fill=(16, 40, 66), outline=gold, width=2)
        d.text((x0 + 17, cyy + 13), num, fill=cream, font=font("STSONG.TTF", 19), anchor="mm")
        d.text((x0 + 54, cyy - 10), tag, fill=gold, font=font("msyhbd.ttc", 18))
        d.text((x0 + 54, cyy + 12), title, fill=cream, font=font("STZHONGS.TTF", 28))
        d.text((x0 + 54, cyy + 48), sub, fill=faint, font=font("msyh.ttc", 15))
    # 底部提示条
    d.rectangle([0, 626, W, H], fill=(8, 22, 38))
    d.line([(0, 626), (W, 626)], fill=(64, 92, 120), width=2)
    d.text((64, 652), "W A S D", fill=gold, font=font("msyhbd.ttc", 19))
    d.text((170, 653), "自由漫游", fill=cream, font=font("msyh.ttc", 19))
    d.text((310, 652), "鼠标", fill=gold, font=font("msyhbd.ttc", 19))
    d.text((368, 653), "点击文物查看详情", fill=cream, font=font("msyh.ttc", 19))
    d.text((574, 652), "F", fill=gold, font=font("msyhbd.ttc", 19))
    d.text((602, 653), "拾取旋转", fill=cream, font=font("msyh.ttc", 19))
    d.text((736, 652), "Esc", fill=gold, font=font("msyhbd.ttc", 19))
    d.text((780, 653), "放回展台", fill=cream, font=font("msyh.ttc", 19))
    d.text((W - 64, 666), "港通天下 · 海洋文明叙事展厅", fill=faint, font=font("msyh.ttc", 16), anchor="rm")
    img.save(OUT / "kiosk_screen.png")


# ---------------------------------------------------------------------------
# 各篇章半透明浮空背景面板（RGBA，供 GLB 以 alpha blend + 自发光呈现）
# ---------------------------------------------------------------------------
PANEL_TEXT = {
    "z1": {
        "num": "序", "tag": "序厅", "era": "远古 · 先民时代", "title": "海起洪荒 · 舟始先民",
        "body": "七千年前的浙东水乡，先民刳木为舟、结筏渡海。河姆渡与井头山遗址出土的独木舟与木桨，记录着人类拥抱海洋的最初尝试；青铜缶腹部的羽人划船纹，则是古越人竞渡精神的永恒定格。",
        "keywords": "独木舟 · 羽人竞渡 · 青铜缶",
    },
    "z2": {
        "num": "壹", "tag": "第一篇章", "era": "唐 · 宋", "title": "丝路帆影 · 明州通商",
        "body": "唐宋时期，明州（今宁波）成为海上丝绸之路的重要始发港。罗盘指引航向，金叶子流通海外，越窑、龙泉青瓷与铜镜、黑釉瓷沿东海航路远销东亚、西亚，商舶往来，帆影不绝。",
        "keywords": "海上丝路 · 罗盘 · 金叶子 · 外销瓷",
    },
    "z3": {
        "num": "贰", "tag": "第二篇章", "era": "元 · 明", "title": "巨舰远航 · 海邦万国",
        "body": "元明之际，海上航路通达四海。郑和七下西洋，宝船巨舰云帆高张、昼夜星驰，船队远抵东南亚与印度洋沿岸；浙东舟船与能工巧匠亦随远洋贸易往来流转，留下海邦万国的盛景。",
        "keywords": "郑和宝船 · 远洋航路 · 海邦万国",
    },
    "z4": {
        "num": "叁", "tag": "第三篇章", "era": "清", "title": "洋货东来 · 海贸余韵",
        "body": "清代海禁与开海交替，广州、宁波等口岸海贸持续繁荣。丝绸、瓷器、漆器与象牙雕刻等精巧工艺沿海上航路远销欧美，西方商船亦纷至沓来，东西方物产与文化在港口交汇。",
        "keywords": "外销工艺 · 象牙提篮 · 欧洲商船",
    },
    "z5": {
        "num": "终", "tag": "终章", "era": "1958 — 今", "title": "潮向现代 · 港通天下",
        "body": "1958 年，世界第一台岸边集装箱装卸桥（岸桥）问世，集装箱运输彻底改变了全球航运。从七千年前的一叶木舟，到今日巨轮穿梭的现代化大港，宁波舟山港连接世界，港通天下。",
        "keywords": "集装箱革命 · 岸桥 · 世界级大港",
    },
}


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, fnt, max_w: float) -> list[str]:
    lines, cur = [], ""
    no_head = "，。；：、！？）》”’"
    for ch in text:
        if draw.textlength(cur + ch, font=fnt) <= max_w or (ch in no_head and cur):
            cur += ch
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def _make_panel(key: str, info: dict, W: int = 1536, H: int = 512, S: int = 2) -> Image.Image:
    w, h = W * S, H * S
    # 1) 圆角磨砂玻璃底：深海军蓝渐变 + 左上冷光 / 右下暖光 + 细密斜纹
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :, None]
    top = np.array([20, 44, 82], np.float32)[None, None, :]
    bot = np.array([7, 18, 38], np.float32)[None, None, :]
    rgb = top * (1.0 - yy) + bot * yy + np.zeros((h, w, 1), np.float32)
    g1 = np.exp(-(((xx - 0.16) / 0.42) ** 2 + ((yy - 0.02) / 0.55) ** 2)).astype(np.float32)
    g2 = np.exp(-(((xx - 0.88) / 0.28) ** 2 + ((yy - 1.04) / 0.55) ** 2)).astype(np.float32)
    rgb = rgb + g1 * np.array([70, 104, 150], np.float32) + g2 * np.array([64, 44, 22], np.float32)
    # 轻微玻璃斜纹
    stripe = (np.sin((xx * 1.0 + yy * 0.35) * 140.0) * 0.5 + 0.5) * 5.0
    rgb = rgb + stripe
    alpha = (170.0 * (1.0 - yy[:, :, 0]) + 138.0 * yy[:, :, 0])[:, :, None] * np.ones((1, w, 1), np.float32)
    rgba = np.concatenate([np.clip(rgb, 0, 255), np.clip(alpha, 0, 255)], axis=2)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([18 * S, 14 * S, (W - 18) * S, (H - 14) * S], radius=40 * S, fill=255)
    m = np.asarray(mask, dtype=np.float32)[:, :, None] / 255.0
    rgba = rgba * m
    fill = Image.fromarray(rgba.astype(np.uint8), "RGBA")

    # 2) 外沿柔光 + 细金边
    base = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gm = Image.new("L", (w, h), 0)
    ImageDraw.Draw(gm).rounded_rectangle([18 * S, 14 * S, (W - 18) * S, (H - 14) * S], radius=40 * S, outline=255, width=6 * S)
    gm = gm.filter(ImageFilter.GaussianBlur(12 * S))
    halo = Image.new("RGBA", (w, h), (255, 196, 116, 0))
    halo.putalpha(gm.point(lambda v: int(v * 0.60)))
    base = Image.alpha_composite(base, halo)
    base = Image.alpha_composite(base, fill)
    d = ImageDraw.Draw(base)
    d.rounded_rectangle([18 * S, 14 * S, (W - 18) * S, (H - 14) * S], radius=40 * S, outline=(230, 190, 122, 240), width=int(2.2 * S))
    d.rounded_rectangle([25 * S, 21 * S, (W - 25) * S, (H - 21) * S], radius=34 * S, outline=(230, 190, 122, 56), width=S)

    def P(x, y):
        return (int(x * S), int(y * S))

    gold = (230, 192, 124, 255)
    cream = (244, 235, 219, 255)
    soft = (232, 225, 211, 255)
    faint = (170, 190, 214, 190)

    # 3) 序号徽章 + 标题
    bx, by, br = 120, 104, 46
    d.ellipse([P(bx - br, by - br), P(bx + br, by + br)], fill=(12, 30, 56, 210), outline=(230, 190, 122, 245), width=int(2.4 * S))
    d.ellipse([P(bx - br + 6, by - br + 6), P(bx + br - 6, by + br - 6)], outline=(230, 190, 122, 70), width=S)
    d.text(P(bx, by - 2), info["num"], fill=cream, font=font("STZHONGS.TTF", 44 * S), anchor="mm")
    d.text(P(192, 58), f"{info['tag']}  ·  {info['era']}", fill=gold, font=font("STZHONGS.TTF", 27 * S))
    d.text(P(190, 98), info["title"], fill=cream, font=font("STXINGKA.TTF", 64 * S))
    # 右上角小装饰（菱形 + 短金线）
    d.polygon([P(1446, 86), P(1454, 94), P(1446, 102), P(1438, 94)], fill=(230, 190, 122, 210))
    d.line([P(1376, 94), P(1424, 94)], fill=(230, 190, 122, 120), width=S)
    d.line([P(1468, 94), P(1474, 94)], fill=(230, 190, 122, 120), width=S)

    # 4) 分隔线
    d.line([P(76, 206), P(1460, 206)], fill=(230, 190, 122, 150), width=int(1.6 * S))
    d.line([P(76, 209), P(1460, 209)], fill=(230, 190, 122, 40), width=S)

    # 5) 正文（自动换行，最多两行；超行时自动缩小字号）
    body_size = 32
    max_w = (1460 - 78) * S
    while True:
        bf = font("STSONG.TTF", body_size * S)
        lines = _wrap_text(d, info["body"], bf, max_w)
        if len(lines) <= 2 or body_size <= 24:
            break
        body_size -= 1
    line_h = int(body_size * 1.68) * S
    y0 = 248 * S
    for i, ln in enumerate(lines[:3]):
        d.text((78 * S, y0 + i * line_h), ln, fill=soft, font=bf)

    # 6) 底栏：馆名 + 关键词
    d.text(P(78, 456), GALLERY_NAME, fill=(226, 192, 132, 170), font=font("STZHONGS.TTF", 21 * S))
    kw = f"关键词  ·  {info['keywords']}"
    kw_font = font("STZHONGS.TTF", 22 * S)
    kw_w = d.textlength(kw, font=kw_font)
    d.text((1460 * S - kw_w, 455 * S), kw, fill=(236, 206, 146, 235), font=kw_font)
    return base.resize((W, H), Image.LANCZOS)


def make_chapter_panels():
    print("[tex] chapter panels ...", flush=True)
    preview = Image.new("RGB", (1536, 512 * 5 + 40 * 6), (118, 92, 66))
    for i, (key, info) in enumerate(PANEL_TEXT.items()):
        im = _make_panel(key, info)
        im.save(OUT / f"panel_{key}.png")
        preview.paste(im, (0, 20 + i * (512 + 40)), im)
        print(f"  panel_{key}.png {im.size} { (OUT / f'panel_{key}.png').stat().st_size // 1024 } KB", flush=True)
    preview.save(TMP / "panel_preview.png")


# ---------------------------------------------------------------------------
# 墙面灯光开关面板（入口主墙右侧）
# ---------------------------------------------------------------------------
def make_switch_label():
    print("[tex] switch_label ...", flush=True)
    W, H = 768, 384
    img = Image.new("RGB", (W, H), (28, 21, 15))
    d = ImageDraw.Draw(img)
    gold = (232, 194, 126)
    gold_dim = (150, 112, 60)
    cream = (246, 236, 214)
    faint = (158, 148, 130)
    # 深棕铜质底板 + 双层细框
    d.rectangle([0, 0, W - 1, H - 1], fill=(30, 23, 16))
    d.rectangle([9, 9, W - 10, H - 10], outline=gold_dim, width=3)
    d.rectangle([20, 20, W - 21, H - 21], outline=(72, 54, 34), width=1)

    # 左侧：壁灯 + 向下光束图标
    cx, cy = 108, 148
    d.ellipse([cx - 26, cy - 26, cx + 26, cy + 26], outline=gold, width=4)
    d.ellipse([cx - 11, cy - 11, cx + 11, cy + 11], fill=(250, 214, 148))
    for i, (dx0, dx1, dy) in enumerate([(-18, -34, 92), (0, 0, 104), (18, 34, 92)]):
        d.line([(cx + dx0, cy + 34), (cx + dx1, cy + 34 + dy)], fill=gold if i == 1 else gold_dim, width=4)
    d.line([(cx, cy - 52), (cx, cy - 32)], fill=gold_dim, width=3)
    d.arc([cx - 86, cy - 96, cx + 86, cy + 76], 205, 335, fill=(112, 84, 50), width=3)
    d.text((cx, 318), "PUSH", fill=faint, font=font("msyhbd.ttc", 20), anchor="mm")

    # 右侧：标题与说明
    x = 222
    d.text((x, 34), "EXHIBITION  LIGHTING", fill=gold_dim, font=font("msyhbd.ttc", 19))
    d.text((x - 4, 58), "展厅灯光", fill=cream, font=font("STXINGKA.TTF", 102))
    d.line([(x, 190), (x + 492, 190)], fill=(112, 84, 50), width=2)
    d.text((x, 208), "按下开关", fill=gold, font=font("STZHONGS.TTF", 34))
    d.text((x + 168, 212), "关闭基础照明", fill=faint, font=font("STSONG.TTF", 25))
    d.text((x, 262), "只留照射浮雕与文物的展陈射灯", fill=cream, font=font("STSONG.TTF", 26))
    d.text((x, 326), "ACCENT SPOTS ONLY  ·  PRESS TO TOGGLE", fill=faint, font=font("msyh.ttc", 16))
    # 四角装饰铆点
    for px, py in ((34, 34), (W - 35, 34), (34, H - 35), (W - 35, H - 35)):
        d.ellipse([px - 4, py - 4, px + 4, py + 4], fill=gold_dim)
    img.save(OUT / "switch_label.png")
    print(f"  switch_label.png {img.size}", flush=True)


# ---------------------------------------------------------------------------
# 贴图自检拼图
# ---------------------------------------------------------------------------
def make_preview():
    names = ["feat", "z1", "z2", "z3", "z4", "z5"]
    cols, rows = 3, 4
    tw, th = 640, 320
    canvas = Image.new("RGB", (cols * tw, rows * th), (12, 12, 12))
    for i, n in enumerate(names):
        for j, kind in enumerate(("basecolor", "normal")):
            im = Image.open(OUT / f"wall_{n}_{kind}.jpg").resize((tw, th), Image.LANCZOS)
            canvas.paste(im, ((i % cols) * tw, ((i // cols) * 2 + j) * th))
    canvas.save(TMP / "hall_texture_preview.png", quality=88)
    # 其他贴图拼图
    other = Image.new("RGB", (1280, 640), (12, 12, 12))
    other.paste(Image.open(OUT / "floor_wood_basecolor.jpg").resize((420, 420)), (10, 10))
    other.paste(Image.open(OUT / "dome_stars.jpg").resize((820, 410)), (450, 10))
    other.paste(Image.open(OUT / "kiosk_screen.png").resize((420, 236)), (10, 390))
    other.save(TMP / "hall_texture_preview2.png", quality=88)


def main():
    make_wall_panel("feat", wall_feat, 101, 26.0)
    make_wall_panel("z1", wall_z1, 102, 26.0)
    make_wall_panel("z2", wall_z2, 103, 26.0)
    make_wall_panel("z3", wall_z3, 104, 26.0)
    make_wall_panel("z4", wall_z4, 105, 26.0)
    make_wall_panel("z5", wall_z5, 106, 26.0)
    make_wood_floor()
    make_dome_stars()
    make_kiosk_screen()
    make_chapter_panels()
    make_switch_label()
    make_preview()
    print("[tex] DONE ->", OUT)


if __name__ == "__main__":
    main()
