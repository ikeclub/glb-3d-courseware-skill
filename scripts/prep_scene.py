"""prep_scene.py —— 给 3D 课件摆视角、算每页镜头、画每页的“预览图”。

两个入口（先用 file 运行本文件，再在 code 里调用）：
  scan_colors('tmp/model.glb')      # 第一步：看模型里有哪些颜色块、各在哪儿，并出三视图 tmp/views.png
  suggest_types(n)                  # 想做 n 页时，先看建议的版式安排（任意页数，2–15 页）
  check_deck('<work_dir>/deck.json')  # 写完 deck.json 先检查：页数、版式、卡片数量、颜色名、相邻镜头
  prepare('<work_dir>/deck.json')   # 第二步：按 deck.json 摆视角 + 算镜头 + 出预览图
  prepare('<work_dir>/deck.json', pages=[1,2,3,4,5,6])   # 页数多、怕超时：分批出预览图（算镜头每次都全算，很快）

prepare 会在 work_dir 里写出：
  model-face.glb   把“默认视角”烤进模型（切面/正面朝向镜头）
  cams.json        每页镜头（相机位置、旋转），给 embed_3d_morph.py 用
  model_1.png …    每页的预览图（透明底）。放映软件没渲染 3D 时显示它，也用来做版面检查
  tmp/deck_pages.png  所有页预览拼图，用 file_read_image 看一眼

deck.json 里与本脚本有关的字段：
  glb: 压缩后的模型路径           view_rot: [ax, ay] 默认视角（度）
  features: { 名字: {part:"零件名里的字"或[…], hue:[低,高], sat_min, sat_max, val_min, val_max, where:{x/y/z:[min,max]}} }
            —— part：按零件名字找（模型由很多有名字的零件拼成时最准，名字不分大小写、写一部分就行；scan_colors 会列出所有零件）
            —— 用颜色找结构（比如岩浆=红橙、湖=蓝）。where 里的坐标是“原始模型坐标”
  slides[i].camera: { target, half, rot, offset }
     target: "whole"（整体）| "feature:名字" | "mid:名字1,名字2" | [x,y,z]（烤好视角后的坐标）
     half  : 画面半宽（模型单位，越小越近）。whole 时自动算，可省略
     rot   : [ax, ay] 本页相对默认视角再转多少度
     offset: [dx,dy,dz] 在目标点上再平移
"""
import struct, json, io, os, math
import numpy as np
from PIL import Image, ImageDraw


import time

# 每种版式允许的数量范围、默认模型位置（deck_template.js、make_backgrounds.py 用同一套约定）
TYPE_RULES = {
    'cover':    dict(key=None,    lo=0, hi=0, side='right'),
    'overview': dict(key='cards', lo=2, hi=6, side='center'),
    'detail':   dict(key='cards', lo=1, hi=4, side='right'),
    'steps':    dict(key='steps', lo=2, hi=4, side='left'),
    'summary':  dict(key='rows',  lo=2, hi=4, side='right'),
}
# 没写 camera 的页，按页序轮流换一个“看整体”的角度，保证相邻页不一样
_ROT_CYCLE = [[0, 0], [3, -12], [-3, 10], [2, 18], [-2, -18], [4, 6]]


def _p(rel):
    return rel if os.path.isabs(rel) else f"{WORKSPACE_DIR}/{rel}"


def suggest_types(n):
    """按页数给出建议的版式安排。想讲几个重点结构，就把 detail/steps 页留给它们。"""
    if n < 2: raise ValueError('至少 2 页（平滑过渡要有“前一页”和“后一页”）')
    if n > 15: raise ValueError('超过 15 页建议拆成两份课件，否则一份文件里的预览图和背景会很大')
    if n == 2: t = ['cover', 'summary']
    elif n == 3: t = ['cover', 'detail', 'summary']
    elif n == 4: t = ['cover', 'overview', 'detail', 'summary']
    else:                                        # 中间页：局部讲解（detail）和过程（steps）交替；steps 只在内容真是“先后步骤”时才用，否则全用 detail
        mid = [('detail' if k % 2 == 0 else 'steps') for k in range(n - 3)]
        t = ['cover', 'overview'] + mid + ['summary']
    sides, prev = [], 'right'
    for x in t:
        side = TYPE_RULES[x]['side']
        if x == 'detail': side = 'left' if prev == 'right' else 'right'      # 模型左右交替：前一页在右，这页放左；否则放右
        sides.append(side); prev = side
    for i, (x, sd) in enumerate(zip(t, sides), 1):
        print(f'第{i}页  {x:9s} model_side={sd}')
    return list(zip(t, sides))


