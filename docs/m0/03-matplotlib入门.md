---
id: m0c3
title: 0.3 matplotlib 入门
type: B
prev: [m0c2]
next: [m0c4]
---

统计图不是装饰，而是论证的一部分。后续每学一个概念，几乎都会配图展示分布、趋势或差异。matplotlib 画出的图不一定美观，但运行稳定；本节用 0.2 的含噪正弦信号，跑通波形、散点与残差直方图。

## 画布与坐标系

`fig, ax = plt.subplots()` 返回整张画布 `fig` 和一块坐标系 `ax`；`ax.plot(...)`、`ax.scatter(...)`、`ax.hist(...)` 都画在 `ax` 上。需要并排两张图时写 `fig, axes = plt.subplots(1, 2)`，再用 `axes[0]`、`axes[1]` 分别绘制。`ax.set_title()`、`ax.set_xlabel()`、`ax.set_ylabel()` 分别设置标题与两根坐标轴，单位写在括号内。

## 波形、散点与残差直方图

仍用 $y=\sin(2x)+\varepsilon$，其中 $\varepsilon$ 的标准差为 0.3。左图用 `ax.plot` 画模型曲线，用 `ax.scatter` 叠加每隔 10 个取一个的含噪观测；右图用 `ax.hist` 画残差 $y-\sin(2x)$ 的分布。三种图的分工不同，`plot` 看模型随 $x$ 的变化，`scatter` 检查单个观测偏离模型的程度，`hist` 看残差的整体分布；示例每隔 10 个点画一个散点，避免 200 个点挤在一起。标题说明对象，坐标轴写单位，读者不需要猜测。

matplotlib 默认字体不含中文字形，中文会显示为方块。示例先设置 `plt.rcParams["font.sans-serif"]` 与 `axes.unicode_minus`，再绘图。保存用 `plt.savefig("signal.png", dpi=150, bbox_inches="tight")`；实际写文件时把内存缓冲区换成目标路径，例如 `figures/signal.png`，目录不存在时先创建。末尾的 `note(...)` 先登记读图卡，0.4 节会解释其字段。

示例先用 `plt.tight_layout()` 调整子图间距，再保存；图上的中文、标题和单位要能脱离正文独立阅读。残差均值应接近 0，残差直方图不应有明显偏斜，也不应随 $x$ 呈现趋势；若出现这些结构，说明模型形式或噪声假设需要检查。

> **本段用到**，`np.random.default_rng()` 生成噪声；`np.sin()` 计算模型；`ax.plot()` 画曲线；`ax.scatter()` 画观测点；`ax.hist()` 画残差直方图；`ax.axvline()` 画零参照线；`plt.savefig()` 保存图像；`note()` 登记读图卡。

![图](../assets/figures/m0c3.png)

```python demo
import numpy as np
import matplotlib.pyplot as plt
from io import BytesIO
from statviz import note

# 中文字体与负号显示
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

# 生成与 0.2 相同的含噪正弦信号
rng = np.random.default_rng(7)
x = np.linspace(0, 4 * np.pi, 200)
y = np.sin(2 * x) + rng.normal(0, 0.3, x.size)
resid = y - np.sin(2 * x)

fig, axes = plt.subplots(1, 2, figsize=(10.2, 3.6))
ax_wave, ax_hist = axes

# 左图：模型曲线与含噪观测
ax_wave.plot(x, np.sin(2 * x), color="#d97706", lw=1.6, label="模型 sin(2x)")
ax_wave.scatter(x[::10], y[::10], s=14, color="#1d4ed8", alpha=0.7, label="含噪观测")
ax_wave.set_xlabel("时间 x（任意单位）")
ax_wave.set_ylabel("y（任意单位）")
ax_wave.set_title("含噪正弦信号")
ax_wave.legend(fontsize=8)

# 右图：残差直方图
ax_hist.hist(resid, bins=20, color="#bfdbfe", edgecolor="white")
ax_hist.axvline(0, color="#d97706", ls="--", lw=1.2)
ax_hist.set_xlabel("残差 y - sin(2x)（任意单位）")
ax_hist.set_ylabel("次数")
ax_hist.set_title("残差分布")

plt.tight_layout()
buf = BytesIO()
plt.savefig(buf, format="png", dpi=150, bbox_inches="tight")
print("PNG 字节数:", buf.tell())

note(title="含噪正弦与残差", x="时间 x（任意单位）", y="y（任意单位）",
     numbers={"残差均值": resid.mean(), "残差标准差": resid.std(ddof=1), "样本量": x.size},
     read="左图橙色曲线是模型，蓝点是含噪观测；右图残差围绕 0 分布。",
     explain="残差直方图用来检查噪声是否近似零均值、同方差，以及模型是否漏掉结构。")
```
