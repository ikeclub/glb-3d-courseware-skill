// deck_template.js —— 按 deck.json 生成任意页数（2–15 页）深色 3D 课件的“基础版面”。
// 模型位置先放“预览图”，之后由 embed_3d_morph.py 换成真正的 3D 模型。
// 用法：复制到 <work_dir>/template.js，把下一行的路径改成 deck.json，再 run_javascript(file=...)。
//
// 版式 type（每种的卡片/步骤数量范围）：
//   cover    封面：左文右模型                          （通常只在第 1 页；标题超过 7 个字时加 title_size，如 32）
//   overview 结构概览：中间模型，左右各一列卡片          cards 2–6
//   detail   局部讲解：卡片 + 模型 + 可选一句话总结      cards 1–4（有 note 时最多 3）；model_side: right(默认) | left
//   steps    过程：模型 + 竖向 2–4 步流程 + 可选提示    steps 2–4
//   summary  总结：左侧 2–4 行 + 右侧模型               rows 2–4
var DECK = 'REPLACE_WITH/deck.json';

var fs = require('fs');
var pptxgen = require('pptxgenjs');
var deck = JSON.parse(fs.readFileSync(DECK, 'utf8'));
var pres = new pptxgen();
pres.layout = 'LAYOUT_16x9';            // 10 x 5.625 in
pres.title = deck.title;

var DIR = deck.work_dir + '/';
var TOTAL = deck.slides.length;
var FONT = deck.font || 'Microsoft YaHei';
var P = deck.palette || {};
var TXT = P.text || 'F4EFFF', INK = P.ink || 'D9D0F0', MUTED = P.muted || 'A79DC9', NEON = P.accent || 'B8F400';
var CARD = P.card || '262033', LINE = P.line || '4B3F70', DARK = P.dark || '1B1230', BAR = P.bar || '5B3FA8', ARROW = P.arrow || 'B49CFF';
var COL = deck.colors || {};
var ALT = deck.alt;

function shadow() { return { type: 'outer', color: '000000', blur: 10, offset: 2, angle: 90, opacity: 0.35 }; }
function hx(k) { return COL[k] || k || 'FFFFFF'; }

function base(slide, n, title) {
  slide.background = { path: DIR + 'bg' + n + '.jpg' };
  if (title) slide.addText(title, { x: 0.5, y: 0.32, w: 6.6, h: 0.6, fontFace: FONT, fontSize: 26, bold: true, color: TXT, margin: 0, valign: 'middle' });
  slide.addText(deck.footer + '  ·  ' + n + ' / ' + TOTAL, { x: 0.5, y: 5.2, w: 3, h: 0.25, fontFace: FONT, fontSize: 9, color: MUTED, margin: 0 });
}
function model(slide, n, x, y, s) {
  slide.addImage({ path: DIR + 'model_' + n + '.png', x: x, y: y, w: s, h: s, altText: ALT });
}
function pill(slide, text, x, y, w) {
  slide.addText(text, { x: x, y: y, w: w, h: 0.3, shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.15, fill: { color: NEON }, color: DARK, fontFace: FONT, fontSize: 11, bold: true, align: 'center', valign: 'middle', margin: 0 });
}
function card(slide, x, y, w, h, color, name, desc) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x, y: y, w: w, h: h, rectRadius: 0.12, fill: { color: CARD, transparency: 8 }, line: { color: LINE, width: 0.75 }, shadow: shadow() });
  slide.addShape(pres.shapes.OVAL, { x: x + 0.2, y: y + 0.2, w: 0.2, h: 0.2, fill: { color: hx(color) }, line: { color: CARD, width: 1 } });
  slide.addText(name, { x: x + 0.52, y: y + 0.12, w: w - 0.65, h: 0.36, fontFace: FONT, fontSize: 14, bold: true, color: TXT, margin: 0, valign: 'middle' });
  slide.addText(desc, { x: x + 0.52, y: y + 0.5, w: w - 0.65, h: h - 0.58, fontFace: FONT, fontSize: 11, color: INK, margin: 0, valign: 'top' });
}
function note(slide, text, x, y, w) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x, y: y, w: w, h: 0.55, rectRadius: 0.12, fill: { color: BAR }, line: { color: BAR, width: 0 } });
  slide.addText(text, { x: x + 0.25, y: y, w: w - 0.5, h: 0.55, color: 'FFFFFF', fontFace: FONT, fontSize: 12, bold: true, align: 'left', valign: 'middle', margin: 0 });
}

