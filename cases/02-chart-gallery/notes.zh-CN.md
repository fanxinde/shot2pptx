# 案例 02 —— 六面板图表页

一页六个面板：簇状柱、堆积柱、百分比堆积柱，下面三个是放射类图表。

| 文件 | 说明 |
|---|---|
| `source.png` | 输入截图，1450 × 644 px |
| `layout_plan.json` | 语义计划：191 个元素 |
| `outputs/reconstructed.pptx` | 交付物：3 个原生图表部件 + 188 个原生形状与文本框 |
| `outputs/reconstruction.svg` | 同一份 plan 生成的矢量孪生件 |
| `outputs/preview.png` | Pillow 按 PPT 语义渲染的预览，不需要 Office |
| `compare.png` | 上为源图，下为重建结果 |

![上为源图，下为重建结果](compare.png)

## 逐面板说明

**上排 —— 原生图表。** 三个真正的图表部件，各带一张数据表：

```
ppt/charts/chart1.xml   barChart，7 个系列        +  ppt/embeddings/Microsoft_Excel_Sheet1.xlsx
ppt/charts/chart2.xml   barChart，6 个系列，堆积            +  …Sheet2.xlsx
ppt/charts/chart3.xml   barChart，6 个系列，0–100% 轴       +  …Sheet3.xlsx
ppt/media/              空 —— 整页没有任何位图
```

- `chart1` 用"一个区域一个系列"承载逐类颜色，于是图例的名称和颜色与源图一致。
- `chart2` 是 `"stacked": true`；`chart3` 再加一条 `0–100%` 数值轴 —— 这就是 PowerPoint 表达百分比堆积柱的方式。

**下排 —— PowerPoint 没有对应的图表类型。** 极坐标柱、放射堆积柱、放射堆积扇形都不是原生图表类型。与其用图片冒充，不如按像素测得的数据用原生预设重建：

- 面板 4：7 个同心 `block_arc` 环，一个区域一环，扫角 = `数值 / 150000 × 360°`；
- 面板 5：7 个角度扇区，每个扇区 6 段堆叠 `block_arc` —— 共 42 段弧，每个"区域×品类"一段；
- 面板 6：7 个 `pie` 扇形 + 35 段 `block_arc` 层。

合计 84 个 `block_arc` 预设、7 个 `pie` 形状。每个弧都保留起始角、结束角和厚度这三个可调句柄，三个渲染器读的是同一组 `angles` / `thickness` 字段，所以结果一致。

## 已知限制

- 下排是**形状，不是图表**：弧可以换色、改角度，但没有数据表可编辑，因为 PowerPoint 里没有可挂载数据的极坐标图。这是"图表必须是图表"这条规则唯一无法满足的地方，plan 里逐元素标注了。
- 这些数值是测量得来的（`"estimated": true`）：放射堆积内部的分段边界按像素环带读出，精度约为一环。
- `chart1` 里每个分类可见的柱子落在自己的系列槽位而不是分类中心（两端偏差约三个柱宽）—— 这是"逐类颜色用系列承载"的代价，预览里看到的偏移和 PowerPoint 里会看到的完全一致。
