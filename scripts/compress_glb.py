"""compress_glb.py —— 把很大的 GLB 压成 PowerPoint 能放的大小（约 10 MB）。

做三件事：
  1. 把节点上的缩放/旋转/平移“烤”进顶点（否则压完形状会变）。
  2. 合并相邻顶点减面（按 位置 + UV + 法线朝向 聚类，不会把贴图接缝撕开）。
  3. 贴图转 JPEG 并缩小（主色贴图最大 2048，其余最大 1024）。
并去掉 PowerPoint 不认的材质扩展（如 KHR_materials_volume），把模型挪到正中心。

用法（先 file 运行本文件把函数载入，再在 code 里调用）：
    compress(SRC, OUT)                      # 默认 17 万顶点、不超过 14.5 MB
    compress(SRC, OUT, target_verts=120000)  # 想更小时
    compress(SRC, OUT, normalize_to=1.0)     # 把模型缩放到外接球半径 1（单位是毫米的小模型、零件名字多的模型，建议加上）
零件名字：每个网格块的名字（节点名）存在 primitive 的 extras.part 里，prep_scene 用它按名字找零件。
没有贴图的模型（颜色直接涂在材质上）也能处理。
返回字典：mb_before / mb_after / verts_before / verts_after / R（外接球半径）/ instances
文件在用户电脑上且很大（>50MB）时，用 run_python_on_device_with_write 运行：
把本文件内容 + 调用语句一起作为 code 传入，路径用设备上的真实路径。
"""
import os, struct, json, io, time
import numpy as np
from PIL import Image

_CT = {5120: 'b', 5121: 'B', 5122: 'h', 5123: 'H', 5125: 'I', 5126: 'f'}
_NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def _load(path):
    d = open(path, 'rb').read()
    if d[:4] != b'glTF':
        raise ValueError('不是 GLB 文件（.gltf 请先转成 .glb）')
    clen, _ = struct.unpack('<II', d[12:20])
    j = json.loads(d[20:20 + clen]); o = 20 + clen
    blen, _ = struct.unpack('<II', d[o:o + 8])
    return j, d[o + 8:o + 8 + blen]


def _read_acc(j, b, i):
    a = j['accessors'][i]; bv = j['bufferViews'][a['bufferView']]
    n = _NC[a['type']]; dt = np.dtype('<' + _CT[a['componentType']])
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0); stride = bv.get('byteStride', 0)
    if stride and stride != dt.itemsize * n:
        raw = np.frombuffer(b, dtype=np.uint8, count=(a['count'] - 1) * stride + dt.itemsize * n, offset=off)
        arr = np.lib.stride_tricks.as_strided(raw, shape=(a['count'], dt.itemsize * n), strides=(stride, 1)).copy().view(dt).reshape(a['count'], n)
    else:
        arr = np.frombuffer(b, dtype=dt, count=a['count'] * n, offset=off).reshape(a['count'], n)
    if a.get('normalized') and a['componentType'] != 5126:
        arr = arr.astype(np.float32) / float(np.iinfo(dt).max)
    return arr


def _image(j, b, i):
    im = j['images'][i]
    if 'bufferView' not in im:
        raise ValueError('贴图不在文件内部（外链 uri），请先用 Blender 或 Meshy 重新导出为单个 GLB')
    bv = j['bufferViews'][im['bufferView']]
    o = bv.get('byteOffset', 0)
    return Image.open(io.BytesIO(b[o:o + bv['byteLength']]))


def _trs_matrix(n):
    if 'matrix' in n:
        return np.array(n['matrix'], float).reshape(4, 4).T          # glTF 是列优先
    t = n.get('translation', [0, 0, 0]); x, y, z, w = n.get('rotation', [0, 0, 0, 1]); s = n.get('scale', [1, 1, 1])
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    M = np.eye(4); M[:3, :3] = R * np.array(s); M[:3, 3] = t
    return M


def _mesh_instances(j):
    out = []
    def walk(i, parent):
        n = j['nodes'][i]; M = parent @ _trs_matrix(n)
        if 'mesh' in n: out.append((n['mesh'], M, n.get('name') or j['meshes'][n['mesh']].get('name') or f'node{i}'))
        for c in n.get('children', []): walk(c, M)
    for r in j['scenes'][j.get('scene', 0)]['nodes']: walk(r, np.eye(4))
    return out


