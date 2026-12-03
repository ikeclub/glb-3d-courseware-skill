"""embed_3d_morph.py —— 把基础 PPTX 里的“模型预览图”换成真正的 3D 模型，并给第 2 页起加“平滑过渡（Morph）”。

用法：先 file 运行本文件，再 code 里调用  build('<work_dir>/deck.json')
读取：<work_dir>/base.pptx、model-face.glb、cams.json（由 deck_template.js 和 prep_scene.py 生成）
输出：deck.json 里的 out（最终 PPTX），并做一轮结构自检。

关键点：
  * 每页的 3D 模型都叫同一个名字，且以“!!”开头 → PowerPoint 的平滑过渡会强制把它们配成同一个物体，
    于是切页时模型会按两页镜头（角度、位置、远近）的差别连续转动、移动、推近。
  * 其余对象（卡片、文字）每页起独一无二的名字，避免被误配对而乱飞；标题和页脚各页同名 → 原地换字。
  * 内容完全相同的图片只保留一份；.glb 登记为 model/gltf-binary；过渡写成 mc:AlternateContent，旧版 PowerPoint 自动退成淡入淡出。
"""
import zipfile, re, json, hashlib, os
from lxml import etree

_NS = {'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
       'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
       'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
_PKG = 'http://schemas.openxmlformats.org/package/2006/relationships'
_REL_MODEL = 'http://schemas.microsoft.com/office/2017/06/relationships/model3d'


def _p(rel):
    return rel if os.path.isabs(rel) else f"{WORKSPACE_DIR}/{rel}"


def _deg(v):
    return int(round(v * 60000))


def _model_xml(alt, name, sid, x, y, cx, cy, rid_model, rid_png, pic_xml, c, mpu_n):
    return f'''<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">
<mc:Choice xmlns:am3d="http://schemas.microsoft.com/office/drawing/2017/model3d" Requires="am3d">
<p:graphicFrame>
<p:nvGraphicFramePr><p:cNvPr id="{sid}" name="{name}" descr="{alt}"/><p:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>
<p:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></p:xfrm>
<a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/drawing/2017/model3d">
<am3d:model3d r:embed="{rid_model}">
<am3d:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></am3d:spPr>
<am3d:camera><am3d:pos x="{c['px']}" y="{c['py']}" z="{c['z']}"/><am3d:up dx="0" dy="36000000" dz="0"/><am3d:lookAt x="{c['px']}" y="{c['py']}" z="0"/><am3d:perspective fov="2700000"/></am3d:camera>
<am3d:trans><am3d:meterPerModelUnit n="{mpu_n}" d="1000000"/><am3d:preTrans dx="0" dy="0" dz="0"/><am3d:scale><am3d:sx n="1000000" d="1000000"/><am3d:sy n="1000000" d="1000000"/><am3d:sz n="1000000" d="1000000"/></am3d:scale><am3d:rot ax="{_deg(c['ax'])}" ay="{_deg(c['ay'])}" az="{_deg(c['az'])}"/><am3d:postTrans dx="0" dy="0" dz="0"/></am3d:trans>
<am3d:raster rName="Office3DRenderer" rVer="16.0.8326"><am3d:blip r:embed="{rid_png}"/></am3d:raster>
<am3d:objViewport viewportSz="{min(cx, cy)}"/>
<am3d:ambientLight><am3d:clr><a:scrgbClr r="50000" g="50000" b="50000"/></am3d:clr><am3d:illuminance n="500000" d="1000000"/></am3d:ambientLight>
<am3d:ptLight rad="0"><am3d:clr><a:scrgbClr r="100000" g="75000" b="50000"/></am3d:clr><am3d:intensity n="9765625" d="1000000"/><am3d:pos x="21959998" y="70920001" z="16344003"/></am3d:ptLight>
<am3d:ptLight rad="0"><am3d:clr><a:scrgbClr r="40000" g="60000" b="95000"/></am3d:clr><am3d:intensity n="12250000" d="1000000"/><am3d:pos x="-37964106" y="51130435" z="57631972"/></am3d:ptLight>
<am3d:ptLight rad="0"><am3d:clr><a:scrgbClr r="86837" g="72700" b="100000"/></am3d:clr><am3d:intensity n="3125000" d="1000000"/><am3d:pos x="-37739122" y="58056624" z="-34769649"/></am3d:ptLight>
</am3d:model3d></a:graphicData></a:graphic>
</p:graphicFrame>
</mc:Choice>
<mc:Fallback>{pic_xml}</mc:Fallback>
</mc:AlternateContent>'''


def _morph_xml(ms):
    return (f'<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
            f'<mc:Choice xmlns:p159="http://schemas.microsoft.com/office/powerpoint/2015/09/main" Requires="p159">'
            f'<p:transition xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main" spd="slow" p14:dur="{ms}">'
            f'<p159:morph option="byObject"/></p:transition></mc:Choice>'
            f'<mc:Fallback><p:transition spd="slow"><p:fade/></p:transition></mc:Fallback></mc:AlternateContent>')


def build(deck_rel):
    deck = json.load(open(_p(deck_rel), encoding='utf8')); D = _p(deck['work_dir']); out = _p(deck['out'])
    meta = json.load(open(f"{D}/cams.json")); CAM = meta['CAM']; mpu_n = int(round(0.1 / meta['R'] * 1_000_000))
    ALT = deck['alt']; NAME = deck['model_name']; MS = int(deck.get('morph_ms', 1750))
    if len(CAM) != len(deck['slides']): raise ValueError(f'cams.json 有 {len(CAM)} 页镜头，但 deck.json 有 {len(deck["slides"])} 页：请重新运行 prepare(deck)')
    for k in range(1, len(CAM) + 1):
        if not os.path.exists(f"{D}/model_{k}.png"): raise FileNotFoundError(f'缺第 {k} 页的预览图 model_{k}.png：请用 prepare(deck, pages=[{k}]) 补出')
    zin = zipfile.ZipFile(f"{D}/base.pptx"); files = {i.filename: zin.read(i.filename) for i in zin.infolist()}
    # 1) 图片去重
    canon, redirect = {}, {}
    for name in sorted(files):
        if name.startswith('ppt/media/'):
            h = hashlib.md5(files[name]).hexdigest()
            if h in canon: redirect[name] = canon[h]
            else: canon[h] = name
    for name in list(files):
        if name.endswith('.rels'):
            t = files[name].decode('utf8')
            for dup, keep in redirect.items(): t = t.replace('../media/' + dup.split('/')[-1], '../media/' + keep.split('/')[-1])
            files[name] = t.encode('utf8')
    for dup in redirect: del files[dup]
    # 2) 登记 .glb
    ct = files['[Content_Types].xml'].decode('utf8')
    if 'Extension="glb"' not in ct: ct = ct.replace('<Default ', '<Default Extension="glb" ContentType="model/gltf-binary"/><Default ', 1)
    files['[Content_Types].xml'] = ct.encode('utf8')
    # 3) 逐页：换成 3D、改名、加过渡
    count = 0
    for name in sorted(files):
        m = re.match(r'ppt/slides/slide(\d+)\.xml$', name)
        if not m: continue
        sn = int(m.group(1)); root = etree.fromstring(files[name]); rels_name = f'ppt/slides/_rels/slide{sn}.xml.rels'; rels = etree.fromstring(files[rels_name])
        for cnv in root.iter('{%s}cNvPr' % _NS['p']):
            if cnv.get('descr') != ALT: cnv.set('name', f's{sn}-obj{cnv.get("id")}')
        for sp in root.iter('{%s}sp' % _NS['p']):               # 标题、页脚：各页同名
            off = sp.find('p:spPr/a:xfrm/a:off', _NS)
            if off is None: continue
            ox, oy = int(off.get('x')), int(off.get('y')); cnv = sp.find('p:nvSpPr/p:cNvPr', _NS)
            if abs(oy - int(0.32 * 914400)) < 2000 and abs(ox - int(0.5 * 914400)) < 2000: cnv.set('name', '!!标题')
            if abs(oy - int(5.2 * 914400)) < 2000 and abs(ox - int(0.5 * 914400)) < 2000: cnv.set('name', '!!页脚')
        for pic in [p for p in root.iter('{%s}pic' % _NS['p']) if p.find('p:nvPicPr/p:cNvPr', _NS).get('descr') == ALT]:
            sid = pic.find('p:nvPicPr/p:cNvPr', _NS).get('id'); pic.find('p:nvPicPr/p:cNvPr', _NS).set('name', NAME)
            rid_png = pic.find('p:blipFill/a:blip', _NS).get('{%s}embed' % _NS['r'])
            off = pic.find('p:spPr/a:xfrm/a:off', _NS); ext = pic.find('p:spPr/a:xfrm/a:ext', _NS)
            x, y, cx, cy = int(off.get('x')), int(off.get('y')), int(ext.get('cx')), int(ext.get('cy'))
            rel = etree.SubElement(rels, '{%s}Relationship' % _PKG); rel.set('Id', 'rId900'); rel.set('Type', _REL_MODEL); rel.set('Target', '../media/model3d.glb')
            frag = _model_xml(ALT, NAME, sid, x, y, cx, cy, 'rId900', rid_png, etree.tostring(pic, encoding='unicode'), CAM[sn - 1], mpu_n)
            w = etree.fromstring(f'<w xmlns:p="{_NS["p"]}" xmlns:a="{_NS["a"]}" xmlns:r="{_NS["r"]}">{frag}</w>')
            pic.getparent().replace(pic, w[0]); count += 1
        if sn >= 2:
            tr = etree.fromstring(f'<w xmlns:p="{_NS["p"]}">{_morph_xml(MS)}</w>')[0]
            clr = root.find('p:clrMapOvr', _NS); tim = root.find('p:timing', _NS)
            if clr is not None: clr.addnext(tr)
            elif tim is not None: tim.addprevious(tr)
            else: root.append(tr)
        files[name] = etree.tostring(root, xml_declaration=True, encoding='UTF-8', standalone=True)
        files[rels_name] = etree.tostring(rels, xml_declaration=True, encoding='UTF-8', standalone=True)
    files['ppt/media/model3d.glb'] = open(f"{D}/model-face.glb", 'rb').read()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zo:
        for n in ['[Content_Types].xml'] + [n for n in files if n != '[Content_Types].xml']: zo.writestr(n, files[n])
    print('嵌入 3D 模型：', count, '个；文件大小 MB：', round(os.path.getsize(out) / 1e6, 2))
    return verify(deck_rel)


def verify(deck_rel):
    """结构自检：压缩包完好、XML 能解析、每页都有 3D、第 2 页起都有 Morph、模型不超 16MB。"""
    deck = json.load(open(_p(deck_rel), encoding='utf8')); out = _p(deck['out']); ok = True
    z = zipfile.ZipFile(out)
    if z.testzip() is not None: print('！压缩包损坏'); ok = False
    for n in z.namelist():
        if n.endswith(('.xml', '.rels')): etree.fromstring(z.read(n))
    glb_mb = z.getinfo('ppt/media/model3d.glb').file_size / 1e6
    if glb_mb > 16: print(f'！模型 {glb_mb:.1f} MB，超过 PowerPoint 约 16MB 上限，请重新压缩'); ok = False
    k = 0
    while True:
        k += 1
        try: s = z.read(f'ppt/slides/slide{k}.xml').decode()
        except KeyError: break
        has3d, hasm = 'am3d:model3d' in s, 'p159:morph' in s
        print(f'第{k}页  3D={has3d}  过渡={hasm}')
        if not has3d or (k >= 2 and not hasm): ok = False
    if k - 1 != len(json.load(open(f"{_p(deck['work_dir'])}/cams.json"))['CAM']): print('！PPTX 页数和镜头数不一致'); ok = False
    print('自检', '通过' if ok else '有问题', f'| 文件 {os.path.getsize(out) / 1e6:.1f} MB，模型 {glb_mb:.1f} MB')
    return ok
