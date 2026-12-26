# 案例 04 —— 双纵轴看板

一张利润月度趋势看板：12 个月、3 个柱系列、2 个折线系列、左侧绝对值轴、右侧百分比轴、6 条虚线网格线，以及手工搭建的图例。

| 文件 | 说明 |
|---|---|
| `source.png` | 输入截图，2228 × 1030 px |
| `layout_plan.json` | 语义计划：29 个元素 —— 2 个图表、13 个文本框、8 条线、3 个圆点、3 个色块 |
| `outputs/reconstructed.pptx` | 交付物：2 个原生图表部件 + 27 个形状与文本框 |
| `outputs/reconstruction.svg` | 同一份 plan 生成的矢量孪生件 |
| `outputs/preview.png` | Pillow 按 PPT 语义渲染的预览，不需要 Office |
| `compare.png` | 上为源图，下为重建结果 |

![上为源图，下为重建结果](compare.png)

## 双轴图如何变成原生对象

源图是一个组合图：柱在左轴、折线在右轴。`python-pptx` 没有混合图 API，而本案例早于 `combo` 元素，
因此用**两个原生图表叠在同一个绘图区**（后来加入的 `combo` 元素只用一个部件、一份数据表，见
[案例 06](../06-combo-dual-axis/notes.zh-CN.md)）：

- `c_bars` —— `column` 图表，3 个系列、12 个分类，`value_axis` 0–100 步长 20，数据标签开启，`gap_width` 35；
- `c_lines` —— `line` 图表，2 个系列，所有坐标轴与网格关闭，带标记点，`0%` 数据标签；
- 两者共用 `plot_inner = [75, 8, 2032.32, 779]`（写入 `<c:manualLayout>`），因此绘图区逐像素对齐，折线点正好落在每组柱子的中间；
- 右侧百分比刻度（100% … 0%）是 6 个 `text` 元素 —— 本案例按"两个纯图表"建模，第二条刻度以文字承载，仍然可编辑（`combo` 元素自带 `secondary_axis`，见案例 06）；
- 6 条虚线网格、3 个色块、2 条线样例和图例文字都是独立的 `line` / `rect` / `text` 元素，因为源图图例是自定义排列而不是图表自带图例。

两个图表部件各自带嵌入式工作簿：改某个月的数值，柱子会动；改比率，折线和标签会动。

```bash
python skill/scripts/qa_pptx_readback.py cases/04-profit-dashboard/layout_plan.json \
    cases/04-profit-dashboard/outputs/reconstructed.pptx
# read-back: 29 elements, 0 finding(s)
```

## 已知限制

- 两张图表框重叠，上层图表的透明绘图区盖在下层之上；在 PowerPoint 里编辑时，先点中一根柱子，再用 Tab 切换到折线图。
- 百分比取自图上打印的标签，没有任何估算值，所以这份 deck 改数据是干净的。
- 右侧轴是文字而不是坐标轴：数据变化时它不会自动重算。