def _vertex_normals(P, T):
    n = np.zeros_like(P); f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    for k in range(3): np.add.at(n, T[:, k], f)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def _cluster(P, N, UV, T, target):
    """顶点聚类减面。key = 位置格子 + UV 格子 + 法线所在象限，所以不会把贴图接缝/硬边合并掉。"""
    if len(P) <= target:
        return P.astype(np.float32), N.astype(np.float32), UV.astype(np.float32), T.astype(np.uint32)
    mn = P.min(0); ext = max(float((P.max(0) - mn).max()), 1e-9)
    sgn = ((N > 0) * np.array([1, 2, 4])).sum(1).astype(np.int64)
    uvc = np.floor(UV * 256).astype(np.int64); uvc = np.clip(uvc - uvc.min(0), 0, 2047)
    def key(c):
        q = np.clip(np.floor((P - mn) / c).astype(np.int64), 0, 2047)
        return ((((q[:, 0] * 2048 + q[:, 1]) * 2048 + q[:, 2]) * 2048 + uvc[:, 0]) * 2048 + uvc[:, 1]) * 8 + sgn
    lo, hi = ext / 2040.0, ext / 6.0
    for _ in range(11):                       # 二分找格子大小，使聚类后顶点数≈target
        c = (lo * hi) ** 0.5
        if len(np.unique(key(c))) > target: lo = c
        else: hi = c
    u, inv = np.unique(key(hi), return_inverse=True); k = len(u)
    cnt = np.bincount(inv, minlength=k).astype(np.float64)
    def mean(A): return np.column_stack([np.bincount(inv, weights=A[:, d], minlength=k) for d in range(A.shape[1])]) / cnt[:, None]
    P2 = mean(P).astype(np.float32)
    N2 = mean(N); N2 = (N2 / np.maximum(np.linalg.norm(N2, axis=1, keepdims=True), 1e-9)).astype(np.float32)
    UV2 = mean(UV).astype(np.float32)
    T2 = inv[T]; keep = (T2[:, 0] != T2[:, 1]) & (T2[:, 1] != T2[:, 2]) & (T2[:, 0] != T2[:, 2]); T2 = T2[keep]
    used, inv2 = np.unique(T2.ravel(), return_inverse=True)
    return P2[used], N2[used], UV2[used], inv2.reshape(-1, 3).astype(np.uint32)


def _strip_ext(o):
    if isinstance(o, dict):
        o.pop('extensions', None)
        for v in o.values(): _strip_ext(v)
    elif isinstance(o, list):
        for v in o: _strip_ext(v)