def check_deck(deck_rel):
    """写完 deck.json 先检查一遍，把会让版面出界或没动画的问题提前挡住。有错误会抛出异常。"""
    deck = json.load(open(_p(deck_rel), encoding='utf8')); errs, warns = [], []
    sl = deck['slides']; n = len(sl)
    if n < 2 or n > 15: errs.append(f'页数 {n}：需要 2–15 页')
    colors = deck.get('colors', {})
    for i, x in enumerate(sl, 1):
        t = x.get('type'); r = TYPE_RULES.get(t)
        if not r: errs.append(f'第{i}页：版式 {t} 不认识（可选 {list(TYPE_RULES)}）'); continue
        if t == 'cover' and i != 1: warns.append(f'第{i}页：封面一般放第 1 页')
        if t == 'cover' and len(x.get('title', '')) * x.get('title_size', 44) / 72.0 > 4.6: warns.append(f'第{i}页：封面标题“{x.get("title")}”在 {x.get("title_size", 44)} 号字下放不下一行，请加 title_size（{int(4.6 * 72 / max(1, len(x.get("title", ""))))} 以内）')
        if r['key']:
            items = x.get(r['key'], [])
            if not (r['lo'] <= len(items) <= r['hi']): errs.append(f'第{i}页 {t}：{r["key"]} 有 {len(items)} 个，需要 {r["lo"]}–{r["hi"]} 个')
            if t == 'detail' and x.get('note') and len(items) > 3: errs.append(f'第{i}页 detail：有 note 时卡片最多 3 张')
            for it in items:
                c = it.get('c')
                if c and c not in colors and len(c) != 6: errs.append(f'第{i}页：颜色名 {c} 不在 colors 里')
                if len(it.get('name', '')) > 8: warns.append(f'第{i}页：标题“{it.get("name")}”超过 8 个字，可能换行')
                if len(it.get('desc', '')) > 20: warns.append(f'第{i}页：说明“{it.get("desc")[:10]}…”超过 20 个字，可能换行出界')
        if t != 'cover' and not x.get('title'): errs.append(f'第{i}页：缺 title')
        side = x.get('model_side') or r['side']
        if t in ('overview', 'steps', 'summary', 'cover') and x.get('model_side') and x['model_side'] != r['side']:
            warns.append(f'第{i}页 {t}：模型位置固定为 {r["side"]}，model_side={x["model_side"]} 会被忽略（背景光晕按 model_side 画，请保持一致）')
    feats = set(deck.get('features', {}))
    for i, x in enumerate(sl, 1):
        tg = (x.get('camera') or {}).get('target')
        if isinstance(tg, str) and tg.startswith('feature:') and tg[8:] not in feats: errs.append(f'第{i}页：镜头目标 {tg} 没在 features 里定义')
        if isinstance(tg, str) and tg.startswith('mid:'):
            for nm in tg[4:].split(','):
                if nm not in feats: errs.append(f'第{i}页：镜头目标里的 {nm} 没在 features 里定义')
    for i in range(n - 1):
        a, b = sl[i].get('camera') or {}, sl[i + 1].get('camera') or {}
        if a and b and a == b: warns.append(f'第{i + 1}页和第{i + 2}页镜头完全一样，切页时看不出动作')
    for m in warns: print('提醒：', m)
    if errs:
        for m in errs: print('错误：', m)
        raise ValueError('deck.json 有 %d 处错误，先改好再继续' % len(errs))
    print(f'deck.json 检查通过：{n} 页，{len(warns)} 条提醒')
    return True


