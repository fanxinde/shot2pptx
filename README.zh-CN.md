# Shot2PPT

[English](README.md) · [简体中文](README.zh-CN.md)

**截图进，可编辑 PPT 出 —— 靠测量，不靠目测。**

Shot2PPT 是一个 agent skill + 一套命令行工具：把 PPT 截图、图表图片、UI 稿、报告页还原成由**原生对象**组成的 PowerPoint —— 真文本框、真预设形状、带数据表的真图表、可逐块编辑的组合图示。只有真正无法矢量化的东西（照片、Logo、复杂美术）才保留为裁剪图片。

![上方是原始截图，下方是重建结果](cases/01-pie-cost-structure/compare.png)

多数"图片转 PPT"工具的做法是：OCR 出一堆漂浮文本框，再把原图垫在底下。这个项目的做法是先测量：

```
原始图片
  → 归一化图片
  → 测量分析（色块检测、形状/圆环拟合、放大切片）
  → layout_plan.json          语义计划：坐标、文字、样式、层级
  → reconstruction.svg        高保真矢量中间产物
  → reconstructed.pptx        原生 PowerPoint 对象
  → preview.png, qa_report.md 无需 Office 的质检
```

同一份 plan 驱动三个渲染器（SVG、PPTX、Pillow 预览），所以你质检看到的预览，就是最终交付的那份 deck。

## 关键差别：真图表、真形状

图表是**一个 `"type": "chart"` 元素 + 它的数据**，绝不是裁出来的图片，也不是描出来的轮廓。上图的饼图会输出成真正的 PowerPoint 图表部件：

```
ppt/charts/chart1.xml                        <c:pieChart>，含 11 个分类与数值
ppt/charts/_rels/chart1.xml.rels             指向下面的数据表
ppt/embeddings/Microsoft_Excel_Sheet1.xlsx   在 PowerPoint 里点"编辑数据"打开的那张表
ppt/media/image1.png, image2.png             两张产品照片 —— 全篇唯一的位图内容
```

改表里的数字，饼图会重算；改图例，标签跟着变。这才叫"可编辑"，也是下面每个案例都提供 `.pptx` 供检查的原因。

形状同理：规则形状一律落到预设（含箭头、圆环、星形等 38 种），圆环经过圆弧拟合得到真正的平切口，漏斗图/时间轴/循环图/组织架构图变成一个可展开为多个可编辑形状的组合元素。只有自由曲线和被合并、被裁切的美术才走描边。

## 案例

每个案例都包含：原图、plan、`.pptx`、`.svg`、预览图，以及记录每一步取舍的说明文档。

| 案例 | 证明了什么 | 文件 |
|---|---|---|
| **01 — 饼图与产品照片** | 饼图变成带数据表的原生图表；照片按裁图保留 | [说明](cases/01-pie-cost-structure/notes.md) · [对比图](cases/01-pie-cost-structure/compare.png) |
| **02 — 三张柱状图** | 簇状、堆积、百分比堆积，三个原生图表部件 | [说明](cases/02-chart-gallery/notes.md) · [对比图](cases/02-chart-gallery/compare.png) |
| **03 — 放射状产品矩阵** | 68 个元素零描边：椭圆、圆角矩形、独立文本框 | [说明](cases/03-radial-matrix/notes.md) · [对比图](cases/03-radial-matrix/compare.png) |
| **04 — 高密度概览页** | 157 个可编辑元素、虚线卡片、连接线、84 个中文文本框 | [说明](cases/04-agent-overview/notes.md) · [对比图](cases/04-agent-overview/compare.png) |

<table>
<tr>
<td width="50%"><img src="cases/02-chart-gallery/outputs/preview.png" width="100%"><br>
<sub><b>02</b> —— 一页三张原生图表（全页无位图）</sub></td>
<td width="50%"><img src="cases/04-agent-overview/outputs/preview.png" width="100%"><br>
<sub><b>04</b> —— 157 个元素，每个盒子每根线都可编辑</sub></td>
</tr>
<tr>
<td><img src="cases/03-radial-matrix/outputs/preview.png" width="100%"><br>
<sub><b>03</b> —— 放射矩阵由预设形状组成，而非描边路径</sub></td>
<td><img src="cases/01-pie-cost-structure/outputs/preview.png" width="100%"><br>
<sub><b>01</b> —— 原生饼图，在无 Office 环境下渲染的预览</sub></td>
</tr>
</table>

这些 `preview.png` 都是流水线自己渲染的（Pillow，遵循 PPT 语义），因为整个流程不需要任何 Office 软件。

## 安装

skill 本体在 [`skill/`](skill) 目录——那个文件夹就是可安装的 skill，仓库其余部分是文档和案例。

**方式一：一条命令（Windows / macOS / Linux）**

```powershell
git clone https://github.com/fanxinde/shot2pptx.git
cd shot2pptx
.\install.ps1            # Windows：复制 skill/ 到 %USERPROFILE%\.trae-cn\skills\shot2pptx
```

```bash
git clone https://github.com/fanxinde/shot2pptx.git
cd shot2pptx
./install.sh             # macOS / Linux：复制 skill/ 到 ~/.trae-cn/skills/shot2pptx
```

两个脚本都支持指定产品和目录：

```powershell
.\install.ps1 -Product trae        # ~/.trae/skills/shot2pptx        （Trae 国际版）
.\install.ps1 -Product claude      # ~/.claude/skills/shot2pptx      （Claude Code）
.\install.ps1 -Dest 'D:\skills\shot2pptx' -Force
```

