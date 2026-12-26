# Case 06 — 两张双轴组合图

一份研究报告页：一个标题、一段正文，以及两张"柱状体量 + 折线增速"的双轴图。

| 文件 | 说明 |
|---|---|
| `source.png` | 输入截图，1920 × 1080 px |
| `layout_plan.json` | 语义化方案：10 个元素，其中 2 个是组合图 |
| `outputs/reconstructed.pptx` | 交付件：2 个原生组合图、6 个文本框、1 个菱形预设、1 个 logo 裁图 |
| `outputs/reconstruction.svg` | 同一份方案绘制的矢量孪生件 |
| `outputs/preview.png` | 由 Pillow 渲染的方案预览，全程不依赖 Office |
| `compare.png` | 上：原图；下：重建结果 |

![上为原图，下为重建结果](compare.png)

## 一个元素、两个绘图区、两条坐标轴

组合图就是 **一个** `"type": "chart"` 元素。每个系列自己声明属于哪个绘图区、读哪条轴；`value_axis`
是左轴，`secondary_axis` 是右轴：

```json
{
  "id": "c_beds",
  "type": "chart",
  "chart": "combo",
  "plot_inner": [53.9, 18, 743.4, 500],
  "categories": ["2016", "2017", "2018", "2019", "2020", "2021", "2022"],
  "series": [
    { "name": "床位", "kind": "bar", "values": [29.5, 30.9, 29.1, 30.5, 33.0, 30.4, 37.7],
      "color": "#1C9FD3", "label_format": "0.00", "label_color": "#21718B" },
    { "name": "增速", "kind": "line", "axis": "secondary",
      "values": [-0.084, 0.047, -0.058, 0.048, 0.082, -0.078, 0.2401],
      "color": "#EB8A21", "line_width": 3.5, "label_format": "0.00%", "label_color": "#8A5A1E" }
  ],
  "value_axis": { "min": 0, "max": 40, "unit": 5 },
  "secondary_axis": { "min": -0.15, "max": 0.3, "unit": 0.05, "format": "0%;-0%" },
  "data_labels": true, "gap_width": 232, "legend": "bottom"
}
```

方案里是一个元素，PPT 里是一个图表部件里装着 **两个** 绘图区。`plan_to_pptx.py` 先用"全部系列都是柱"
建图（这样内嵌工作簿里确实有这两列数据），再把折线系列搬进独立的 `<c:lineChart>`，并补上右轴：

```
ppt/charts/chart1.xml   <c:barChart>…<c:lineChart>… <c:catAx> ×2 <c:valAx> ×2
ppt/charts/chart2.xml   同上，9 个分类
ppt/embeddings/Microsoft_Excel_Sheet1.xlsx   每张图两列数据，"编辑数据"能看到真实数字
ppt/media/image1.png    亿欧 / 昂东数智 logo（全篇唯一的位图）
```

所以在 PowerPoint 里，柱子、折线、主轴、次轴、图例、以及两种不同的标签格式（柱子 `0.00`、折线 `0.00%`）
都是原生图表对象：改工作簿里的增速数字，折线、它的标签和右轴会一起重绘。

`qa_pptx_readback.py` 读回图内部件，核对两个绘图区、每个数值、两条轴的极值与步长、逐系列标签开关和
图例位置（`0 findings`）。

## 这条流水线要还原的细节

- **一张图上两套数据标签。** 柱子打印 `29.50`，折线打印 `-8.40%`，颜色和字号都不同。每个系列各自带
  `label_format` / `label_color` / `label_size`，写入端据此注入逐系列 `<c:dLbls>`，而不是全图一套。
- **右轴有自己的量纲。** 第一张图 `secondary_axis` 是 `-15 % … 30 %`、步长 5，第二张是 `0 … 70 %`、步长 10，
  都写成真正的 `<c:valAx axPos="r">`，与次分类轴交叉。
- **同一行两张图共用绘图区几何。** `plot_inner` 钉住共享的顶边（y = 396）与绘图区宽高，两张图的柱宽和
  绘图区高度严格一致。
- **图表内的中文排版。** 图表元素的 `font_family` 会贯穿刻度、图例与注入的数据标签（latin + `a:ea`），
  不会退回 Office 主题字体。

## 已知取舍

- 原稿手工挪过几个增速标签以避开柱标签。方案不建模逐点标签偏移：PowerPoint（与预览）按系列位置自行排布，
  因此个别百分比会比原图更贴近相邻标签。
- 增速由打印的柱值反算，而不是从折线上目测——即使原稿四舍五入略有出入，两张图仍然自洽。
- 两张图的绘图区都在方案里给了显式 `plot_inner`，因此 `align_plots.py` 在此无事可做。