deck.slides.forEach(function (sl, i) {
  var n = i + 1, s = pres.addSlide();
  if (sl.type === 'cover') {                                   // 左文右模型
    base(s, n, null);
    pill(s, sl.pill || '3D 可旋转', 0.5, 0.75, 1.3);
    s.addText(sl.title, { x: 0.5, y: 1.35, w: 4.6, h: 0.9, fontFace: FONT, fontSize: sl.title_size || 44, bold: true, color: TXT, margin: 0, valign: 'middle', fit: 'shrink' });
    s.addText(sl.subtitle, { x: 0.5, y: 2.45, w: 4.1, h: 0.9, fontFace: FONT, fontSize: 16, color: INK, margin: 0, valign: 'top' });
    var tags = (sl.tags || []).map(function (t, k, a) { return k < a.length - 1 ? { text: t, options: { breakLine: true } } : { text: t }; });
    if (tags.length) s.addText(tags, { x: 0.5, y: 3.6, w: 4.2, h: 0.55, fontFace: FONT, fontSize: 12, color: MUTED, margin: 0, valign: 'top' });
    model(s, n, 4.95, 0.5, 4.6);
    s.addText(sl.hint || '按住模型，左右拖动就能旋转', { x: 4.95, y: 4.85, w: 4.55, h: 0.25, fontFace: FONT, fontSize: 10, color: MUTED, align: 'center', margin: 0 });
  } else if (sl.type === 'overview') {                         // 中间模型，左右两列卡片（2–6 张，左列多一张）
    base(s, n, sl.title);
    model(s, n, 3.2, 1.05, 3.6);
    var N = sl.cards.length, nl = Math.ceil(N / 2), nr = N - nl;
    function column(list, x) {
      var m = list.length; if (!m) return;
      var h = 1.15, g = 0.15, total = m * h + (m - 1) * g, y0 = 1.2 + (3.75 - total) / 2;     // 竖向居中
      list.forEach(function (c, k) { card(s, x, y0 + k * (h + g), 2.55, h, c.c, c.name, c.desc); });
    }
    column(sl.cards.slice(0, nl), 0.5); column(sl.cards.slice(nl), 6.95);
  } else if (sl.type === 'detail') {                           // 卡片 + 模型；model_side: right（默认）| left
    base(s, n, sl.title);
    var left = sl.model_side === 'left';
    var cx = left ? 4.95 : 0.5, cw = left ? 4.55 : 3.9;
    var top = 1.15, bottom = sl.note ? 4.3 : 4.95, gap = 0.12, m = sl.cards.length;
    var ch = Math.min(1.15, (bottom - top - (m - 1) * gap) / m);
    sl.cards.forEach(function (c, k) { card(s, cx, top + k * (ch + gap), cw, ch, c.c, c.name, c.desc); });
    if (sl.note) note(s, sl.note, cx, 4.45, cw);
    if (left) model(s, n, 0.45, 1.0, 4.1); else model(s, n, 5.0, 0.8, 4.5);
  } else if (sl.type === 'steps') {                            // 左模型，右竖向 2–4 步流程 + 一句提示
    base(s, n, sl.title);
    model(s, n, 0.45, 1.0, 4.1);
    var sx = 4.95, sw = 4.55, K = sl.steps.length;
    var sh = K >= 4 ? 0.8 : 0.95, sg = K >= 4 ? 0.12 : 0.22, sy0 = K >= 4 ? 1.0 : 1.1;
    sl.steps.forEach(function (st, k) {
      var y = sy0 + k * (sh + sg);
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: sx, y: y, w: sw, h: sh, rectRadius: 0.12, fill: { color: CARD, transparency: 8 }, line: { color: LINE, width: 0.75 }, shadow: shadow() });
      s.addText(String(k + 1), { x: sx + 0.18, y: y + (sh - 0.5) / 2, w: 0.5, h: 0.5, shape: pres.shapes.OVAL, fill: { color: NEON }, color: DARK, fontFace: FONT, fontSize: 16, bold: true, align: 'center', valign: 'middle', margin: 0 });
      s.addShape(pres.shapes.OVAL, { x: sx + 0.85, y: y + 0.17, w: 0.16, h: 0.16, fill: { color: hx(st.c) } });
      s.addText(st.name, { x: sx + 1.1, y: y + 0.1, w: sw - 1.25, h: 0.36, fontFace: FONT, fontSize: 14, bold: true, color: TXT, margin: 0, valign: 'middle' });
      s.addText(st.desc, { x: sx + 0.85, y: y + 0.5, w: sw - 1.0, h: Math.max(0.28, sh - 0.57), fontFace: FONT, fontSize: 11, color: INK, margin: 0, valign: 'top' });
      if (k < K - 1) s.addShape(pres.shapes.DOWN_ARROW, { x: sx + 0.3, y: y + sh + 0.01, w: 0.26, h: sg - 0.02, fill: { color: ARROW }, line: { color: ARROW, width: 0 } });
    });
    if (sl.note) {
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: sx, y: 4.62, w: sw, h: 0.45, rectRadius: 0.12, fill: { color: P.warn || '3A2C26' }, line: { color: hx(sl.note_color || 'warn'), width: 0.75 } });
      s.addText(sl.note, { x: sx + 0.18, y: 4.62, w: sw - 0.3, h: 0.45, fontFace: FONT, fontSize: 11, bold: true, color: TXT, margin: 0, valign: 'middle' });
    }
  } else if (sl.type === 'summary') {                          // 左 2–4 行总结，右模型
    base(s, n, sl.title);
    var R = sl.rows.length, ys = 1.2 + (3.54 - (R * 0.92 - 0.14)) / 2;
    sl.rows.forEach(function (r, k) {
      var y = ys + k * 0.92;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.5, y: y, w: 4.4, h: 0.78, rectRadius: 0.12, fill: { color: CARD, transparency: 8 }, line: { color: LINE, width: 0.75 }, shadow: shadow() });
      s.addShape(pres.shapes.OVAL, { x: 0.7, y: y + 0.29, w: 0.2, h: 0.2, fill: { color: hx(r.c) }, line: { color: CARD, width: 1 } });
      s.addText(r.name, { x: 1.05, y: y + 0.08, w: 3.7, h: 0.34, fontFace: FONT, fontSize: 14, bold: true, color: TXT, margin: 0, valign: 'middle' });
      s.addText(r.desc, { x: 1.05, y: y + 0.42, w: 3.7, h: 0.28, fontFace: FONT, fontSize: 11, color: INK, margin: 0, valign: 'middle' });
    });
    model(s, n, 5.2, 0.9, 4.3);
    pill(s, sl.pill || '拖动模型，再看一遍', 7.1, 0.45, 2.4);
  }
});

await pres.writeFile({ fileName: deck.work_dir + '/base.pptx' });