def _load(path):
    d = open(path, 'rb').read()
    clen, _ = struct.unpack('<II', d[12:20]); j = json.loads(d[20:20 + clen]); o = 20 + clen
    blen, _ = struct.unpack('<II', d[o:o + 8]); return j, bytearray(d[o + 8:o + 8 + blen])


def _loc(j, i):
    a = j['accessors'][i]; bv = j['bufferViews'][a['bufferView']]
    return a, bv.get('byteOffset', 0) + a.get('byteOffset', 0)


def _rd(j, B, i, n, dt):
    a, o = _loc(j, i)
    return np.frombuffer(bytes(B[o:o + a['count'] * n * np.dtype(dt).itemsize]), dtype=dt).reshape(-1, n).copy()


def _tex_img(j, B, src):
    bv = j['bufferViews'][j['images'][src]['bufferView']]; o = bv.get('byteOffset', 0)
    return np.asarray(Image.open(io.BytesIO(bytes(B[o:o + bv['byteLength']]))).convert('RGB'))


def _base_texture(j, B):
    m = j['materials'][0]
    idx = m['pbrMetallicRoughness']['baseColorTexture']['index']
    return _tex_img(j, B, j['textures'][idx]['source'])


def _colors(j, B, UV, ats=None):
    """每个顶点的颜色（0–255）。有贴图就取贴图；没贴图（颜色直接涂在材质上）就用材质的 baseColorFactor。"""
    if ats is None:
        tex = _base_texture(j, B); H, W, _ = tex.shape
        return tex[np.clip((np.mod(UV[:, 1], 1) * H).astype(int), 0, H - 1), np.clip((np.mod(UV[:, 0], 1) * W).astype(int), 0, W - 1)].astype(np.float64)
    out = np.zeros((len(UV), 3)); k0 = 0; cache = {}
    for a in ats:
        n = a['_n']; mi = a.get('_mat'); m = j['materials'][mi] if (mi is not None and j.get('materials')) else {}
        pb = m.get('pbrMetallicRoughness', {}); bt = pb.get('baseColorTexture')
        if bt is not None and j.get('images'):
            src = j['textures'][bt['index']]['source']
            if src not in cache: cache[src] = _tex_img(j, B, src)
            tex = cache[src]; H, W, _ = tex.shape; uv = UV[k0:k0 + n]
            out[k0:k0 + n] = tex[np.clip((np.mod(uv[:, 1], 1) * H).astype(int), 0, H - 1), np.clip((np.mod(uv[:, 0], 1) * W).astype(int), 0, W - 1)]
        else:
            f = np.array(pb.get('baseColorFactor', [1, 1, 1, 1])[:3], float)
            out[k0:k0 + n] = (np.clip(f, 0, 1) ** (1 / 2.2)) * 255.0           # 材质颜色是线性的，转成屏幕上看到的颜色
        k0 += n
    return out


def _alpha(j, ats):
    """每个顶点的不透明度：材质是 BLEND（玻璃之类）就取 baseColorFactor 的第 4 个数，否则 1。"""
    out = np.ones(sum(a['_n'] for a in ats)); k0 = 0
    for a in ats:
        n = a['_n']; mi = a.get('_mat')
        if mi is not None and j.get('materials'):
            m = j['materials'][mi]
            if m.get('alphaMode') == 'BLEND': out[k0:k0 + n] = m.get('pbrMetallicRoughness', {}).get('baseColorFactor', [1, 1, 1, 1])[3]
        k0 += n
    return out


def _hsv(col):
    c = col / 255.0; mx = c.max(1); mn = c.min(1); sat = (mx - mn) / np.maximum(mx, 1e-6)
    r, g, b = c.T; dl = np.maximum(mx - mn, 1e-6)
    hue = np.where(mx == r, ((g - b) / dl) % 6, np.where(mx == g, (b - r) / dl + 2, (r - g) / dl + 4)) * 60
    return hue, sat, mx


