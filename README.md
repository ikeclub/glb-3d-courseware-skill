# 3D 模型课件工具 / 3D Model Courseware Toolkit

**中文** | [English](#english)

---

## 中文

### 这是什么？

给它一个 3D 模型文件（`.glb`），它帮你做出一份 PowerPoint 课件：

- 每一页里都放着**同一个 3D 模型**，放映时可以用鼠标拖着转。
- 每一页的"镜头"不一样：有的看整体，有的推近到某一个部分。
- 翻页时，模型会自己转一转、移一移、推近或拉远（PowerPoint 的"平滑过渡 / Morph"）。
- 页数你定，2 到 15 页都行，默认 5 页。
- 默认是深灰紫背景、荧光绿点缀、圆角卡片。

### 它长什么样？

像一个小摄像机：先拍整个模型，再慢慢推近到树突、胞体、髓鞘……一页讲一个重点。

### 里面有什么？

```
glb-3d-courseware-skill/
├── SKILL.md                      给 AI 读的"操作说明书"（分 10 步）
├── scripts/
│   ├── compress_glb.py           把很大的模型压到约 10MB（PowerPoint 放不下太大的）
│   ├── prep_scene.py             摆视角、按颜色找结构、算每页镜头、画预览图、检查 deck.json
│   ├── make_backgrounds.py       给每页画一张深色背景
│   ├── deck_template.js          生成 PPT 的基础版面（pptxgenjs）
│   └── embed_3d_morph.py         把 3D 模型真正嵌进 PPTX，并加上平滑过渡
└── examples/
    ├── volcano_deck.json         火山，5 页
    ├── volcano_deck_8pages.json  火山，8 页
    └── neuron_deck_8pages.json   神经元，8 页
```

示例文件只是"设置"（每页写什么、镜头怎么走），**不含 3D 模型**。你要用自己的 `.glb`。

### 需要准备什么？

| 东西 | 用来做什么 |
|---|---|
| Python 3，加 `numpy`、`Pillow`、`lxml` | 压模型、算镜头、嵌入 3D |
| Node.js，加 `pptxgenjs` | 生成页面版面 |
| 电脑版 PowerPoint 365 | **放映和拖动 3D 模型**（WPS、网页版、手机只能看到静态图） |
| 一个 `.glb` 模型 | 你自己的 |
| 微软雅黑字体 | 默认字体，Windows 自带 |

脚本里用到一个变量 `WORKSPACE_DIR`（你放工作文件的文件夹），用之前要先定义好。

### 怎么用？

**方式一：让 AI 助手用（最简单）**

把整个文件夹交给 AI 助手，让它先读 `SKILL.md`，然后说："用这个 3D 模型做课件：`C:\你的路径\模型.glb`，主题是 xxx，做 8 页。"

说明书里写好了：页数没说就先问；你要加页或加内容时，它会一次只问一个问题，问清楚再动手。

> 这份 `SKILL.md` 开头带一段固定格式的"标签"（技能格式）。有的 AI 助手不认这种格式，请让它当成普通说明文字来读。

**方式二：自己跑脚本**

1. 压缩模型：`compress_glb.py` 里的 `compress(原文件, 新文件)`。
2. 看模型：`prep_scene.py` 里的 `scan_colors(模型)`，会画三视图，告诉你每种颜色在哪。
3. 写一份 `deck.json`（照着 `examples/` 改），再用 `check_deck(...)` 检查。
4. 依次运行：`prepare(...)` → `make_backgrounds(...)` → `deck_template.js` → `build(...)`。
5. 用 PowerPoint 365 打开，按 F5 放映，拖一拖模型试试。

每一步的细节、常见问题，都在 `SKILL.md` 里。

### 要老实告诉你的

- **一份课件只能放一个模型。** 想做"平静 → 喷发"这类前后对比，现在只能做两份课件。"同一份里点一下换模型"还没做。
- **平滑过渡不会让模型变形**，只会让它移动、转动、放大缩小。
- **推近以后，模型的边缘会被方框切一下**，有点"窗口"的感觉。
- **岩浆、水面这些是贴在模型上的颜色**，不会发光、不会流动。
- **压缩会丢一点细节**，特别小的凹凸会变平。带"透光"效果的模型，压缩后会更不透明。
- **PowerPoint 里的 3D 效果，作者只在以下三份课件上亲自放映验收过：** 动物细胞（5 页）、火山（5 页）、神经元（8 页）。其余页数的版本，只检查过文件结构和版面，没在 PowerPoint 里放映过。
- 在没有 PowerPoint 365 的环境里，**我们没法替你保证 3D 能转。**

### 许可

[GNU General Public License v3.0](LICENSE)：随便用、随便改；改完再分享出去时，改动的部分也要公开。

用它做出来的课件，不受这个许可限制，想怎么用都行。

---

## English

### What is this?

Give it a 3D model (`.glb`) and it builds a PowerPoint deck:

- Every slide holds **the same 3D model**, and you can drag to rotate it while presenting.
- Each slide has a different "camera": some show the whole model, some zoom into one part.
- When you change slides, the model rotates, slides across, or zooms in and out (PowerPoint's **Morph** transition).
- You choose the slide count, from 2 to 15 (default 5).
- Default look: dark charcoal-to-purple background, neon-green accents, rounded cards.

### What is inside?

```
glb-3d-courseware-skill/
├── SKILL.md                      Step-by-step instructions for an AI assistant (10 steps)
├── scripts/
│   ├── compress_glb.py           Shrinks a big model to ~10 MB (PowerPoint cannot hold huge ones)
│   ├── prep_scene.py             Sets the viewing angle, finds parts by colour, computes per-slide cameras,
│   │                             draws preview images, validates deck.json
│   ├── make_backgrounds.py       Draws one dark background per slide
│   ├── deck_template.js          Builds the base slide layout (pptxgenjs)
│   └── embed_3d_morph.py         Embeds the real 3D model into the PPTX and adds Morph transitions
└── examples/
    ├── volcano_deck.json         Volcano, 5 slides
    ├── volcano_deck_8pages.json  Volcano, 8 slides
    └── neuron_deck_8pages.json   Neuron, 8 slides
```

The example files are only settings (slide text and camera moves). **They do not include any 3D model.** Bring your own `.glb`.

### Requirements

| Item | Used for |
|---|---|
| Python 3 with `numpy`, `Pillow`, `lxml` | Compressing the model, computing cameras, embedding 3D |
| Node.js with `pptxgenjs` | Building the slide layout |
| **PowerPoint 365 desktop** | Presenting and rotating the 3D model (WPS, web and mobile show a still image only) |
| A `.glb` model | Your own |
| Microsoft YaHei font | Default font (ships with Windows) |

The scripts use a variable named `WORKSPACE_DIR` (the folder where you keep working files). Define it before running them.

### How to use

**Option 1: let an AI assistant do it (easiest)**

Hand the whole folder to your AI assistant and ask it to read `SKILL.md` first. Then say something like: "Make a courseware from this 3D model: `C:\your\path\model.glb`, topic: xxx, 8 slides."

`SKILL.md` tells the assistant to ask for the slide count if you did not give one, and to ask **one question at a time** when you want more slides or more content.

> `SKILL.md` starts with a fixed-format header block (the "skill" format). Some AI assistants do not recognise it; ask them to read it as plain instructions.

**Option 2: run the scripts yourself**

1. Compress the model: `compress(src, dst)` in `compress_glb.py`.
2. Inspect the model: `scan_colors(model)` in `prep_scene.py` draws three views and lists where each colour sits.
3. Write a `deck.json` (copy one from `examples/`), then check it with `check_deck(...)`.
4. Run, in order: `prepare(...)` → `make_backgrounds(...)` → `deck_template.js` → `build(...)`.
5. Open the result in PowerPoint 365, press F5, and drag the model.

Details and common problems are in `SKILL.md`.

### Honest limits

- **One model per deck.** For before/after comparisons (calm vs. erupting volcano), you currently need two decks. "Switch models inside one deck" is not built yet.
- **Morph never reshapes a model.** It only moves, rotates and scales it.
- **Zoomed-in slides show a hard square edge** around the model.
- **Lava and water are painted-on colours**: no glow, no flow.
- **Compression loses some detail.** Tiny bumps flatten out. Models with a translucent (`KHR_materials_volume`) effect become more opaque.
- **The author only verified the 3D behaviour in PowerPoint on three decks:** animal cell (5 slides), volcano (5 slides) and neuron (8 slides). Other slide counts were only checked for file structure and layout, not presented in PowerPoint.
- Without PowerPoint 365, we cannot promise the 3D rotation works.

### License

[GNU General Public License v3.0](LICENSE): free to use and modify; if you share a modified version, you must share your changes too.

Decks made with this toolkit are not covered by the license. Use them however you like.
