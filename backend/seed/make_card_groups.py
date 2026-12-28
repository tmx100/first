# -*- coding: utf-8 -*-
"""按相似度把 10 件出水文物分成 5 组，重绘墙上 5 张浮空卡片（含文物图片与简介）并写回 hall.glb。

分组与展区一一对应：
  Z1 序厅        青花瓷韵（青花瓷豆、青花瓷碗）
  Z2 第一篇章    陶瓷壶罐与海生物凝结（五彩盖罐、褐釉执壶、紫砂壶、贝勒明陶壶）
  Z3 第二篇章    商号与铜钱（叶腊石印章、清代铜钱组）
  Z4 第三篇章    海底结核（罗兹维克号海底结核）
  Z5 终章        木质船具与出水保护（罗兹维克号木质滑轮组）
"""
from __future__ import annotations

import json
import math
import shutil
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path("D:/yyz1/first")
HALL = ROOT / "backend/static/models/hall.glb"
TEX_DIR = ROOT / "assets/textures/hall"
COVER_DIR = ROOT / "backend/static/images/covers"
FONT_DIR = Path("C:/Windows/Fonts")

GROUPS = {
    "z1": {
        "num": "序", "tag": "序厅", "era": "清 · 道光年间",
        "title": "青花瓷韵 · 小白礁Ⅰ号",
        "intro": "同出清代沉船的两件民窑青花器，一豆一碗，胎釉清亮，见证远航商船的日常用瓷。",
        "keywords": "青花瓷豆 · 青花瓷碗 · 民窑青花 · 小白礁Ⅰ号",
        "items": [
            ("W01_dou_qinghua", "青花瓷豆（蓝地白花莲瓣纹）", "清 · 道光",
             "高足豆形，蓝地白花莲瓣纹饰；民窑手绘笔意率真，是窑口与断代研究的参照。"),
            ("W02_wan_qinghua", "青花瓷碗（缠枝花卉纹）", "清 · 道光",
             "敞口弧腹，缠枝花卉纹环绕碗身；青花发色沉稳，为清代外销日用瓷典型器形。"),
        ],
    },
    "z2": {
        "num": "壹", "tag": "第一篇章", "era": "清 · 乾隆至道光 / 18 世纪",
        "title": "陶瓷壶罐 · 海痕凝结",
        "intro": "四件壶罐按材质与海生物附着相邻陈列：左两件结壳斑驳，右两件壶形相映。",
        "keywords": "五彩盖罐 · 褐釉执壶 · 紫砂壶 · 贝勒明陶壶",
        "items": [
            ("W03_guan_wucai", "五彩盖罐（海生物凝结）", "清 · 小白礁Ⅰ号",
             "厚钙质结壳与藤壶覆盖罐身，留存海水浸泡百余年的原生痕迹。"),
            ("W07_hu_brown_glaze", "褐釉执壶（海生物附着）", "清 · 小白礁Ⅰ号",
             "肩部龙介虫管群与结核密布，与五彩盖罐同呈海洋生物附着状态。"),
            ("W06_hu_mengchen_zisha", "孟臣款紫砂壶", "清 · 小白礁Ⅰ号",
             "敞口无盖，泥色可见火疵与水渍，映照船员海上饮茶生活。"),
            ("W09_rooswijk_bellermine_jug", "贝勒明陶壶（罗兹维克号）", "18 世纪 · 罗兹维克号",
             "荷兰东印度公司沉船出水盐釉陶壶残身，与紫砂壶同属茶酒日用器。"),
        ],
    },
    "z3": {
        "num": "贰", "tag": "第二篇章", "era": "清 · 乾隆至道光",
        "title": "商号与铜钱 · 断代实证",
        "intro": "一方商号私印与三十枚三朝铜钱同出，是判定沉船年代下限与货主身份的关键物证。",
        "keywords": "源合盛记 · 叶腊石印章 · 乾隆通宝 · 道光通宝",
        "items": [
            ("W04_yin_yuanheshengji", "源合盛记叶腊石印章", "清 · 小白礁Ⅰ号",
             "印面阴刻「源合盛记」，指向商号或货主，是海上贸易组织史的实物线索。"),
            ("W05_coins_qing", "清代铜钱组（乾隆 · 嘉庆 · 道光）", "清 · 三朝",
             "三十枚方孔钱成组出水，最晚年号「道光」为沉船年代提供下限标尺。"),
        ],
    },
    "z4": {
        "num": "叁", "tag": "第三篇章", "era": "1740 · 罗兹维克号",
        "title": "海底结核 · 整体打捞",
        "intro": "铁炮、炮弹与木托板被钙质胶结成巨大结核，需整体打捞并在实验室分离辨识。",
        "keywords": "海底结核 · 整体打捞 · 罗兹维克号 · 原生堆积",
        "items": [
            ("W08_rooswijk_concretion", "海底结核（罗兹维克号）", "1740 · 荷兰东印度公司",
             "炮弹与铁质构件同木托板胶结，保存了沉船遗址的原生堆积关系与打捞信息。"),
        ],
    },
    "z5": {
        "num": "终", "tag": "终章", "era": "1740 · 水下遗产保护",
        "title": "木质船具 · 永续守护",
        "intro": "饱水木质滑轮组须经长期脱盐与稳定处理；数字重建让沉船船具得以永续展示。",
        "keywords": "木质滑轮组 · 饱水木材 · 脱盐稳定 · 数字展示",
        "items": [
            ("W11_rooswijk_pulley_block", "木质滑轮组（罗兹维克号）", "1740 · 荷兰东印度公司",
             "双轮木质滑车，是帆船索具的关键构件；饱水木材出水后须防收缩开裂。"),
        ],
    },
}

