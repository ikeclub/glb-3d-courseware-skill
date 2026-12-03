# glb-3d-courseware-skill

3D模型课件技能：把一个 3D 模型（.glb）做成 PowerPoint 课件。每页嵌入同一个原生 3D 模型（放映时能拖动旋转），每页镜头不同，第 2 页起用 Morph（平滑过渡）连接，页数按需求定（2–15 页，默认 5 页）。

主要步骤：压缩模型（约 10MB）、按颜色找出各结构的位置、逐页设计镜头、嵌入原生 3D、加 Morph 平滑过渡、深色风格排版。加页或加内容时，一次只问一个问题，问到有把握再动手。已用动物细胞、火山、神经元验证。

## 目录结构

```
SKILL.md                         技能说明（完整工作流程，从这里读起）
scripts/
  compress_glb.py                压缩模型
  prep_scene.py                  看模型、摆视角、算镜头、画预览图、检查 deck.json
  make_backgrounds.py            画每页背景
  deck_template.js               用 pptxgenjs 生成基础版面
  embed_3d_morph.py              嵌入 3D 模型并加平滑过渡
examples/
  volcano_deck.json              火山，5 页
  volcano_deck_8pages.json       火山，8 页
  neuron_deck_8pages.json        神经元，8 页
```

## 怎么用

请先阅读 [SKILL.md](SKILL.md)，按里面的步骤执行。脚本依赖 numpy、Pillow、lxml（Python）和 pptxgenjs（Node）。

## 许可证

[MIT](LICENSE)
