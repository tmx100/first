# -*- coding: utf-8 -*-
"""把展厅浮空篇章面板与导览屏贴图改为「沉船遗珍 · 小白礁Ⅰ号」主题，并写回 hall.glb。

复用 tools/blender/make_hall_textures.py 的绘制函数与配色，保持原展厅视觉风格。
"""
from __future__ import annotations

import json
import math
import shutil
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path("D:/yyz1/first")
HALL = ROOT / "backend/static/models/hall.glb"
TEX_DIR = ROOT / "assets/textures/hall"
FONT_DIR = Path("C:/Windows/Fonts")

sys.path.insert(0, str(ROOT / "tools/blender"))
import make_hall_textures as M  # noqa: E402


PANEL_TEXT = {
    "z1": {
        "num": "序", "tag": "序厅", "era": "水下考古 · 沉船遗珍", "title": "沉船遗珍 · 两艘沉船",
        "body": "本厅汇集十件沉船出水文物：七件来自象山渔山列岛清代「小白礁Ⅰ号」，三件来自一七四〇年沉没的荷兰东印度公司「罗兹维克号」。两艘远洋商船的遗物，共同讲述海上贸易与水下考古的故事。",
        "keywords": "小白礁Ⅰ号 · 罗兹维克号 · 水下考古 · 十件出水文物",
    },
    "z2": {
        "num": "壹", "tag": "第一篇章", "era": "清 · 乾隆至道光", "title": "瓷路沉波 · 青花与五彩",
        "body": "成组青花瓷豆、青花瓷碗与五彩盖罐是沉船船货的大宗。青花发色沉稳，缠枝花卉与莲瓣开光清晰可辨；五彩将军罐被厚重钙质结壳与藤壶覆盖，封存了百余年海水浸泡的痕迹。",
        "keywords": "青花瓷豆 · 青花瓷碗 · 五彩盖罐 · 海生物凝结",
    },
    "z3": {
        "num": "贰", "tag": "第二篇章", "era": "清 · 乾隆至道光", "title": "商号与铜钱 · 断代实证",
        "body": "「源合盛记」叶腊石印章与乾隆、嘉庆、道光三朝铜钱同出，是判断沉船年代与货主身份的关键物证。三十枚成组方孔钱与商号私印相互印证，为沉船年代下限提供实物标尺。",
        "keywords": "源合盛记 · 叶腊石印章 · 乾隆通宝 · 道光通宝",
    },
    "z4": {
        "num": "叁", "tag": "第三篇章", "era": "清 · 道光年间", "title": "紫砂与褐釉 · 海上日用",
        "body": "敞口无盖的孟臣款紫砂壶与褐釉执壶，映照出清代船员的饮茶与日用生活。紫砂泥色上的火疵与水渍、褐釉器身的龙介虫管与藤壶结壳，共同记录了器物的使用与沉没历程。",
        "keywords": "孟臣款紫砂壶 · 褐釉执壶 · 海上生活",
    },
    "z5": {
        "num": "终", "tag": "终章", "era": "水下遗产 · 保护与展示", "title": "深海遗存 · 永续守护",
        "body": "从海底结核的整体打捞，到瓷器脱盐与木质饱水文物稳定处理，出水文物需经长期保护才能重现光彩。本厅七件小白礁模型为程序化示意重建，三件罗兹维克号模型取自公开三维扫描简化数据，用于数字展示与教学研究。",
        "keywords": "脱盐保护 · 整体打捞 · 数字重建 · 文化遗产永续",
    },
}


def font(name: str, size: int):
    return ImageFont.truetype(str(FONT_DIR / name), size)


def make_kiosk_screen():
    """沿用原导览屏深蓝金线风格，替换为水下考古主题文案。"""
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
    gold = (214, 174, 104)
    cream = (240, 231, 212)
    faint = (118, 150, 180)

    d.text((64, 54), "沉船遗珍", font=font("STXINGKA.TTF", 108), fill=(236, 196, 118))
    d.text((68, 178), "水下考古文物展 · 小白礁Ⅰ号 × 罗兹维克号", font=font("STZHONGS.TTF", 28), fill=cream)
    d.text((70, 224), "XIAOBAIJIAO I × ROOSWIJK 1740 · UNDERWATER ARCHAEOLOGY", font=font("msyh.ttc", 14), fill=faint)
    d.line([(68, 260), (520, 260)], fill=gold, width=2)
    d.text((68, 284), "两艘沉船、十件出水文物，跨越东海与北海", font=font("STSONG.TTF", 24), fill=(206, 219, 233))
    d.text((68, 324), "沉睡海底的船货与船具，诉说海上丝路往来", font=font("STSONG.TTF", 22), fill=faint)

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
        ("序", "序厅", "沉船遗珍 · 小白礁Ⅰ号", "清代沉船发现与出水文物概览"),
        ("壹", "第一篇章", "瓷路沉波 · 青花与五彩", "青花瓷豆、瓷碗与五彩盖罐"),
        ("贰", "第二篇章", "商号与铜钱 · 断代实证", "源合盛记印章与三朝铜钱"),
        ("叁", "第三篇章", "紫砂与褐釉 · 海上日用", "孟臣款紫砂壶与褐釉执壶"),
        ("终", "终章", "深海遗存 · 永续守护", "罗兹维克号结核、陶壶、滑轮与保护"),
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
    d.text((W - 64, 666), "沉船遗珍 · 水下考古文物展", fill=faint, font=font("msyh.ttc", 16), anchor="rm")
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
    M.PANEL_TEXT = PANEL_TEXT
    M.GALLERY_NAME = "沉船遗珍 · 水下考古文物展"
    M.make_chapter_panels()
    make_kiosk_screen()

    names = ["panel_z1", "panel_z2", "panel_z3", "panel_z4", "panel_z5", "kiosk_screen"]
    replacement = {}
    for name in names:
        raw = (TEX_DIR / (name + ".png")).read_bytes()
        replacement[name] = raw

    backup = HALL.parent / "hall_maritime_original.glb"
    if not backup.exists():
        shutil.copyfile(HALL, backup)
    g, bin_chunk = read_glb(HALL)
    view_to_name = {im["bufferView"]: im.get("name") for im in g["images"] if im.get("name") in replacement}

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
    print("已更新 hall.glb 内嵌贴图：", ", ".join(names), "| 新大小", HALL.stat().st_size)


if __name__ == "__main__":
    main()