GALLERY_NAME = "沉船遗珍 · 水下考古文物展"


def font(name: str, size: int):
    return ImageFont.truetype(str(FONT_DIR / name), size)


def wrap(draw, text, fnt, max_w):
    lines, cur = [], ""
    no_head = "，。；：、！？）》”’·"
    for ch in text:
        if draw.textlength(cur + ch, font=fnt) <= max_w or (ch in no_head and cur):
            cur += ch
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def make_panel(key: str, info: dict, S: int = 2):
    """沿用原磨砂蓝金卡片风格，加入文物缩略图与逐件简介。"""
    W, H = 1536, 512
    w, h = W * S, H * S
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :, None]
    top = np.array([20, 44, 82], np.float32)[None, None, :]
    bot = np.array([7, 18, 38], np.float32)[None, None, :]
    rgb = top * (1.0 - yy) + bot * yy + np.zeros((h, w, 1), np.float32)
    g1 = np.exp(-(((xx - 0.16) / 0.42) ** 2 + ((yy - 0.02) / 0.55) ** 2)).astype(np.float32)
    g2 = np.exp(-(((xx - 0.88) / 0.28) ** 2 + ((yy - 1.04) / 0.55) ** 2)).astype(np.float32)
    rgb = rgb + g1 * np.array([70, 104, 150], np.float32) + g2 * np.array([64, 44, 22], np.float32)
    rgb = rgb + (np.sin((xx + yy * 0.35) * 140.0) * 0.5 + 0.5) * 5.0
    alpha = (178.0 * (1.0 - yy[:, :, 0]) + 146.0 * yy[:, :, 0])[:, :, None] * np.ones((1, w, 1), np.float32)
    rgba = np.concatenate([np.clip(rgb, 0, 255), np.clip(alpha, 0, 255)], axis=2)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([18 * S, 14 * S, (W - 18) * S, (H - 14) * S], radius=40 * S, fill=255)
    fill = Image.fromarray((rgba * (np.asarray(mask, dtype=np.float32)[:, :, None] / 255.0)).astype(np.uint8), "RGBA")

    base = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gm = Image.new("L", (w, h), 0)
    ImageDraw.Draw(gm).rounded_rectangle([18 * S, 14 * S, (W - 18) * S, (H - 14) * S], radius=40 * S, outline=255, width=6 * S)
    halo = Image.new("RGBA", (w, h), (255, 196, 116, 0))
    halo.putalpha(gm.filter(ImageFilter.GaussianBlur(12 * S)).point(lambda v: int(v * 0.60)))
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
    faint = (170, 190, 214, 215)

    # 头部：序号徽章 + 分类标题
    bx, by, br = 120, 104, 46
    d.ellipse([P(bx - br, by - br), P(bx + br, by + br)], fill=(12, 30, 56, 220), outline=gold, width=int(2.4 * S))
    d.ellipse([P(bx - br + 6, by - br + 6), P(bx + br - 6, by + br - 6)], outline=(230, 190, 122, 70), width=S)
    d.text(P(bx, by - 2), info["num"], fill=cream, font=font("STZHONGS.TTF", 44 * S), anchor="mm")
    d.text(P(192, 52), f"{info['tag']}  ·  {info['era']}", fill=gold, font=font("STZHONGS.TTF", 25 * S))
    d.text(P(190, 92), info["title"], fill=cream, font=font("STXINGKA.TTF", 62 * S))
    d.text(P(192, 166), info["intro"], fill=soft, font=font("STSONG.TTF", 25 * S))
    d.line([P(76, 206), P(1460, 206)], fill=(230, 190, 122, 150), width=int(1.6 * S))
    d.line([P(76, 209), P(1460, 209)], fill=(230, 190, 122, 40), width=S)

    items = info["items"]
    if len(items) == 4:
        # 2x2 紧凑网格
        cw, ch = 674, 102
        x0s, y0s = [78, 784], [222, 330]
        for idx, (code, name, era, desc) in enumerate(items):
            x0, y0 = x0s[idx % 2], y0s[idx // 2]
            d.rounded_rectangle([P(x0, y0), P(x0 + cw, y0 + ch)], radius=14 * S,
                                fill=(10, 28, 52, 165), outline=(230, 190, 122, 95), width=S)
            im = Image.open(COVER_DIR / (code + ".webp")).convert("RGB")
            im = im.crop((140, 40, 1140, 920))  # 去掉封面四周留白
            im.thumbnail((82 * S, 82 * S), Image.LANCZOS)
            tx, ty = x0 + 10, y0 + (ch - im.height / S) / 2
            base.alpha_composite(im.convert("RGBA"), (int(tx * S), int(ty * S)))
            d.rounded_rectangle([P(tx, ty), P(tx + im.width / S, ty + im.height / S)],
                                radius=6 * S, outline=(230, 190, 122, 130), width=S)
            d.text(P(x0 + 106, y0 + 10), name, fill=cream, font=font("STZHONGS.TTF", 23 * S))
            d.text(P(x0 + 106, y0 + 40), desc[:34] + ("…" if len(desc) > 34 else ""),
                   fill=faint, font=font("msyh.ttc", 17 * S))
    elif len(items) == 2:
        cw, ch = 674, 210
        x0s = [78, 784]
        for idx, (code, name, era, desc) in enumerate(items):
            x0, y0 = x0s[idx], 228
            d.rounded_rectangle([P(x0, y0), P(x0 + cw, y0 + ch)], radius=16 * S,
                                fill=(10, 28, 52, 165), outline=(230, 190, 122, 110), width=S)
            im = Image.open(COVER_DIR / (code + ".webp")).convert("RGB")
            im = im.crop((140, 40, 1140, 920))
            im.thumbnail((166 * S, 174 * S), Image.LANCZOS)
            tx, ty = x0 + 16, y0 + (ch - im.height / S) / 2
            base.alpha_composite(im.convert("RGBA"), (int(tx * S), int(ty * S)))
            d.rounded_rectangle([P(tx, ty), P(tx + im.width / S, ty + im.height / S)],
                                radius=8 * S, outline=(230, 190, 122, 140), width=S)
            d.text(P(x0 + 202, y0 + 20), name, fill=cream, font=font("STZHONGS.TTF", 27 * S))
            d.text(P(x0 + 202, y0 + 58), era, fill=gold, font=font("msyh.ttc", 18 * S))
            for li, ln in enumerate(wrap(d, desc, font("msyh.ttc", 20 * S), 446 * S)[:3]):
                d.text((int((x0 + 202) * S), int((y0 + 92 + li * 32) * S)), ln,
                       fill=soft, font=font("msyh.ttc", 20 * S))
    else:
        # 单件重点展示
        code, name, era, desc = items[0]
        x0, y0, cw, ch = 78, 228, 1382, 210
        d.rounded_rectangle([P(x0, y0), P(x0 + cw, y0 + ch)], radius=16 * S,
                            fill=(10, 28, 52, 165), outline=(230, 190, 122, 110), width=S)
        im = Image.open(COVER_DIR / (code + ".webp")).convert("RGB")
        im = im.crop((140, 40, 1140, 920))
        im.thumbnail((180 * S, 180 * S), Image.LANCZOS)
        tx, ty = x0 + 18, y0 + (ch - im.height / S) / 2
        base.alpha_composite(im.convert("RGBA"), (int(tx * S), int(ty * S)))
        d.rounded_rectangle([P(tx, ty), P(tx + im.width / S, ty + im.height / S)],
                            radius=8 * S, outline=(230, 190, 122, 140), width=S)
        d.text(P(x0 + 230, y0 + 18), name, fill=cream, font=font("STZHONGS.TTF", 34 * S))
        d.text(P(x0 + 230, y0 + 66), era, fill=gold, font=font("msyh.ttc", 21 * S))
        for li, ln in enumerate(wrap(d, desc, font("msyh.ttc", 24 * S), 1090 * S)[:3]):
            d.text((int((x0 + 230) * S), int((y0 + 106 + li * 34) * S)), ln,
                   fill=soft, font=font("msyh.ttc", 24 * S))

    d.text(P(78, 456), GALLERY_NAME, fill=(226, 192, 132, 170), font=font("STZHONGS.TTF", 21 * S))
    kw = f"本区展品  ·  {info['keywords']}"
    kw_font = font("STZHONGS.TTF", 21 * S)
    kw_w = d.textlength(kw, font=kw_font)
    d.text((1460 * S - kw_w, 455 * S), kw, fill=(236, 206, 146, 235), font=kw_font)
    return base.resize((W, H), Image.LANCZOS)


def make_kiosk_screen():
    W, H = 1280, 720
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
    gold, cream, faint = (214, 174, 104), (240, 231, 212), (118, 150, 180)

    d.text((64, 54), "沉船遗珍", font=font("STXINGKA.TTF", 108), fill=(236, 196, 118))
    d.text((68, 178), "水下考古文物展 · 小白礁Ⅰ号 × 罗兹维克号", font=font("STZHONGS.TTF", 28), fill=cream)
    d.text((70, 224), "XIAOBAIJIAO I × ROOSWIJK 1740 · UNDERWATER ARCHAEOLOGY", font=font("msyh.ttc", 14), fill=faint)
    d.line([(68, 260), (520, 260)], fill=gold, width=2)
    d.text((68, 284), "十件出水文物按相似度分为五区，同类相邻陈列", font=font("STSONG.TTF", 24), fill=(206, 219, 233))
    d.text((68, 324), "每区墙面卡片均附文物图片与简明介绍", font=font("STSONG.TTF", 22), fill=faint)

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

    x0 = 610
    d.line([(x0 + 16, 96), (x0 + 16, 566)], fill=(70, 96, 124), width=3)
    zones = [
        ("序", "序厅", "青花瓷韵", "青花瓷豆 · 青花瓷碗"),
        ("壹", "第一篇章", "陶瓷壶罐 · 海痕凝结", "五彩盖罐 · 褐釉执壶 · 紫砂壶 · 贝勒明陶壶"),
        ("贰", "第二篇章", "商号与铜钱 · 断代实证", "源合盛记印章 · 清代铜钱组"),
        ("叁", "第三篇章", "海底结核 · 整体打捞", "罗兹维克号海底结核"),
        ("终", "终章", "木质船具 · 永续守护", "罗兹维克号木质滑轮组"),
    ]
    for i, (num, tag, title, sub) in enumerate(zones):
        cyy = 116 + i * 102
        d.ellipse([x0, cyy - 4, x0 + 34, cyy + 30], fill=(16, 40, 66), outline=gold, width=2)
        d.text((x0 + 17, cyy + 13), num, fill=cream, font=font("STSONG.TTF", 19), anchor="mm")
        d.text((x0 + 54, cyy - 10), tag, fill=gold, font=font("msyhbd.ttc", 18))
        d.text((x0 + 54, cyy + 12), title, fill=cream, font=font("STZHONGS.TTF", 28))
        d.text((x0 + 54, cyy + 48), sub, fill=faint, font=font("msyh.ttc", 15))
    d.rectangle([0, 626, W, H], fill=(8, 22, 38))
    d.line([(0, 626), (W, 626)], fill=(64, 92, 120), width=2)
    d.text((64, 652), "W A S D", fill=gold, font=font("msyhbd.ttc", 19))
    d.text((170, 653), "自由漫游", fill=cream, font=font("msyh.ttc", 19))
    d.text((310, 652), "鼠标", fill=gold, font=font("msyhbd.ttc", 19))
    d.text((368, 653), "点击文物查看详情", fill=cream, font=font("msyh.ttc", 19))
    d.text((574, 652), "F", fill=gold, font=font("msyhbd.ttc", 19))
    d.text((602, 653), "拾取旋转", fill=cream, font=font("msyh.ttc", 19))
    d.text((736, 652), "R", fill=gold, font=font("msyhbd.ttc", 19))
    d.text((764, 653), "重置位置", fill=cream, font=font("msyh.ttc", 19))
    d.text((900, 652), "Esc", fill=gold, font=font("msyhbd.ttc", 19))
    d.text((948, 653), "释放鼠标", fill=cream, font=font("msyh.ttc", 19))
    d.text((W - 64, 666), GALLERY_NAME, fill=faint, font=font("msyh.ttc", 16), anchor="rm")
    img.save(TEX_DIR / "kiosk_screen.png")


def read_glb(path):
    data = path.read_bytes()
    jlen, jtype = struct.unpack_from("<II", data, 12)
    assert jtype == 0x4E4F534A
    g = json.loads(data[20:20 + jlen].decode("utf-8").rstrip(" "))
    off = 20 + jlen
    blen, btype = struct.unpack_from("<II", data, off)
    assert btype == 0x004E4942
    return g, data[off + 8:off + 8 + blen]


def write_glb(path, g, bin_chunk):
    js = json.dumps(g, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    js += b" " * ((4 - len(js) % 4) % 4)
    bin_chunk = bin_chunk + b"\x00" * ((4 - len(bin_chunk) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(bin_chunk)
    out = bytearray()
    out += struct.pack("<III", 0x46546C67, 2, total)
    out += struct.pack("<II", len(js), 0x4E4F534A) + js
    out += struct.pack("<II", len(bin_chunk), 0x004E4942) + bin_chunk
    path.write_bytes(out)


def main():
    names = [f"panel_z{i}" for i in range(1, 6)] + ["kiosk_screen"]
    for key, info in GROUPS.items():
        make_panel(key, info).save(TEX_DIR / f"panel_{key}.png")
        print(f"  panel_{key}.png  ({len(info['items'])} 件)")
    make_kiosk_screen()

    replacement = {name: (TEX_DIR / (name + ".png")).read_bytes() for name in names}
    backup = HALL.parent / "hall_before_card_groups.glb"
    if not backup.exists():
        shutil.copyfile(HALL, backup)
    g, bin_chunk = read_glb(HALL)
    view_to_name = {im["bufferView"]: im.get("name") for im in g["images"] if im.get("name") in replacement}
    assert len(view_to_name) == len(names), f"missing image bindings: {set(names) - set(view_to_name.values())}"

    new_bin = bytearray()
    for idx, bv in enumerate(g["bufferViews"]):
        start = bv.get("byteOffset", 0)
        data = replacement[view_to_name[idx]] if idx in view_to_name else bin_chunk[start:start + bv["byteLength"]]
        new_bin += b"\x00" * ((4 - len(new_bin) % 4) % 4)
        bv["byteOffset"] = len(new_bin)
        bv["byteLength"] = len(data)
        new_bin += data
    g["buffers"][0]["byteLength"] = len(new_bin)
    write_glb(HALL, g, bytes(new_bin))
    print("已更新 hall.glb 内 5 张卡片 + 导览屏 | 新大小", HALL.stat().st_size)


if __name__ == "__main__":
    main()
