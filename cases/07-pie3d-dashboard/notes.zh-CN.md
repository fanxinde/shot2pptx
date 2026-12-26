# Case 07 — 竖版报告页上的三维饼图

一页 2024 年威胁态势长图（1080 × 1527 px，竖版）：上方是"柱状 + 折线"的漏洞趋势，下方是一张三色饼图。
共 70 个元素，其中 3 个是原生图表。

| 文件 | 说明 |
|---|---|
| `source.png` | 输入截图，1080 × 1527 px |
| `layout_plan.json` | 语义化方案：70 个元素，其中 3 个图表（column、line、pie3d） |
| `outputs/reconstructed.pptx` | 交付件：3 个原生图表部件、60+ 形状与文本框、1 个 logo 裁图 |
| `outputs/reconstruction.svg` | 同一份方案绘制的矢量孪生件 |
| `outputs/preview.png` | 由 Pillow 渲染的方案预览，全程不依赖 Office |
| `compare.png` | 上：原图；下：重建结果 |

![上为原图，下为重建结果](compare.png)

## 饼图是真三维饼图

```json
{
  "id": "chart_pie", "type": "chart", "chart": "pie3d",
  "plot_inner": [107, 46, 441, 258],
  "categories": ["超危", "高危", "中危", "低危"],
  "series": [{ "name": "占比", "values": [12.8, 34.9, 49.3, 2.9] }],
  "colors": ["#4E80BA", "#BD4D4C", "#99B958", "#786098"],
  "view3d": { "rotX": 30, "rotY": 0, "perspective": 30 },
  "pie3d": { "ry_ratio": 0.4626, "depth_ratio": 0.2392 }
}
```

`plan_to_pptx.py` 先按普通饼图建部件，再把绘图区改名为 `<c:pie3DChart>`、删掉 `<c:firstSliceAng>`
（三维饼图没有这个节点），并插入 `<c:view3D><c:rotX val="30"/>…<c:perspective val="30"/>`。
四块扇区仍然是逐点 `<c:dPt>` 填充，可以单独改色：

```
ppt/charts/chart1.xml   <c:barChart>   8 年 × 4 个风险等级
ppt/charts/chart2.xml   <c:pie3DChart> + <c:view3D> + 每块扇区一个 <c:dPt>
ppt/charts/chart3.xml   <c:lineChart>  总数折线，同分类、同 plot_inner
ppt/embeddings/…xlsx    三张数据表，饼图占比是可改的数字
```

于是在 PowerPoint 里，这张饼图就是一个三维饼图对象：改三维旋转角度、改数据表里的占比、给某一块扇区
单独换色，动的都是图表本身，而不是一张图片。

## 两个渲染器，同一种投影

SVG 与 Pillow 预览没有图表引擎，所以由 `charts.py` 自己挤出立体：顶面是按 `ry_ratio` 压扁的椭圆，
可见侧壁是下半弧带向下平移 `depth_ratio × r`，每段侧壁取扇区色加深到 80%。这两个参数只决定预览的
形状——交付件把真正的投影交给 PowerPoint 按 `view3D` 计算，所以预览与交付页看起来是同一张图，但不逐像素相同。

## 这一页的其余处理

- **"堆叠"其实是两个元素。** 柱状（`column`，四个风险等级）与总数折线（`line`，带圆点）是两个图表部件，
  共用同一个 `plot_inner`，折线正好压在柱子之上——与源图一致。也可以写成 combo；这里两组数据不共享量纲，
  源图本身也是两幅图叠放。
- **分类轴与数值轴全部关掉**（`value_axis_hidden`、`category_axis_hidden`、`category_ticks: false`），
  因为原图的年份标签和图例是另外的形状与文本。
- **60+ 个形状与文本框**承载页眉色块、小节标题、图例色块和正文——全部可编辑，没有一处是截图。

## 已知取舍

- 竖版 70 个元素：原稿的图例与扇区标签本身就是独立的文本/形状，因此保留实测盒子，而不是变成图表标签。
- 三维饼图的侧壁在两个非 Office 渲染器里是近似（见上）；真正的投影实体只有 PowerPoint 会画。
- 数值取打印的百分比（合计 100），因此 `"estimated"` 为 `false`。
