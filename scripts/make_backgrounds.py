"""make_backgrounds.py —— 给每页画一张深色背景（炭黑→深灰紫渐变 + 紫色弥散光晕 + 少量淡紫微粒）。

光晕跟着 3D 模型所在的一侧走，文字区域（标题、说明卡）处的光晕会被压暗并柔和渐隐，保证字清楚。
读取 deck.json 的 slides[i].model_side：'right' | 'left' | 'center'；cover 类型不留标题区。
输出：<work_dir>/bg1.jpg … bgN.jpg（1920×1080）

用法：先 file 运行本文件，再 code 里调用  make_backgrounds('<work_dir>/deck.json')
页数多（>6）时分批：make_backgrounds(deck, pages=[1,2,3,4,5,6])，再 pages=[7,8,…]。任意页数都可以。
想换成浅色或别的色调：改下面 DARK0 / DARK1 / GLOW / SPARK 四个颜色。
"""
import os, json
import numpy as np
from PIL import Image, ImageFilter

DARK0 = (20, 19, 24); DARK1 = (44, 34, 62); GLOW = (150, 96, 240); SPARK = (214, 196, 255)
_W, _H, _PPI = 1920, 1080, 192.0
_TITLE = (0.4, 0.2, 7.2, 1.05, 0.35)
_SEC = [[(9.7, 0.1, 2.0, 0.22), (4.6, 5.7, 1.8, 0.14)], [(0.2, 5.7, 1.9, 0.16), (9.8, 0.0, 1.7, 0.14)],
        [(3.0, 5.8, 2.0, 0.14), (9.8, 0.2, 1.6, 0.16)], [(9.6, 0.2, 2.0, 0.18), (6.5, 5.8, 1.8, 0.12)],
        [(0.2, 5.8, 1.9, 0.16), (9.8, 0.1, 1.5, 0.12)]]
_MAIN = {'right': (7.3, 3.0, 2.9, 0.62), 'left': (2.55, 3.05, 2.8, 0.64), 'center': (5.0, 3.0, 2.7, 0.60)}


def _p(rel):
    return rel if os.path.isabs(rel) else f"{WORKSPACE_DIR}/{rel}"


def _avoid(side, is_cover):
    if is_cover: return [(0.4, 0.6, 4.7, 4.7, 0.3)]
    if side == 'left': return [_TITLE, (4.85, 1.0, 9.6, 5.1, 0.4)]
    if side == 'center': return [_TITLE, (0.4, 1.1, 3.1, 4.9, 0.6), (6.85, 1.1, 9.6, 4.9, 0.6)]
    return [_TITLE, (0.4, 1.05, 4.4, 4.6, 0.4)]


_DEFAULT_SIDE = {'cover': 'right', 'overview': 'center', 'detail': 'right', 'steps': 'left', 'summary': 'right'}


def make_backgrounds(deck_rel, seed0=200, pages=None):
    deck = json.load(open(_p(deck_rel), encoding='utf8')); D = _p(deck['work_dir']); os.makedirs(D, exist_ok=True)
    yy, xx = np.mgrid[0:_H, 0:_W].astype(np.float32); X = xx / _PPI; Y = yy / _PPI
    blob = lambda cx, cy, r: np.exp(-(((X - cx) ** 2 + (Y - cy) ** 2) / (r * r)) * 0.85).astype(np.float32)
    def rect_mask(rects):
        m = np.ones((_H, _W), np.float32)
        for (x0, y0, x1, y1, keep) in rects:
            r = np.zeros((_H, _W), np.float32); r[int(y0 * _PPI):int(y1 * _PPI), int(x0 * _PPI):int(x1 * _PPI)] = 1
            r = np.asarray(Image.fromarray((r * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.9 * _PPI)), np.float32) / 255
            m = m * (1 - r * (1 - keep))
        return m
    for n, sl in enumerate(deck['slides'], 1):
        if pages and n not in pages: continue                       # pages=[1,2,3] 只画这几页（页数多时分批）
        side = sl.get('model_side') or _DEFAULT_SIDE.get(sl.get('type'), 'right'); rng = np.random.default_rng(seed0 + n)
        t = np.clip((xx / _W) * 0.45 + (yy / _H) * 0.55, 0, 1)[..., None]
        img = np.array(DARK0, np.float32) * (1 - t) + np.array(DARK1, np.float32) * t
        mask = rect_mask(_avoid(side, sl.get('type') == 'cover'))
        cx, cy, r, s = _MAIN[side]; glow = blob(cx, cy, r) * s
        for (a, b, c, d) in _SEC[(n - 1) % len(_SEC)]: glow = glow + blob(a, b, c) * d
        glow = np.clip(glow * (0.4 + 0.6 * mask), 0, 1)[..., None]
        img = img + glow * (np.array(GLOW, np.float32) - img) * 0.55 + glow * 18
        layer = np.zeros((_H, _W), np.float32); placed = tries = 0
        while placed < 46 and tries < 4000:                       # 淡紫微粒：靠近模型多、文字区少
            tries += 1
            if rng.random() < 0.7:
                ang = rng.uniform(0, 6.283); rad = abs(rng.normal(0, r * 0.75)); px = cx + rad * np.cos(ang); py = cy + rad * np.sin(ang)
            else: px, py = rng.uniform(0, 10), rng.uniform(0, 5.625)
            if not (0.05 < px < 9.95 and 0.05 < py < 5.57) or mask[int(py * _PPI), int(px * _PPI)] < 0.85: continue
            rp = rng.uniform(1.2, 3.2); a = rng.uniform(0.25, 0.8)
            layer += np.exp(-((xx - px * _PPI) ** 2 + (yy - py * _PPI) ** 2) / (2 * rp ** 2)) * a; placed += 1
        layer = np.clip(layer, 0, 1)[..., None]
        img = img + layer * (np.array(SPARK, np.float32) - img) * 0.7
        img = img * (1 - 0.18 * (((xx / _W - 0.5) ** 2 + (yy / _H - 0.5) ** 2) * 2.2)[..., None])      # 暗角
        img += rng.uniform(-1.3, 1.3, (_H, _W, 1)).astype(np.float32)                                  # 抖动，防色带
        Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(f"{D}/bg{n}.jpg", quality=93, subsampling=0, optimize=True)
        print('背景', n, side)
