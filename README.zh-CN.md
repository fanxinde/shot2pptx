# Shot2PPT

[English](README.md) · [简体中文](README.zh-CN.md)

**截图进，可编辑 PPT 出 —— 靠测量，不靠目测。**

[**⬇ 下载 skill 包**（`shot2pptx-skill.zip`，150 KB）](https://github.com/fanxinde/shot2pptx/raw/main/shot2pptx-skill.zip)
· 34 个文件 · 不需要 Office · MIT

Shot2PPT 把 PPT 截图、图表图片、UI 稿、报告页还原成由**原生对象**组成的 PowerPoint —— 真文本框、真预设形状、带数据表的真图表、可逐块编辑的组合图示。只有真正无法矢量化的东西（照片、Logo、复杂美术）才保留为裁剪图片。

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

## 打开是对象，不是一张图

下面这张是 `cases/01-pie-cost-structure/outputs/reconstructed.pptx` 在 WPS Office 里打开的样子。单击可以整页选中，饼图、标题条、每一个标签、两张照片都是彼此独立的对象：

![生成的 deck 在 WPS Office 中打开](cases/01-pie-cost-structure/proof-wps-office.png)

接着在应用内给图表换了一套图表样式。扇区跟随新配色、图例重新排布、标题出现 —— 位图做不到，因为它不是一个"饼图的图片"：

![被办公软件重新着色后的同一个饼图](cases/01-pie-cost-structure/proof-chart-restyled.png)

包结构本身也能证明：

```
ppt/charts/chart1.xml                        <c:pieChart>，含 11 个分类与数值
ppt/charts/_rels/chart1.xml.rels             指向下面的工作簿
ppt/embeddings/Microsoft_Excel_Sheet1.xlsx   在 PowerPoint 里点"编辑数据"打开的那张表
ppt/media/image1.png, image2.png             两张产品照片 —— 全篇唯一的位图内容
```

改表里的数字，饼图会重算。这才叫"可编辑"，也是下面每个案例都提供 `.pptx` 供检查的原因。

形状同理：规则形状一律落到预设（含箭头、圆环、星形等 38 种），圆环经过圆弧拟合得到真正的平切口，漏斗图/时间轴/循环图/组织架构图变成一个可展开为多个可编辑形状的组合元素。只有自由曲线和被合并、被裁切的美术才走描边。

## 案例

八份 deck，每份都包含：原图、plan、`.pptx`、`.svg`、预览图，以及记录每一步取舍的中英文说明。

| 案例 | 证明了什么 | 文件 |
|---|---|---|
| **01 — 饼图与产品照片** | 饼图变成带数据表的原生图表；照片按裁图保留 | [说明](cases/01-pie-cost-structure/notes.zh-CN.md) · [对比图](cases/01-pie-cost-structure/compare.png) |
| **02 — 六面板图表页** | 3 个原生图表部件；下排 84 段原生弧形重建极坐标面板 | [说明](cases/02-chart-gallery/notes.zh-CN.md) · [对比图](cases/02-chart-gallery/compare.png) |
| **03 — 放射状产品矩阵** | 61 个元素零描边：椭圆、圆角矩形、独立文本框 | [说明](cases/03-radial-matrix/notes.zh-CN.md) · [对比图](cases/03-radial-matrix/compare.png) |
| **04 — 双纵轴看板** | 柱+线组合图用两个原生图表叠加实现，12 个月 | [说明](cases/04-profit-dashboard/notes.zh-CN.md) · [对比图](cases/04-profit-dashboard/compare.png) |
| **05 — 高密度概览页** | 157 个可编辑元素、虚线卡片、连接线、84 个中文文本框 | [说明](cases/05-agent-overview/notes.zh-CN.md) · [对比图](cases/05-agent-overview/compare.png) |
| **06 — 两张双轴组合图** | 一个 `combo` 元素 = 一个图表部件，内含柱状区、折线区与右轴 | [说明](cases/06-combo-dual-axis/notes.zh-CN.md) · [对比图](cases/06-combo-dual-axis/compare.png) |
| **07 — 竖版页上的三维饼图** | 真正的 `<c:pie3DChart>`（带 `view3D` 旋转、逐扇区填充），70 个元素 | [说明](cases/07-pie3d-dashboard/notes.zh-CN.md) · [对比图](cases/07-pie3d-dashboard/compare.png) |
| **08 — 玻璃基板产业链** | 133 个元素：15 条环节色块、66 行供应商、12 条连接线全是形状与文字，只有 68 个 logo 是裁图 | [说明](cases/08-glass-substrate-chain/notes.zh-CN.md) · [对比图](cases/08-glass-substrate-chain/compare.png) |

<table>
<tr>
<td width="50%"><img src="cases/04-profit-dashboard/outputs/preview.png" width="100%"><br>
<sub><b>04</b> —— 3 个柱系列 + 2 条折线，左轴与右轴</sub></td>
<td width="50%"><img src="cases/03-radial-matrix/outputs/preview.png" width="100%"><br>
<sub><b>03</b> —— 放射矩阵由预设形状组成，而非描边路径</sub></td>
</tr>
<tr>
<td><img src="cases/05-agent-overview/outputs/preview.png" width="100%"><br>
<sub><b>05</b> —— 157 个元素，每个盒子每根线都可编辑</sub></td>
<td><img src="cases/02-chart-gallery/outputs/preview.png" width="100%"><br>
<sub><b>02</b> —— 六面板：3 个图表部件、84 段弧形、零位图</sub></td>
</tr>
<tr>
<td><img src="cases/06-combo-dual-axis/outputs/preview.png" width="100%"><br>
<sub><b>06</b> —— 组合图：柱 + 增速折线（次轴），各一个图表部件</sub></td>
<td><img src="cases/07-pie3d-dashboard/outputs/preview.png" width="100%"><br>
<sub><b>07</b> —— 竖版报告页，含原生三维饼图</sub></td>
</tr>
<tr>
<td colspan="2"><img src="cases/08-glass-substrate-chain/outputs/preview.png" width="100%"><br>
<sub><b>08</b> —— 玻璃基板产业链：133 个元素、68 个 logo 裁图，其余全是原生形状</sub></td>
</tr>
</table>

这些 `preview.png` 都由流水线自己渲染（Pillow，遵循 PPT 语义），因为整个流程不需要任何 Office 软件。

## 模型、模态与 token 消耗

**重建必须用具备视觉能力（多模态）的模型。** 第一步是"看图"——读环节名、读小到 6 px 的供应商名与代码、判断
哪些区域是 logo、横线与箭头在哪；最后一步是"看" `preview.png` / `compare.png`，发现自己摆错的框。仓库里的
案例都是在 Trae 里由视觉模型驱动的 agent 这样做出来的（当前环境为 DeepSeek-V4.1-Flash），skill 本身不绑定
任何厂商。

如果**方案已经存在**，纯文本模型也能用这个 skill 干活：`plan_to_pptx.py`、`plan_to_svg.py`、
`render_preview.py`、`qa_pptx_readback.py` 都是纯 Python，不调用任何模型，可以从 `layout_plan.json`
一字不差地重出交付件。

消耗量按本仓库实测（方案字符数 ÷ 2.5 ≈ token，中英混排；图片 ≈ 宽 × 高 ÷ 750，测量时另有 3–12 张放大裁图）。
"从截图重建"是估算区间，不是账单：

| 案例 | 元素 | `layout_plan.json` | 方案 ≈ token | 从截图重建 ≈ | 复用方案重出 ≈ |
|---|---|---|---|---|---|
| 01 饼图 + 产品图 | 9 | 4 KB | 1.6 k | 5 k | 3 k |
| 02 六面板图表 | 191 | 67 KB | 26 k | 55 k | 5 k |
| 03 放射状矩阵 | 61 | 16 KB | 5.8 k | 14 k | 4 k |
| 04 双纵轴看板 | 29 | 11 KB | 4.3 k | 15 k | 4 k |
| 05 高密度概览 | 157 | 51 KB | 19 k | 42 k | 5 k |
| 06 组合图 | 10 | 9 KB | 3.1 k | 12 k | 3 k |
| 07 三维饼图页 | 70 | 28 KB | 11 k | 25 k | 4 k |
| 08 产业链拆解 | 133 | 54 KB | 21 k | 50 k | 5 k |

结论：**中等偏高，但随元素数量增长，而不随图片大小增长。** 八个页面从零重建约 22 万 token；贵的是模型必须
写出来的方案 JSON，而不是它读的那张图（一张 200 万像素的截图才 ~3 k token）。复用已有方案重出只要 3–5 k
token，而且完全不需要视觉——所以"已经有方案"的稿子换主题、改配色、导 SVG 几乎免费。

省 token 的做法：改现有 `layout_plan.json` 而不是重新规划；logo 一律裁图而不用文字描述；几何交给脚本
（`align_plots.py`、`fit_shape.py`、`snap_to_grid.py`），不要手打坐标。

## 安装 —— 下载一次，剩下交给 AI

1. **下载** [`shot2pptx-skill.zip`](https://github.com/fanxinde/shot2pptx/raw/main/shot2pptx-skill.zip)
   —— 里面只有 skill 本体（34 个文件、157 KB），不含本仓库的案例和图片。
2. **解压到你的 agent 技能目录**，让 `SKILL.md` 落在 `…/skills/shot2pptx/SKILL.md`：

   | Agent | 目录 |
   |---|---|
   | Trae（国内版） | `~/.trae-cn/skills/shot2pptx/` |
   | Trae（国际版） | `~/.trae/skills/shot2pptx/` |
   | Claude Code | `~/.claude/skills/shot2pptx/` |
   | WorkBuddy | `~/.workbuddy/skills/shot2pptx/` |

   懒得自己放？把 zip 丢给 agent，说一句"把这个 skill 解压到你的技能目录并安装"即可。
3. **装一次 Python 依赖**：`pip install -r …/skills/shot2pptx/requirements.txt`（也可以让 agent 自己跑）。

全程不需要 PowerPoint、LibreOffice 或 WPS。

## 使用

直接说需求即可，例如"把这张 PPT 截图重绘成可编辑的 pptx"。skill 会在检测到 PPT 截图、学术图、UI 稿、报告页时触发，并走完整个流程：测量 → 计划 → SVG → PPTX → 质检。它遵循的规则见 [`skill/SKILL.md`](skill/SKILL.md)。

要自己改 skill？生成器可以独立跑任何 plan：

```bash
python skill/scripts/plan_to_pptx.py work/layout_plan.json --assets work/assets --out work/reconstructed.pptx
python skill/scripts/plan_to_svg.py  work/layout_plan.json --assets work/assets --out work/reconstruction.svg
python skill/scripts/render_preview.py work/layout_plan.json --assets work/assets --out work/preview.png --scale 2
python skill/scripts/validate_plan.py work/layout_plan.json
```

## 配色：默认忠实还原，需要时才套主题

**不主动套主题。** plan 里的 `fill`、`stroke`、`color` 就是从源图采样的颜色，按原值输出 —— 上面所有案例都是这样生成的。

主题是为相反的诉求准备的（"按我们公司的配色重做一遍"）：

```bash
python skill/scripts/apply_theme_injection.py work/layout_plan.json --assets work/assets
python skill/scripts/plan_to_pptx.py work/layout_plan.json --assets work/assets --out out.pptx --theme report
```

`skill/themes/report_theme.py` 是一套中性的专业报告风格，也是主题色、字体、字号和四条注入阶梯的唯一来源。图标和 Logo 保持原色，映射后的颜色必须来自主题色板，盒子按内部内容选择浅色或深色阶梯。

## 仓库结构

```
shot2pptx-skill.zip                  可安装的 skill 包（由 tools/build_skill_zip.py 从 skill/ 生成）
skill/SKILL.md                       agent 可读的工作流
skill/scripts/                       测量、生成、质检工具
skill/references/                    plan schema、色板、提示词、检查清单、规则
skill/themes/, skill/macros/, skill/examples/
cases/                               每个案例的输入 + plan + 产物 + 中英文说明
```

## 已知限制

- 预设几何在三个渲染器（Pillow、SVG、XML 回读）之间是一致的，但只有 `block_arc` 和 `left_right_arrow` 与真实 Office 渲染做过比对。高危交付前，其他形状值得在 PowerPoint 里看一眼。
- 图中未标注的图表数据是测量或估算的，这类图表会标记 `"estimated": true` 并写进 `qa_report.md`。
- 极坐标、放射状、旭日图在 PowerPoint 中没有原生图表类型，只能用原生弧形形状重建：可编辑，但没有数据表（见 [案例 02](cases/02-chart-gallery/notes.zh-CN.md)）。
- 双纵轴组合图现在是**一个 `combo` 元素**（案例 06）：一个图表部件、一份数据表、两个绘图区。案例 04
  早于该元素，仍是旧的两图叠加实现。
- 三维饼图是真正的 `pie3DChart`；SVG 与预览只近似挤出同一个立体，两者一致在"图形"，不追求逐像素
  （见 [案例 07](cases/07-pie3d-dashboard/notes.zh-CN.md)）。
- `python-pptx` 无法写入 SmartArt：组合图示会重建成可编辑形状组。
- 流程里没有 Office，所以不做 PPTX 栅格化，改用 Pillow 预览 + 包结构回读。

## 许可

MIT —— 见 [LICENSE](LICENSE)。