```bash
./install.sh -p trae               # ~/.trae/skills/shot2pptx
./install.sh -p claude             # ~/.claude/skills/shot2pptx
./install.sh -d /opt/skills/shot2pptx -f
```

**方式二：自己复制**——把 `shot2pptx/skill` 复制成 `~/.claude/skills/shot2pptx`（目标文件夹必须叫 `shot2pptx`）。

**方式三：Release 压缩包**——每个 tag 会发布 `shot2pptx-skill.zip`，解压后让 `SKILL.md` 位于 `~/.trae-cn/skills/shot2pptx/` 根目录即可。

然后装一次 Python 依赖：

```bash
pip install -r ~/.trae-cn/skills/shot2pptx/requirements.txt     # Python 3.10+
```

全程不需要 PowerPoint、LibreOffice 或 WPS。

## 使用

**在 agent 里用。** 直接说需求即可，例如"把这张 PPT 截图重绘成可编辑的 pptx"。skill 会在检测到 PPT 截图、学术图、UI 稿、报告页时触发，并走完整个流程：测量 → 计划 → SVG → PPTX → 质检。它遵循的规则见 [`skill/SKILL.md`](skill/SKILL.md)。

**命令行用法。** 有了 plan 之后，生成只有三条命令：

```bash
python skill/scripts/plan_to_svg.py  work/layout_plan.json --assets work/assets --out work/reconstruction.svg
python skill/scripts/plan_to_pptx.py work/layout_plan.json --assets work/assets --out work/reconstructed.pptx
python skill/scripts/render_preview.py work/layout_plan.json --assets work/assets --out work/preview.png --scale 2
```

先用仓库自带的示例 plan 试一下（不需要源图）：

```bash
python skill/scripts/plan_to_pptx.py skill/examples/layout_plan.example.json --out /tmp/example.pptx
python skill/scripts/render_preview.py skill/examples/layout_plan.example.json --out /tmp/example.png
```

完整任务要早一步，从测量工具开始：

```bash
python skill/scripts/preprocess_image.py slide.png --out work/normalized.png --meta work/source_meta.json --sharpen
python skill/scripts/zoom_tiles.py work/normalized.png --out-dir work/tiles --scale 3 --bands 5 --manifest
python skill/scripts/detect_regions.py work/normalized.png --out work/detect_regions.json --background FFFFFF
python skill/scripts/fit_shape.py work/normalized.png --color E2E3E5 --from 412,194     # 让工具命名预设
python skill/scripts/crop_assets.py work/normalized.png work/layout_plan.json --out work/assets
python skill/scripts/validate_plan.py work/layout_plan.json
```

质检就是把同一份 plan 再看一遍：

```bash
python skill/scripts/check_text_fit.py work/layout_plan.json
python skill/scripts/qa_pptx_readback.py work/layout_plan.json work/reconstructed.pptx
python skill/scripts/visual_qa.py --plan work/layout_plan.json --svg work/reconstruction.svg \
    --pptx work/reconstructed.pptx --source-preview work/normalized.png \
    --generated-preview work/preview.png --out work/qa_report.md
```

## 配色：默认忠实还原，需要时才套主题

**不主动套主题。** plan 里的 `fill`、`stroke`、`color` 就是从源图采样的颜色，按原值输出——上面所有案例都是这样生成的。

主题是为相反的诉求准备的（"按我们公司的配色重做一遍"）：

```bash
python skill/scripts/apply_theme_injection.py work/layout_plan.json --assets work/assets   # 整体映射到主题色板
python skill/scripts/plan_to_pptx.py work/layout_plan.json --assets work/assets --out out.pptx --theme report
```

`skill/themes/report_theme.py` 是一套中性的专业报告风格，也是主题色、字体、字号和四条注入阶梯的唯一来源：图标和 Logo 保持原色，映射后的颜色必须来自主题色板，盒子按内部内容选择浅色或深色阶梯。要新增风格，写一个 `skill/themes/<name>_theme.py` 即可。

## 仓库结构

```
skill/SKILL.md                       agent 可读的工作流 —— 这个目录就是可安装的 skill
skill/scripts/                       测量、生成、质检工具
skill/references/                    plan schema、色板、提示词、检查清单、规则
skill/themes/                        可选主题（report_theme.py 是参考实现）
skill/macros/, skill/examples/        VBA 辅助宏与可直接运行的示例 plan
cases/                               每个案例的输入 + plan + 产物 + 说明
install.ps1, install.sh              一键安装脚本
```

## 已知限制

- 预设几何在三个渲染器（Pillow、SVG、XML 回读）之间是一致的，但只有 `block_arc` 和 `left_right_arrow` 与真实 Office 渲染做过比对。高危交付前，其他形状值得在 PowerPoint 里看一眼。
- 图中未标注的图表数据是测量或估算的，这类图表会标记 `"estimated": true` 并写进 `qa_report.md`。
- 极坐标、放射状、旭日图在 PowerPoint 中没有原生对应类型。能还原成原生形状的会还原，剩下的宁可去掉，也不做成"看着像图表"的形状拼贴（见 [案例 02](cases/02-chart-gallery/notes.md)）。
- `python-pptx` 无法写入 SmartArt：组合图示会重建成可编辑形状组，思维导图作为一张图片资产交付。
- 流程里没有 Office，所以不做 PPTX 栅格化，改用 Pillow 预览 + 包结构回读。

## 许可

MIT —— 见 [LICENSE](LICENSE)。
