# -*- coding: utf-8 -*-
"""把入口主墙的空白弧形题额板（HALL_TitlePlaque）做成十件出水文物图录。

生成 2048×1000 的暖金色展板贴图，为 mesh 23 补写 TEXCOORD_0，
并把贴图挂到 MAT_Hall_TitlePlaque 的 baseColorTexture / emissiveTexture。
"""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path("D:/yyz1/first")
HALL = ROOT / "backend/static/models/hall.glb"
COVERS = ROOT / "backend/static/images/covers"
TEX_DIR = ROOT / "assets/textures/hall"
FONT_DIR = Path("C:/Windows/Fonts")

W, H = 2048, 1000

ITEMS = [
    ("W01_dou_qinghua", "01", "青花瓷豆", "小白礁Ⅰ号 · 清"),
    ("W02_wan_qinghua", "02", "青花瓷碗", "小白礁Ⅰ号 · 清"),
    ("W03_guan_wucai", "03", "五彩盖罐", "小白礁Ⅰ号 · 清"),
    ("W04_yin_yuanheshengji", "04", "源合盛记印章", "小白礁Ⅰ号 · 清"),
    ("W05_coins_qing", "05", "清代铜钱组", "小白礁Ⅰ号 · 清"),
    ("W06_hu_mengchen_zisha", "06", "孟臣款紫砂壶", "小白礁Ⅰ号 · 清"),
    ("W07_hu_brown_glaze", "07", "褐釉执壶", "小白礁Ⅰ号 · 清"),
    ("W08_rooswijk_concretion", "08", "海底结核", "罗兹维克号 · 1740"),
    ("W09_rooswijk_bellermine_jug", "09", "贝勒明陶壶", "罗兹维克号 · 1740"),
    ("W11_rooswijk_pulley_block", "10", "木质滑轮组", "罗兹维克号 · 1740"),
]


def font(name: str, size: int):
    return ImageFont.truetype(str(FONT_DIR / name), size)


