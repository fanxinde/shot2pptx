# 案例 01 —— 饼图与产品照片

一张成本结构条幅：三个带标题的分区、一张 11 个占比的饼图、两张产品照片。

| 文件 | 说明 |
|---|---|
| `source.png` | 输入截图，929 × 318 px |
| `layout_plan.json` | 语义计划：9 个元素 |
| `outputs/reconstructed.pptx` | 交付物：3 个预设形状、3 个文本框、2 张裁图、1 个原生饼图 |
| `outputs/reconstruction.svg` | 由同一份 plan 生成的矢量孪生件 |
| `outputs/preview.png` | 用 Pillow 按 PPT 语义渲染的预览，不需要 Office |
| `compare.png` | 上为源图，下为重建结果 |

![上为源图，下为重建结果](compare.png)

## 饼图是图表，不是图片

这是本项目与"把图片描成形状"最本质的区别。整个饼图是**一个** `"type": "chart"` 元素 —— 单序列 `pie`，11 个分类，数值取自图上打印的百分比，逐扇区颜色取自源图采样，1.2 pt 白色分隔线，百分比标签，右侧图例：

```json
{
  "id": "chart_cost",
  "type": "chart",
  "chart": "pie",
  "categories": ["系统组装和检测", "多层绝缘系统", "…", "加氢及控制系统"],
  "series": [{ "name": "成本占比", "values": [4, 10, 14, 3, 8, 17, 3, 22, 10, 5, 4] }],
  "colors": ["#640000", "#B9B8A6", "#3D889A", "…"],
  "data_labels": "percent",
  "plot_inner": [47.72, 41.72, 194, 194]
}
```

打开产物检查包结构，饼图就是一个图表部件 + 一张数据表：

```
ppt/charts/chart1.xml                        <c:pieChart> + <c:cat>/<c:val> 缓存
ppt/charts/_rels/chart1.xml.rels             指向下面的工作簿
ppt/embeddings/Microsoft_Excel_Sheet1.xlsx   PowerPoint 里"编辑数据"打开的那张表
ppt/media/image1.png                         低温阀门照片（全篇唯一的位图之一）
ppt/media/image2.png                         真空泵照片
```

PowerPoint 里扇区颜色、百分比、图例都能改；改数据表里的数字，饼图会重算。`ppt/media/` 里没有任何"饼图的图片"。

## 在真实的办公软件里打开

同一份 `reconstructed.pptx` 在 WPS Office 里打开 —— 单击可以整页选中，饼图、深红标题条、文字、两张照片都是彼此独立的对象：

![在 WPS Office 中打开](proof-wps-office.png)

随后在应用内给图表换了一套图表样式（换的是图表样式，不是图片）。扇区跟随新配色、图例重新排布、标题出现 —— 位图做不到这些：

![被办公软件重新着色后的饼图](proof-chart-restyled.png)

## 其余决策

- 三条深红标题条是 `rect` 预设，填充 `#9B3519`、描边 `#730000`，都是源图采样值 —— 不是描边路径。
- 标题是独立文本框，SimHei 14 pt 粗体、居中、垂直居中，文字仍然是文字。
- 两张产品照片按测量框从源图裁出（`assets/asset_valve.png`、`assets/asset_pump.png`）：照片是唯一应该保持位图的东西。
- 未套用任何主题，所有颜色都是源图采样值。

## 已知限制

- 数值就是图上打印的百分比（合计 100），所以 `"estimated"` 为 `false` —— 没有从扇区角度反推任何数值。
- 用 `plot_inner` 钉住绘图区，因为 PowerPoint 自动排布绘图区和源图位置不一致。