def compress(src, out, target_verts=170000, max_mb=14.5, base_tex=2048, other_tex=1024, quality=88, normalize_to=None):
    t0 = time.time(); j, b = _load(src)
    # 1) 判断每张贴图的角色：主色 / 其他（法线、金属粗糙度）
    roles = {}
    for m in j.get('materials', []):
        pb = m.get('pbrMetallicRoughness', {})
        for ref, role in [(pb.get('baseColorTexture'), 'base'), (m.get('emissiveTexture'), 'base'),
                          (pb.get('metallicRoughnessTexture'), 'other'), (m.get('normalTexture'), 'other'), (m.get('occlusionTexture'), 'other')]:
            if ref is not None: roles[j['textures'][ref['index']]['source']] = role
    # 2) 贴图缩小；带透明的保留 PNG
    imgs = []
    for i in range(len(j.get('images', []))):
        im = _image(j, b, i); role = roles.get(i, 'other'); lim = base_tex if role == 'base' else other_tex
        if max(im.size) > lim:
            s = lim / max(im.size); im = im.resize((max(1, int(im.size[0] * s)), max(1, int(im.size[1] * s))), Image.LANCZOS)
        bio = io.BytesIO()
        if im.mode in ('RGBA', 'LA') and np.asarray(im.getchannel('A')).min() < 250:
            im.convert('RGBA').save(bio, 'PNG', optimize=True); imgs.append((bio.getvalue(), 'image/png'))
        else:
            im.convert('RGB').save(bio, 'JPEG', quality=quality if role == 'base' else 90, optimize=True); imgs.append((bio.getvalue(), 'image/jpeg'))
    # 3) 取出所有网格，并把节点变换烤进顶点
    prims = []; v_before = 0
    for mi, M, nm in _mesh_instances(j):
        for pr in j['meshes'][mi]['primitives']:
            if pr.get('mode', 4) != 4: continue
            at = pr['attributes']
            P = _read_acc(j, b, at['POSITION']).astype(np.float64)
            T = (_read_acc(j, b, pr['indices']).astype(np.int64).reshape(-1, 3) if 'indices' in pr else np.arange(len(P)).reshape(-1, 3))
            N = _read_acc(j, b, at['NORMAL']).astype(np.float64) if 'NORMAL' in at else _vertex_normals(P, T)
            UV = _read_acc(j, b, at['TEXCOORD_0']).astype(np.float32) if 'TEXCOORD_0' in at else np.zeros((len(P), 2), np.float32)
            P = P @ M[:3, :3].T + M[:3, 3]
            N = N @ np.linalg.inv(M[:3, :3]); N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
            prims.append((pr.get('material'), P.astype(np.float32), N.astype(np.float32), UV, T, nm, 'TEXCOORD_0' in at)); v_before += len(P)
    if not prims: raise ValueError('没有找到三角形网格')
    tot = sum(len(p[1]) for p in prims); tgt = target_verts
    for attempt in range(5):
        res = [_cluster(p[1], p[2], p[3], p[4], max(500, int(tgt * len(p[1]) / tot))) for p in prims]
        allp = np.concatenate([r[0] for r in res]); ctr = ((allp.min(0) + allp.max(0)) / 2).astype(np.float32)
        R0 = float(np.linalg.norm(allp - ctr, axis=1).max()); sc = (normalize_to / R0) if normalize_to else 1.0     # normalize_to=1.0：把模型缩放到外接球半径 1（单位是毫米的小模型必用）
        nj = {'asset': {'version': '2.0', 'generator': 'glb-3d-courseware'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0}],
              'meshes': [{'primitives': []}], 'materials': json.loads(json.dumps(j.get('materials', []))),
              'textures': j.get('textures', []), 'samplers': j.get('samplers', []), 'images': [], 'accessors': [], 'bufferViews': [], 'buffers': [{'byteLength': 0}]}
        _strip_ext(nj['materials']); _strip_ext(nj['textures'])
        blob = bytearray()
        def add(data, tg=None):
            while len(blob) % 4: blob.append(0)
            bv = {'buffer': 0, 'byteOffset': len(blob), 'byteLength': len(data)}
            if tg: bv['target'] = tg
            blob.extend(data); nj['bufferViews'].append(bv); return len(nj['bufferViews']) - 1
        def acc(arr, ct, typ, tg, mm=False):
            a = {'bufferView': add(arr.tobytes(), tg), 'componentType': ct, 'count': int(len(arr)), 'type': typ}
            if mm: a['min'] = arr.min(0).astype(float).tolist(); a['max'] = arr.max(0).astype(float).tolist()
            nj['accessors'].append(a); return len(nj['accessors']) - 1
        for (mat, _a, _b, _c, _d, nm, has_uv), (P2, N2, UV2, T2) in zip(prims, res):
            P2 = ((P2 - ctr) * sc).astype(np.float32)
            att = {'POSITION': acc(P2, 5126, 'VEC3', 34962, True), 'NORMAL': acc(N2, 5126, 'VEC3', 34962)}
            if has_uv: att['TEXCOORD_0'] = acc(UV2, 5126, 'VEC2', 34962)
            npr = {'attributes': att, 'indices': acc(T2.ravel().astype(np.uint32), 5125, 'SCALAR', 34963), 'mode': 4, 'extras': {'part': nm}}   # 零件名字留在 extras 里
            if mat is not None: npr['material'] = mat
            nj['meshes'][0]['primitives'].append(npr)
        for data, mime in imgs: nj['images'].append({'mimeType': mime, 'bufferView': add(data)})
        for k_ in ('textures', 'samplers', 'images'):          # 没有贴图的模型：空数组不合 glTF 规范，删掉
            if not nj[k_]: del nj[k_]
        while len(blob) % 4: blob.append(0)
        nj['buffers'][0]['byteLength'] = len(blob)
        js = json.dumps(nj, separators=(',', ':')).encode()
        while len(js) % 4: js += b' '
        data = (struct.pack('<4sII', b'glTF', 2, 12 + 8 + len(js) + 8 + len(blob)) + struct.pack('<II', len(js), 0x4E4F534A) + js
                + struct.pack('<II', len(blob), 0x004E4942) + bytes(blob))
        mb = len(data) / 1e6
        if mb <= max_mb: break
        tgt = int(tgt * 0.8)                   # 还是太大：再少一点面
    open(out, 'wb').write(data)
    R = float(np.linalg.norm(allp - ctr, axis=1).max()) * sc
    rep = dict(file=os.path.basename(src), mb_before=round(os.path.getsize(src) / 1e6, 1), mb_after=round(mb, 1),
               verts_before=v_before, verts_after=int(sum(len(r[0]) for r in res)), R=round(R, 3),
               instances=len(_mesh_instances(j)), primitives=len(prims), secs=round(time.time() - t0, 1))
    print(rep)
    return rep
