# -*- coding: utf-8 -*-
"""把「小白礁Ⅰ号」水下考古文物 GLB 归一化到展厅展台尺度。

只新增一个包裹根节点并写入 TRS（scale / rotation / translation），
几何、贴图与材质二进制原样保留；底面落到 y=0，水平居中。
展台顶面半径 0.50m，故统一缩放到最大边 0.85m。
"""
import json
import math
import shutil
import struct
from pathlib import Path

SRC = Path("D:/yyzqm/宁波港口博物馆_水下考古文物3D模型")
DST = Path("D:/yyz1/first/backend/static/models")

# 目标文件名、源目录、GLB 文件名、是否绕 X 轴 +90° 竖立（扁平钱币阵列）、目标最大边长（米）
ITEMS = [
    ("W01_dou_qinghua",        "01_青花瓷豆_蓝地白花莲瓣纹",    "Dou_Qinghua_Lianban.glb",              False, 0.85),
    ("W02_wan_qinghua",        "02_青花瓷碗_缠枝花卉纹",        "Wan_Qinghua_Chanzhi.glb",              False, 0.85),
    ("W03_guan_wucai",         "03_五彩盖罐_海生物凝结",        "Guan_Wucai_Encrusted.glb",             False, 0.85),
    ("W04_yin_yuanheshengji",  "04_源合盛记叶腊石印章",         "Yin_YuanHeShengJi.glb",                False, 0.85),
    ("W05_coins_qing",         "05_古钱币_乾隆嘉庆道光",        "Coins_Qianlong_Jiaqing_Daoguang.glb",  True,  0.85),
    ("W06_hu_mengchen_zisha",  "06_孟臣款紫砂壶",              "Hu_Mengchen_Zisha.glb",                False, 0.85),
    ("W07_hu_brown_glaze",     "07_褐釉执壶_海生物附着",        "Hu_BrownGlaze_Encrusted.glb",          False, 0.85),
]

QX90 = [math.sin(math.pi / 4), 0.0, 0.0, math.cos(math.pi / 4)]


def read_glb(path):
    data = path.read_bytes()
    magic, version, total = struct.unpack_from("<III", data, 0)
    assert magic == 0x46546C67, "not glb"
    jlen, jtype = struct.unpack_from("<II", data, 12)
    assert jtype == 0x4E4F534A, "no json chunk"
    js = data[20:20 + jlen].decode("utf-8").rstrip(" ")
    g = json.loads(js)
    bin_off = 20 + jlen
    blen, btype = struct.unpack_from("<II", data, bin_off)
    assert btype == 0x004E4942, "no bin chunk"
    return g, data[bin_off + 8:bin_off + 8 + blen]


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


def accessor_bbox(g):
    lo, hi = [1e9] * 3, [-1e9] * 3
    for mesh in g["meshes"]:
        for prim in mesh["primitives"]:
            acc = g["accessors"][prim["attributes"]["POSITION"]]
            if "min" in acc and "max" in acc:
                for i in range(3):
                    lo[i] = min(lo[i], acc["min"][i])
                    hi[i] = max(hi[i], acc["max"][i])
    return lo, hi


def rotate_x90(p):
    return [p[0], -p[2], p[1]]


def main():
    for name, folder, filename, stand_up, target in ITEMS:
        src = SRC / folder / filename
        dst = DST / (name + ".glb")
        shutil.copyfile(src, dst)
        g, bin_chunk = read_glb(dst)
        lo, hi = accessor_bbox(g)
        corners = [[lo[0] if i & 1 else hi[0],
                    lo[1] if i & 2 else hi[1],
                    lo[2] if i & 4 else hi[2]] for i in range(8)]
        if stand_up:
            corners = [rotate_x90(p) for p in corners]
        rlo = [min(p[i] for p in corners) for i in range(3)]
        rhi = [max(p[i] for p in corners) for i in range(3)]
        size = [rhi[i] - rlo[i] for i in range(3)]
        cx, cy, cz = [(rlo[i] + rhi[i]) / 2 for i in range(3)]
        k = target / max(size)
        tx, ty, tz = -k * cx, -k * rlo[1], -k * cz

        roots = g["scenes"][g.get("scene", 0)]["nodes"]
        wrap = {
            "name": "Exhibit_Root_" + name,
            "children": roots,
            "scale": [k, k, k],
            "translation": [tx, ty, tz],
        }
        if stand_up:
            wrap["rotation"] = QX90
        g["nodes"].append(wrap)
        g["scenes"][g.get("scene", 0)]["nodes"] = [len(g["nodes"]) - 1]
        write_glb(dst, g, bin_chunk)
        print(f"{name:24s} k={k:8.4f}  final={[round(x * k, 3) for x in size]}")


if __name__ == "__main__":
    main()