def _verts(j, B):
    """读出模型里所有网格块（一个模型常由很多块拼成，例如神经元 17 块），合并成一份顶点/三角形。
    返回的 at 是“每块一个 dict”的列表（含 POSITION/NORMAL 的 accessor 序号），写回时按块切片。"""
    Ps, Ns, UVs, Ts, ats, off = [], [], [], [], [], 0
    for mesh in j['meshes']:
        for pr in mesh['primitives']:
            if pr.get('mode', 4) != 4: continue
            at = pr['attributes']
            P = _rd(j, B, at['POSITION'], 3, '<f4').astype(np.float64); N = _rd(j, B, at['NORMAL'], 3, '<f4').astype(np.float64)
            UV = _rd(j, B, at['TEXCOORD_0'], 2, '<f4') if 'TEXCOORD_0' in at else np.zeros((len(P), 2), np.float32)
            T = _rd(j, B, pr['indices'], 1, '<u4').reshape(-1, 3).astype(np.int64) + off
            Ps.append(P); Ns.append(N); UVs.append(UV); Ts.append(T)
            ats.append(dict(at, _n=len(P), _name=(pr.get('extras') or {}).get('part', ''), _mat=pr.get('material'))); off += len(P)
    return j['meshes'][0]['primitives'][0], ats, np.concatenate(Ps), np.concatenate(Ns), np.concatenate(UVs), np.concatenate(Ts)


def Rx(a):
    c, s = math.cos(a), math.sin(a); return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def Ry(a):
    c, s = math.cos(a), math.sin(a); return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def Rxy(ax, ay):
    return Rx(math.radians(ax)) @ Ry(math.radians(ay))


def scan_colors(glb, out_png='tmp/views.png'):
    """按色相分块，打印每块的点数和位置；再画 顶视/正视/侧视 三张图（看哪边朝前、切面在哪）。"""
    j, B = _load(_p(glb)); pr, at, P, N, UV, T = _verts(j, B); col = _colors(j, B, UV, at)
    hue, sat, val = _hsv(col)
    if any(a['_name'] for a in at):                                  # 有零件名字：列出每个零件的位置和大小
        print('零件表（名字 | 顶点数 | 中心 | 大小）')
        k0 = 0
        for a in at:
            Q = P[k0:k0 + a['_n']]; k0 += a['_n']
            print(f"  {a['_name'][:34]:34s} | {a['_n']:5d} | {Q.mean(0).round(2).tolist()} | {(Q.max(0) - Q.min(0)).round(2).tolist()}")
    print('顶点数', len(P), '包围盒', P.min(0).round(2).tolist(), P.max(0).round(2).tolist())
    rows = []
    cls = [(f'色相{lo}-{lo + 30}°', (hue >= lo) & (hue < lo + 30) & (sat > 0.25) & (val > 0.25)) for lo in range(0, 360, 30)]
    cls += [('偏白/灰亮', (sat < 0.15) & (val > 0.7)), ('偏暗/黑', val < 0.25)]
    for name, m in cls:
        if m.sum() < 50: continue
        Q = P[m]; rows.append((int(m.sum()), name, Q.mean(0).round(2).tolist(), np.percentile(Q, 5, axis=0).round(2).tolist(), np.percentile(Q, 95, axis=0).round(2).tolist()))
    for r in sorted(rows, reverse=True): print(r)
    size = 520
    def splat(a, b_, depth_axis):
        Q = P[:, [a, b_]]; mn = Q.min(0); mx = Q.max(0); s = (size - 16) / float((mx - mn).max())
        x = ((Q[:, 0] - (mn[0] + mx[0]) / 2) * s + size / 2).astype(int); y = (size / 2 - (Q[:, 1] - (mn[1] + mx[1]) / 2) * s).astype(int)
        o = np.argsort(P[:, depth_axis]); im = np.full((size, size, 3), 245, np.uint8)
        for dx in (0, 1):
            for dy in (0, 1): im[np.clip(y[o] + dy, 0, size - 1), np.clip(x[o] + dx, 0, size - 1)] = col[o].astype(np.uint8)
        return Image.fromarray(im)
    sheet = Image.new('RGB', (size * 3, size), (255, 255, 255))
    sheet.paste(splat(0, 2, 1), (0, 0)); sheet.paste(splat(0, 1, 2), (size, 0)); sheet.paste(splat(2, 1, 0), (size * 2, 0))
    ImageDraw.Draw(sheet).text((8, 8), 'top (x,z)   |   front (x,y)   |   side (z,y)', fill=(0, 0, 0))
    sheet.save(_p(out_png)); print('三视图已存：', out_png)


