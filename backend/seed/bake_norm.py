# -*- coding: utf-8 -*-
"""把 GLB 根节点的缩放/位移烘焙，使模型归一化到统一高度、底部贴 y=0、水平居中。
只改 GLB 的 JSON chunk（节点 TRS），几何与贴图二进制原样保留。
"""
import json
import struct

BASE = 'D:/yuanyuzhou qimo/first/backend/static/models/'
# 每件：文件名、目标高度、原始 three.js 实测包围盒(size xyz, center xyz, minY)
ITEMS = {
    'E01_maya_merit': dict(h=1.75, size=1586.474, cx=-59.119, cy=773.607, cz=-57.292, minY=-19.630),
    'E02_amenhotep_iii': dict(h=1.55, size=167.621, cx=51.552, cy=15.596, cz=-3.945, minY=-68.215),
    'E03_pyramidion': dict(h=0.95, size=0.888, cx=0.017, cy=0.428, cz=-0.010, minY=-0.015),
    'E04_sekhmet': dict(h=1.5, size=0.780, cx=-0.463, cy=0.826, cz=-4.479, minY=0.437),
    'E05_thoth_baboon': dict(h=1.35, size=8.069, cx=-3.291, cy=0.701, cz=-16.004, minY=-3.334),
}


def read_glb(path):
    with open(path, 'rb') as f:
        data = f.read()
    magic, version, total = struct.unpack_from('<III', data, 0)
    assert magic == 0x46546C67, 'not glb'
    jlen, jtype = struct.unpack_from('<II', data, 12)
    assert jtype == 0x4E4F534A, 'no json chunk'
    js = data[20:20 + jlen].decode('utf-8').rstrip(' ')
    g = json.loads(js)
    bin_off = 20 + jlen
    blen, btype = struct.unpack_from('<II', data, bin_off)
    bin_chunk = data[bin_off + 8:bin_off + 8 + blen]
    return g, bin_chunk


def write_glb(path, g, bin_chunk):
    js = json.dumps(g, ensure_ascii=False, separators=(',', ':'))
    js_bytes = js.encode('utf-8')
    # JSON chunk 用空格补齐到 4 字节
    pad = (4 - len(js_bytes) % 4) % 4
    js_bytes += b' ' * pad
    bin_pad = (4 - len(bin_chunk) % 4) % 4
    bin_chunk_padded = bin_chunk + b'\x00' * bin_pad
    total = 12 + 8 + len(js_bytes) + 8 + len(bin_chunk_padded)
    out = bytearray()
    out += struct.pack('<III', 0x46546C67, 2, total)
    out += struct.pack('<II', len(js_bytes), 0x4E4F534A) + js_bytes
    out += struct.pack('<II', len(bin_chunk_padded), 0x004E4942) + bin_chunk_padded
    with open(path, 'wb') as f:
        f.write(out)


for name, d in ITEMS.items():
    path = BASE + name + '.glb'
    g, bin_chunk = read_glb(path)
    k = d['h'] / d['size']                       # 目标缩放系数（相对当前整体）
    roots = g['scenes'][g.get('scene', 0)]['nodes']
    for ri in roots:
        n = g['nodes'][ri]
        old_s = n.get('scale', [1, 1, 1])
        old_t = n.get('translation', [0, 0, 0])
        # 当前根节点整体缩放约为 old_s[0]；把 k 烘焙进 scale
        new_scale = [old_s[i] * k for i in range(3)]
        # 位移：缩放后让包围盒底部落到 0、中心水平归零
        # 新位移 = (原位移 - 原中心)*k + 目标中心(0, h/2, 0)
        # 统一公式：新世界 = k*p_world + delta, delta=(-k*cx, -k*minY, -k*cz)
        # 新 translation = delta + k*old_t
        tx = k * (old_t[0] - d['cx'])
        ty = k * (old_t[1] - d['minY'])
        tz = k * (old_t[2] - d['cz'])
        n['scale'] = new_scale
        n['translation'] = [tx, ty, tz]
    write_glb(path, g, bin_chunk)
    print(name, '| k=%.6f' % k, '| newScale=', [round(x, 5) for x in g['nodes'][roots[0]]['scale']],
          '| newTrans=', [round(x, 4) for x in g['nodes'][roots[0]]['translation']])
