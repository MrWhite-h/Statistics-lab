---
id: m4c10
title: 附录：Bootstrap 与重采样
type: B
optional: true
prev: [m4c8]
next: []
---

公式法的区间依赖统计量的理论分布；中位数、相关系数、分位数之差没有简单公式。Bootstrap 换一个思路：把样本当作总体的替身，用重采样模拟抽样过程，用计算量换取适用范围。本附录为选修内容。

## 它解决什么问题

公式法区间需要统计量的标准误公式，或者假设它近似正态。中位数、相关系数、两个分位数之差、回归系数没有简单的标准误公式；数据偏斜时，对称的公式法区间也不合适。

Bootstrap 用样本自己模拟抽样：从原样本有放回地抽取同样多的观测，算出统计量，重复很多次，得到统计量的经验分布。它的用途包括：

- 估计标准误，不需要理论公式；
- 构造百分位区间，能保留偏斜与不对称；
- 估计偏差，比较重采样均值与原估计；
- 检查模型或分析流程的稳定性。

代价是计算量大，并且要求样本独立、能代表总体；样本本身有偏时，Bootstrap 只会重复这种偏差，不能纠正选择效应。

## 重采样

**通俗理解**，从原样本中有放回地抽取同样多的观测，得到一个新样本；原样本中出现两次的值，在新样本里可能出现零次、三次或更多次。每个新样本算出一个估计值，重复很多次，就得到估计值的分布。

**定义**，从容量为 $n$ 的样本中有放回地抽取 $n$ 个观测，得到一个重采样样本；重复 $B$ 次，每次重新计算统计量。

**通用符号**，第 $b$ 次重采样的估计记作 $\hat{\theta}^{*}_b$，重采样次数记作 $B$。

**公式**

$$
\widehat{SE}_{boot}=\sqrt{\frac{1}{B-1}\sum_{b=1}^{B}\left(\hat{\theta}^{*}_b-\bar{\hat{\theta}}^{*}\right)^2}
$$

## 百分位区间

**通俗理解**，把 $B$ 个重采样估计排序，砍掉两端各 2.5%，剩下中间 95% 的范围就是 95% 百分位区间。它不需要对称，也不需要理论分布。

**定义**，取重采样估计的第 2.5 与第 97.5 百分位。

**公式**

$$
\left[\hat{\theta}^{*}_{2.5\%},\ \hat{\theta}^{*}_{97.5\%}\right]
$$

## 一个右偏样本

30 次脉冲到达间隔明显右偏，均值远大于中位数。用 Bootstrap 重采样 2000 次，得到均值的标准误与百分位区间，并与公式法对照。两者宽度接近，位置略有偏移：Bootstrap 保留了偏斜形状，公式法强制对称。

> **本段用到**，`np.random.default_rng()` 生成随机数；`rng.integers(0, n, n)` 有放回抽取下标；`data[idx].mean()` 计算重采样均值；`np.percentile()` 求百分位区间；`ax.hist()` 画直方图；`ax.axvline()` 画区间边界；`callout()` 添加箭头注记。

![图](../assets/figures/m4c10.png)

```python demo
import numpy as np
import matplotlib.pyplot as plt
from statviz import callout, note

# 30 次脉冲到达间隔（秒），呈右偏
rng = np.random.default_rng(11)
data = np.round(rng.exponential(20.0, 30), 1)
n = data.size
print("样本均值 %.2f 秒，中位数 %.2f 秒" % (data.mean(), np.median(data)))

# 2000 次有放回重采样，每次算一个均值
B = 2000
boot_means = np.empty(B)
for b in range(B):
    idx = rng.integers(0, n, n)
    boot_means[b] = data[idx].mean()

se_boot = boot_means.std(ddof=1)
lo, hi = np.percentile(boot_means, [2.5, 97.5])
se_formula = data.std(ddof=1) / np.sqrt(n)
lo_f, hi_f = data.mean() - 1.96 * se_formula, data.mean() + 1.96 * se_formula
print("bootstrap 标准误 %.2f 秒" % se_boot)
print("95%% 百分位区间：[%.2f, %.2f]" % (lo, hi))
print("公式法区间：[%.2f, %.2f]" % (lo_f, hi_f))

# 画重采样分布与两组区间
fig, ax = plt.subplots(figsize=(7.8, 3.9))
ax.hist(boot_means, bins=40, color="#c7d2fe", edgecolor="white", linewidth=0.4)
ax.axvline(lo, color="#d97706", ls=":", lw=1.8)
ax.axvline(hi, color="#d97706", ls=":", lw=1.8)
ax.axvline(lo_f, color="#1d4ed8", ls="--", lw=1.2)
ax.axvline(hi_f, color="#1d4ed8", ls="--", lw=1.2)
ax.set_xlabel("重采样的样本均值（秒）")
ax.set_ylabel("出现次数")
ax.set_ylim(0, ax.get_ylim()[1] * 1.24)
ax.set_title("Bootstrap 重采样的均值分布")

callout(ax, "① 分布右侧拖长", (np.percentile(boot_means, 92),
                                ax.get_ylim()[1] * 0.40), "data", slot="upper left")
callout(ax, "② 橙色点线 = 百分位区间", (hi, ax.get_ylim()[1] * 0.66), "ref",
        slot="upper right")
callout(ax, "③ 蓝色虚线 = 公式法区间", (lo_f, ax.get_ylim()[1] * 0.22), "warn",
        slot="lower left")

note(title="Bootstrap 重采样分布", x="重采样的样本均值（秒）", y="出现次数",
     numbers={"bootstrap 标准误": se_boot, "区间下端": lo, "区间上端": hi},
     read="柱状分布在右侧拖出长尾，橙色点线标出中间 95%，蓝色虚线是对称的公式法区间。",
     explain="重采样保留了原始数据的偏斜形状，百分位区间因此不对称；公式法强制作对称假设，位置略有偏移。")
```

## 适用条件

Bootstrap 要求观测相互独立、样本能够代表总体。样本有偏时，重采样只会重复这种偏差，不能纠正选择效应；样本太小时，重采样结果也不可靠。参数维度高、后验没有解析形式时，需要改用 MCMC，见 6.5 节。

```quiz
q: Bootstrap 的核心操作是？
options: [从样本中有放回地重采样, 从总体中重新抽样, 增加样本量, 删除异常值]
answer: 从样本中有放回地重采样
explain: Bootstrap 把样本当作总体的替身，有放回抽取同样多的观测，用重采样分布近似统计量的抽样分布。
```

```quiz
q: 与公式法区间相比，Bootstrap 百分位区间的主要优势是？
options: [能反映分布的不对称, 计算量更小, 一定更窄, 不需要任何假设]
answer: 能反映分布的不对称
explain: Bootstrap 不假设统计量服从正态，因此能直接反映偏斜带来的区间不对称；它仍要求样本独立且有代表性。
```
