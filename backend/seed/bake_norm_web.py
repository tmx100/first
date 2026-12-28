# -*- coding: utf-8 -*-
"""把从 Zenodo 下载的 3 件 Rooswijk 1740 沉船出水文物 GLB 归一化到展厅展台尺度。

源文件保存在 D:/yyz1/moxing，本脚本只新增包裹根节点写入 TRS，
保留原几何、贴图与节点旋转；底面落到 y=0，水平居中，最大边 0.85m。
"""
import json
import math
import shutil
import struct
from pathlib import Path

SRC = Path("D:/yyz1/moxing")
DST = Path("D:/yyz1/first/backend/static/models")

# 目标文件名、源文件名、原节点绕 X 轴旋转角度（度）、目标最大边长（米）
ITEMS = [
    ("W08_rooswijk_concretion", "W08_rooswijk_concretion.glb", 90.0, 0.85),
    ("W09_rooswijk_bellermine_jug", "W09_rooswijk_bellermine_jug.glb", 90.0, 0.85),
    ("W11_rooswijk_pulley_block", "W11_rooswijk_pulley_block.glb", 0.0, 0.85),
]


def read_glb(path):
    data = path.read_bytes()
    magic, version, total = struct.unpack_from("<III", data, 0)
    assert magic == 0x46546C67, "not glb"
    jlen, jtype = struct.unpack_from("<II", data, 12)
    assert jtype == 0x4E4F534A, "no json chunk"
    g = json.loads(data[20:20 + jlen].decode("utf-8").rstrip(" "))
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


def rotate_x(p, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return [p[0], c * p[1] - s * p[2], s * p[1] + c * p[2]]


def main():
    for name, filename, rot_deg, target in ITEMS:
        src = SRC / filename
        dst = DST / (name + ".glb")
        shutil.copyfile(src, dst)
        g, bin_chunk = read_glb(dst)
        lo, hi = accessor_bbox(g)
        corners = [[lo[0] if i & 1 else hi[0],
                    lo[1] if i & 2 else hi[1],
                    lo[2] if i & 4 else hi[2]] for i in range(8)]
        if rot_deg:
            corners = [rotate_x(p, rot_deg) for p in corners]
        rlo = [min(p[i] for p in corners) for i in range(3)]
        rhi = [max(p[i] for p in corners) for i in range(3)]
        size = [rhi[i] - rlo[i] for i in range(3)]
        cx, cz = (rlo[0] + rhi[0]) / 2, (rlo[2] + rhi[2]) / 2
        k = target / max(size)
        tx, ty, tz = -k * cx, -k * rlo[1], -k * cz

        roots = g["scenes"][g.get("scene", 0)]["nodes"]
        wrap = {
            "name": "Exhibit_Root_" + name,
            "children": roots,
            "scale": [k, k, k],
            "translation": [tx, ty, tz],
        }
        g["nodes"].append(wrap)
        g["scenes"][g.get("scene", 0)]["nodes"] = [len(g["nodes"]) - 1]
        if name == "W11_rooswijk_pulley_block":
            # 原始扫描姿态斜躺：插入 -20° X 摆正节点；
            # 平移量由完整 Draco 解码顶点（112578 点）标定，使任意 Y 朝向下水平居中、底面贴 y=0
            mid = len(g["nodes"])
            g["nodes"].append({
                "name": "Upright_Fix_W11",
                "rotation": [-0.17364818, 0.0, 0.0, 0.98480775],
                "children": roots,
            })
            wrap["children"] = [mid]
            wrap["translation"] = [-0.02063049, 0.31365929, -0.0343984]
        write_glb(dst, g, bin_chunk)
        print(f"{name:30s} k={k:8.5f}  final={[round(x * k, 3) for x in size]}")


if __name__ == "__main__":
    main()
