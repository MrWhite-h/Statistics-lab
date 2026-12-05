---
id: m0c3
title: 0.3 matplotlib 入门
type: B
prev: [m0c2]
next: [m0c4]
---

统计课上的图不是装饰，而是论证的一部分。后续每学一个概念，几乎都会配一张图，用来展示分布形状、两组差距或样本量变化带来的影响。matplotlib 画出的图不一定美观，但在本地环境中运行稳定。掌握三件事即可满足本课程的需要，画布与坐标系的分工、三种常用图的选择、中文与保存的处理。

## figure 是画布，axes 是坐标系

`fig, ax = plt.subplots(figsize=(6.8, 3.8))` 一次返回两个对象，整张画布 `fig` 和其中一块坐标系 `ax`。`ax.hist(...)`、`ax.plot(...)`、`ax.scatter(...)` 都绘制在 `ax` 上。需要并排两张图时，写 `fig, axes = plt.subplots(1, 2, figsize=(10.4, 3.8))`，再用 `axes[0]`、`axes[1]` 分别绘制。

图上的文字各有对应的设置函数。`ax.set_title()` 设置标题，`ax.set_xlabel()` 设置横轴标签，`ax.set_ylabel()` 设置纵轴标签。单位写在括号内，"月收入（万元）"比"月收入"更清楚，读者不需要推测。绘图之前先确定这张图要回答什么问题，再决定图的类型与需要保留的元素。

## 三种图够用很久

- **折线 `plot`**：横轴为时间或顺序时使用。连续 30 天的气温用折线可以清楚看出升降；改成散点则无法体现先后。
- **直方 `hist`**：观察一个变量的分布。把 500 个身高分成 20 段，统计每段的人数，柱高就是人数。它回答大多数值集中在哪里、尾部向哪一侧延伸。
- **散点 `scatter`**：观察两个变量之间的关系。100 个学生的身高与体重，每个点代表一个人，整体呈上升趋势，说明身高较大者体重通常也较大。

图形类型选择不当会导致误读。折线连接的是顺序，若横轴为性别之类的类别，连线没有意义。一张图只回答一个问题，同时放入三个变量会让读者难以抓住重点。

## 中文与保存：两个常见问题

默认字体不含中文字形，标题中的中文会显示为方块。课程内核已经设置 `plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]`，并把 `axes.unicode_minus` 设为 False，负号才不会显示为乱码。自己编写脚本时需要补上这两行。

保存使用 `save_fig("通勤时间分布")`，图片存入 `figures/` 并打印完整路径。临时插入报告时，也可以用 `fig.savefig("out.png", dpi=150, bbox_inches="tight")`。dpi 控制清晰度，150 已经足够，300 更适合打印；`bbox_inches="tight"` 会裁掉四周白边。

> 画完后缩到手机尺寸检查一次，标题仍可辨认、两根轴仍可读，这张图就可以使用。

## 示例：一张图上的三处文字

下面这张图是 400 个模拟考试成绩的直方图。示例用 `callout` 分别指向标题、横轴与纵轴。这三处是绘图时最容易遗漏的部分。

> **本段用到**，`np.random.default_rng()` 生成随机数；`np.clip()` 限制取值范围；`ax.hist()` 画直方图；`ax.axvline()` 画均值参照线；`ax.set_title()`、`ax.set_xlabel()`、`ax.set_ylabel()` 设置标题与坐标轴；`callout()` 添加箭头注记。

![图](../assets/figures/m0c3.png)

```python demo
import numpy as np
import matplotlib.pyplot as plt
from statviz import callout, note

# 400 个模拟成绩，限制在 40 到 100 分之间
rng = np.random.default_rng(7)
scores = np.clip(rng.normal(72, 9, 400), 40, 100)

# 画布与坐标系
fig, ax = plt.subplots(figsize=(7.2, 3.8))
ax.hist(scores, bins=18, color="#bfdbfe", edgecolor="white", linewidth=0.6)
ax.axvline(scores.mean(), color="#d97706", ls="--", lw=1.5)

# 标题与两根坐标轴，单位写在括号里
ax.set_title("400 人的模拟考试成绩：中心在 72 附近")
ax.set_xlabel("分数（分）")
ax.set_ylabel("人数（人）")
ymax = ax.get_ylim()[1] * 1.3
ax.set_ylim(0, ymax)

# 三处注记：坐标轴用 axes fraction，直接指向轴线
callout(ax, "① 标题：这张图在讲什么", (0.5, 0.98), "data", slot="upper right", xycoords="axes fraction")
callout(ax, "② 横轴：分数的单位是分", (0.92, 0.0), "ref", slot="lower right", xycoords="axes fraction")
callout(ax, "③ 纵轴：这一段有几个人", (0.0, 0.55), "warn", slot="middle left", xycoords="axes fraction")

note(title="一眼看懂三处文字", x="分数（分）", y="人数（人）",
     numbers={"均值": scores.mean(), "样本量": scores.size},
     read="横轴是分数、纵轴是人数，柱子集中在 60～85，最高的一段在 70 出头，橙色虚线是均值。",
     explain="标题说明对象与结论，两根坐标轴各带单位，读者不需要推测。")
```

三条注记完成后，一张图的基本信息就齐全了。标题说明这张图在讲什么，横轴说明分数，纵轴说明人数。以后每画一张图，按这三个位置检查一遍。

```quiz
q: 想看清 500 个人身高的分布形状，应该用哪种图？
options: [折线图, 直方图, 散点图, 饼图]
answer: 直方图
explain: 直方图把数值分成若干区间并统计每段人数，正好回答分布形状。折线适合观察随时间的变化，散点观察两个变量之间的关系。
```