def make_gallery():
    # 暖羊皮纸底色 + 轻微暗角
    y = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    x = np.linspace(0, 1, W, dtype=np.float32)[None, :]
    top = np.array([238, 226, 202], dtype=np.float32)
    bot = np.array([215, 195, 160], dtype=np.float32)
    base = top[None, None, :] * (1 - y[..., None]) + bot[None, None, :] * y[..., None]
    base = np.broadcast_to(base, (H, W, 3)).copy()
    vig = ((x - 0.5) ** 2 + (y - 0.5) ** 2) * 44
    base -= vig[..., None]
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB")
    d = ImageDraw.Draw(img)

    gold = (166, 126, 62)
    gold_deep = (124, 88, 38)
    ink = (52, 42, 30)
    sub_ink = (104, 86, 62)

    d.rectangle([18, 18, W - 18, H - 18], outline=gold, width=5)
    d.rectangle([30, 30, W - 30, H - 30], outline=(194, 160, 100), width=2)

    # 顶部标题
    d.text((70, 48), "沉船遗珍", font=font("STXINGKA.TTF", 74), fill=ink)
    d.text((430, 66), "水下考古出水文物图录", font=font("STZHONGS.TTF", 40), fill=gold_deep)
    d.text((434, 118), "小白礁Ⅰ号（清代） × 罗兹维克号（VOC，1740） · 十件出水文物",
           font=font("msyh.ttc", 22), fill=sub_ink)
    d.line([(70, 164), (W - 70, 164)], fill=gold, width=3)
    d.line([(70, 170), (W - 70, 170)], fill=(196, 168, 120), width=1)

    margin_x, gap_x = 62, 22
    cell_w = (W - 2 * margin_x - 4 * gap_x) / 5
    row_y = [190, 565]
    cell_h = 350

    for idx, (slug, num, title, tag) in enumerate(ITEMS):
        col = idx % 5
        row = idx // 5
        x0 = int(margin_x + col * (cell_w + gap_x))
        y0 = row_y[row]
        x1 = int(x0 + cell_w)
        y1 = y0 + cell_h

        # 卡片底与金框
        d.rectangle([x0, y0, x1, y1], fill=(248, 241, 227), outline=(176, 144, 92), width=2)
        # 图片区（深蓝底，居中 contain）
        pad = 10
        ix0, iy0, ix1, iy1 = x0 + pad, y0 + pad, x1 - pad, y0 + 258
        d.rectangle([ix0, iy0, ix1, iy1], fill=(14, 26, 44))
        cover = COVERS / (slug + ".webp")
        if cover.exists():
            im = Image.open(cover).convert("RGB")
            im.thumbnail((ix1 - ix0 - 10, iy1 - iy0 - 10), Image.LANCZOS)
            img.paste(im, (ix0 + (ix1 - ix0 - im.width) // 2, iy0 + (iy1 - iy0 - im.height) // 2))
        # 编号圆章
        d.ellipse([x0 + 16, y0 + 16, x0 + 56, y0 + 56], fill=(214, 174, 104), outline=(110, 82, 40), width=2)
        d.text((x0 + 36, y0 + 36), num, font=font("msyhbd.ttc", 18), fill=(34, 26, 16), anchor="mm")

        # 名称与出处
        d.text((x0 + 16, y0 + 276), title, font=font("STZHONGS.TTF", 27), fill=ink)
        d.text((x0 + 16, y0 + 320), tag, font=font("msyh.ttc", 17), fill=sub_ink)
        d.line([(x0 + 16, y0 + 310), (x1 - 16, y0 + 310)], fill=(206, 182, 140), width=1)

    d.text((70, H - 56), "沉船遗珍 · 水下考古文物线上展厅", font=font("msyh.ttc", 19), fill=sub_ink)
    d.text((W - 70, H - 56), "UNLOCK THE SEABED · PRESERVE THE MEMORY", font=font("msyh.ttc", 17), fill=sub_ink, anchor="ra")

    out = TEX_DIR / "title_plaque_gallery.png"
    img.save(out)
    print("GALLERY SAVED", out, out.stat().st_size)


def read_glb(path):
    data = path.read_bytes()
    magic, version, total = struct.unpack_from("<III", data, 0)
    assert magic == 0x46546C67 and total == len(data)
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


def read_accessor(g, bin_chunk, ai):
    acc = g["accessors"][ai]
    bv = g["bufferViews"][acc["bufferView"]]
    st = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[acc["type"]]
    stride = bv.get("byteStride", n * 4)
    return [struct.unpack_from("<" + "f" * n, bin_chunk, st + i * stride) for i in range(acc["count"])]


def embed_plaque():
    png = (TEX_DIR / "title_plaque_gallery.png").read_bytes()
    g, bin_chunk = read_glb(HALL)

    # 1. 为弧形题额网格补 TEXCOORD_0（幂等）
    mesh = g["meshes"][23]
    assert mesh["name"] == "HALL_23_TitlePlaque"
    prim = mesh["primitives"][0]
    if "TEXCOORD_0" not in prim["attributes"]:
        pos = read_accessor(g, bin_chunk, prim["attributes"]["POSITION"])
        uvs = []
        for px, py, pz in pos:
            theta = math.degrees(math.atan2(-pz, px)) % 360.0
            # θ 282° → u=0（展厅内左端），θ 258° → u=1（右端）
            u = (282.0 - theta) / 24.0
            v = (5.12 - py) / (5.12 - 2.42)
            uvs.append((max(0.0, min(1.0, u)), max(0.0, min(1.0, v))))
        raw_uv = b"".join(struct.pack("<ff", u, v) for u, v in uvs)
        bin_chunk += b"\x00" * ((4 - len(bin_chunk) % 4) % 4)
        uv_bv = len(g["bufferViews"])
        g["bufferViews"].append({"buffer": 0, "byteOffset": len(bin_chunk), "byteLength": len(raw_uv), "target": 34962})
        bin_chunk += raw_uv
        uv_acc = len(g["accessors"])
        g["accessors"].append({
            "bufferView": uv_bv, "componentType": 5126, "count": len(uvs), "type": "VEC2",
            "min": [min(u for u, _ in uvs), min(v for _, v in uvs)],
            "max": [max(u for u, _ in uvs), max(v for _, v in uvs)],
        })
        prim["attributes"]["TEXCOORD_0"] = uv_acc
        print("ADDED UV", g["accessors"][uv_acc]["min"], g["accessors"][uv_acc]["max"])
    else:
        print("UV ALREADY PRESENT", prim["attributes"]["TEXCOORD_0"])

    # 2. 追加图录贴图并复用/创建 image+texture（幂等）
    bin_chunk += b"\x00" * ((4 - len(bin_chunk) % 4) % 4)
    img_bv = len(g["bufferViews"])
    g["bufferViews"].append({"buffer": 0, "byteOffset": len(bin_chunk), "byteLength": len(png)})
    bin_chunk += png
    img_idx = next((i for i, im in enumerate(g["images"]) if im.get("name") == "title_plaque_gallery"), None)
    if img_idx is None:
        img_idx = len(g["images"])
        g["images"].append({"name": "title_plaque_gallery", "mimeType": "image/png", "bufferView": img_bv})
    else:
        g["images"][img_idx]["bufferView"] = img_bv
    tex_idx = next((i for i, t in enumerate(g["textures"]) if t.get("source") == img_idx), None)
    if tex_idx is None:
        tex_idx = len(g["textures"])
        g["textures"].append({"source": img_idx})

    mat = g["materials"][23]
    assert mat["name"] == "MAT_Hall_TitlePlaque"
    pbr = mat["pbrMetallicRoughness"]
    pbr["baseColorFactor"] = [1.0, 1.0, 1.0, 1.0]
    pbr["baseColorTexture"] = {"index": tex_idx}
    mat["emissiveTexture"] = {"index": tex_idx}
    mat["emissiveFactor"] = [0.22, 0.22, 0.22]

    g["buffers"][0]["byteLength"] = len(bin_chunk)
    write_glb(HALL, g, bin_chunk)
    print("HALL GLB UPDATED", HALL.stat().st_size, "images", len(g["images"]))


if __name__ == "__main__":
    make_gallery()
    embed_plaque()