def prepare(deck_rel, pages=None):
    """pages=None 渲染全部预览图；pages=[1,2,3] 只渲染这几页（页数多时分批，避免超时）。镜头每次都全部重算。"""
    check_deck(deck_rel)
    deck = json.load(open(_p(deck_rel), encoding='utf8')); D = _p(deck['work_dir']); os.makedirs(D, exist_ok=True)
    j, B = _load(_p(deck['glb'])); pr, at, P, N, UV, T = _verts(j, B); col = _colors(j, B, UV, at); alpha_v = _alpha(j, at)
    hue, sat, val = _hsv(col)
    part_names = [a['_name'] for a in at]; part_of = np.repeat(np.arange(len(at)), [a['_n'] for a in at])
    # —— 用零件名字、颜色找结构（原始坐标）——
    feat_o = {}
    for name, sp in deck.get('features', {}).items():
        h0, h1 = sp.get('hue', [0, 360])
        m = ((hue >= h0) & (hue <= h1)) if h0 <= h1 else ((hue >= h0) | (hue <= h1))
        if 'part' in sp:
            keys = [sp['part']] if isinstance(sp['part'], str) else list(sp['part'])
            ok = np.array([any(k.lower() in nm.lower() for k in keys) for nm in part_names]); m = m & ok[part_of]
        m &= (sat >= sp.get('sat_min', 0)) & (sat <= sp.get('sat_max', 1)) & (val >= sp.get('val_min', 0)) & (val <= sp.get('val_max', 1))
        for ax, k in enumerate('xyz'):
            if k in sp.get('where', {}): lo, hi = sp['where'][k]; m &= (P[:, ax] >= lo) & (P[:, ax] <= hi)
        if m.sum() < 5: print(f'！特征 {name} 只找到 {int(m.sum())} 个点，请放宽颜色范围、检查 part 名字或 where'); feat_o[name] = np.zeros(3)
        else: feat_o[name] = P[m].mean(0); print(f'特征 {name}: {int(m.sum())} 点, 位置 {feat_o[name].round(2).tolist()}')
    # —— 烤默认视角，并居中 ——
    R0 = Rxy(*deck.get('view_rot', [0, 0]))
    P1 = P @ R0.T; N1 = N @ R0.T; ctr = (P1.min(0) + P1.max(0)) / 2; P1 = P1 - ctr
    N1 = N1 / np.maximum(np.linalg.norm(N1, axis=1, keepdims=True), 1e-9)
    feat = {k: R0 @ v - ctr for k, v in feat_o.items()}
    Rm = float(np.linalg.norm(P1, axis=1).max())
    k0 = 0                                               # 按块把烤好视角的顶点写回去
    for at_ in at:
        n_ = at_['_n']
        a, o = _loc(j, at_['POSITION']); B[o:o + n_ * 12] = P1[k0:k0 + n_].astype('<f4').tobytes(); a['min'] = P1[k0:k0 + n_].min(0).tolist(); a['max'] = P1[k0:k0 + n_].max(0).tolist()
        a, o = _loc(j, at_['NORMAL']); B[o:o + n_ * 12] = N1[k0:k0 + n_].astype('<f4').tobytes()
        k0 += n_
    js = json.dumps(j, separators=(',', ':')).encode()
    while len(js) % 4: js += b' '
    open(f"{D}/model-face.glb", 'wb').write(struct.pack('<4sII', b'glTF', 2, 12 + 8 + len(js) + 8 + len(B)) + struct.pack('<II', len(js), 0x4E4F534A) + js
                                           + struct.pack('<II', len(B), 0x004E4942) + bytes(B))
    # —— 相机（1 米 = 36,000,000 单位；模型外接球半径定为 0.1 米；fov=45°）——
    S = 0.1 / Rm * 36_000_000; TAN = 0.41421356

    def project(Pw, cam):
        Pr = Pw @ Rxy(cam['ax'], cam['ay']).T
        cx, cy, cz = cam['px'] / S, cam['py'] / S, cam['z'] / S
        dep = cz - Pr[:, 2]
        return Pr, (Pr[:, 0] - cx) / (dep * TAN), (Pr[:, 1] - cy) / (dep * TAN), dep

    def mk(target, half, rot):
        t = Rxy(*rot) @ np.array(target, float); dist = half * S / TAN
        return dict(px=int(t[0] * S), py=int(t[1] * S), z=int(dist + t[2] * S), ax=float(rot[0]), ay=float(rot[1]), az=0.0, half=float(half))

    def fit_whole(rot):
        for h in np.arange(0.2, 3.0, 0.02):          # 从很近开始找，所以大小模型都能自动“刚好装下”
            cam = mk((0, 0, 0), h, rot); _, X, Y, _ = project(P1, cam)
            if max(np.abs(X).max(), np.abs(Y).max()) <= 0.97: return cam
        return mk((0, 0, 0), 2.9, rot)

    cams = []
    for k, sl in enumerate(deck['slides']):
        c = sl.get('camera') or {'target': 'whole', 'rot': _ROT_CYCLE[k % len(_ROT_CYCLE)]}; rot = c.get('rot', [0, 0]); tg = c.get('target', 'whole')
        if tg == 'whole': cam = fit_whole(rot) if 'half' not in c else mk((0, 0, 0), c['half'], rot)
        else:
            if isinstance(tg, str) and tg.startswith('feature:'): t = feat[tg[8:]]
            elif isinstance(tg, str) and tg.startswith('mid:'): t = np.mean([feat[n] for n in tg[4:].split(',')], axis=0)
            else: t = np.array(tg, float)
            cam = mk(t + np.array(c.get('offset', [0, 0, 0])), c.get('half', 1.0), rot)
        cams.append(cam); print('页', k + 1, cam)
    json.dump({'R': Rm, 'S': S, 'CAM': cams, 'feat': {k: v.tolist() for k, v in feat.items()}}, open(f"{D}/cams.json", 'w'))
    for k in range(len(cams) - 1):                      # 相邻两页镜头差太小，Morph 几乎看不出动作
        a, b = cams[k], cams[k + 1]
        diff = (abs(a['px'] - b['px']) + abs(a['py'] - b['py'])) / S + abs(a['half'] - b['half']) + (abs(a['ax'] - b['ax']) + abs(a['ay'] - b['ay'])) / 30.0
        if diff < 0.12: print(f'提醒：第{k + 1}页和第{k + 2}页镜头差别很小（{diff:.2f}），建议改 rot / half / target')

    # —— 每页预览图（透明底，简单平行光）——
    Lt = np.array([-0.45, 0.75, 0.55]); Lt /= np.linalg.norm(Lt)

    def render(cam, size=900, ss=2):
        Pr, X, Y, dep = project(P1, cam); Nr = N1 @ Rxy(cam['ax'], cam['ay']).T; Z = size * ss
        sx = (X * 0.5 + 0.5) * Z; sy = (0.5 - Y * 0.5) * Z; tp = np.stack([sx[T], sy[T]], -1); td = dep[T].mean(1)
        ok = (dep[T].min(1) > 0.05) & (tp[..., 0].max(1) > 0) & (tp[..., 0].min(1) < Z) & (tp[..., 1].max(1) > 0) & (tp[..., 1].min(1) < Z)
        tn = Nr[T].mean(1); tn /= np.maximum(np.linalg.norm(tn, axis=1, keepdims=True), 1e-9)
        inten = 0.42 + 0.62 * np.clip(tn @ Lt, 0, 1) + 0.10 * np.clip(np.abs(tn[:, 2]), 0, 1)
        tc = np.clip(col[T].mean(1) * inten[:, None] * 1.05, 0, 255).astype(np.uint8)
        ta = alpha_v[T].mean(1)                                   # 每个三角形的不透明度（玻璃很低）
        tcg = np.clip(col[T].mean(1) * 0.95, 0, 255).astype(np.uint8); tclg = tcg.tolist()      # 半透明零件不打光（统一颜色，避免玻璃上出现网格纹）
        idx = np.where(ok)[0]; idx = idx[np.argsort(-td[idx])]    # 远 → 近
        img = Image.new('RGBA', (Z, Z), (0, 0, 0, 0)); dr = ImageDraw.Draw(img); tpl = tp.tolist(); tcl = tc.tolist()
        if (ta[idx] < 0.99).any():                                # 有半透明零件：按深度分 40 层，每层先叠半透明、再画不透明
            dmin, dmax = td[idx].min(), td[idx].max(); nb = 40
            bins = np.minimum(((td[idx] - dmin) / max(dmax - dmin, 1e-9) * nb).astype(int), nb - 1)
            groups = [idx[bins == k] for k in range(nb - 1, -1, -1)]    # td 大 = 远，所以从大到小
            for g in groups:
                if not len(g): continue
                tr = g[ta[g] < 0.99]
                for av in np.unique(np.round(ta[tr] * 10) / 10):
                    sel = tr[np.round(ta[tr] * 10) / 10 == av]
                    layer = Image.new('RGBA', (Z, Z), (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
                    for i in sel:
                        q = tpl[i]; c = tclg[i]; ld.polygon([(q[0][0], q[0][1]), (q[1][0], q[1][1]), (q[2][0], q[2][1])], fill=(c[0], c[1], c[2], 255), outline=(c[0], c[1], c[2], 255))
                    eff = max(float(av), 0.22)                        # 预览里玻璃别淡到看不见
                    layer.putalpha(layer.getchannel('A').point(lambda v, e=eff: int(v * e))); img.alpha_composite(layer)
                for i in g[ta[g] >= 0.99]:
                    q = tpl[i]; c = tcl[i]; dr.polygon([(q[0][0], q[0][1]), (q[1][0], q[1][1]), (q[2][0], q[2][1])], fill=(c[0], c[1], c[2], 255))
        else:
            for i in idx:
                q = tpl[i]; c = tcl[i]; dr.polygon([(q[0][0], q[0][1]), (q[1][0], q[1][1]), (q[2][0], q[2][1])], fill=(c[0], c[1], c[2], 255))
        return img.resize((size, size), Image.LANCZOS)

    want = set(pages) if pages else set(range(1, len(cams) + 1))
    for k, cam in enumerate(cams):
        if (k + 1) not in want: continue
        t0 = time.time(); render(cam).save(f"{D}/model_{k + 1}.png", optimize=True); print('预览图', k + 1, f'({time.time() - t0:.0f}s)')
    # 拼图：每行最多 5 页，带页码，方便一眼检查
    cols = min(5, len(cams)); rows = (len(cams) + cols - 1) // cols; cell = 360
    sheet = Image.new('RGB', (cell * cols, cell * rows), (38, 30, 56)); dr = ImageDraw.Draw(sheet)
    for k in range(len(cams)):
        f = f"{D}/model_{k + 1}.png"
        if not os.path.exists(f): continue
        t = Image.open(f).resize((cell, cell)); sheet.paste(t, ((k % cols) * cell, (k // cols) * cell), t)
        dr.text(((k % cols) * cell + 8, (k // cols) * cell + 6), f'P{k + 1}', fill=(255, 255, 255))
    os.makedirs(_p('tmp'), exist_ok=True); sheet.save(_p('tmp/deck_pages.png')); print('拼图：tmp/deck_pages.png')
