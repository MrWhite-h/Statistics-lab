---
id: m4c4
title: 4.4 Bootstrap 与重采样
type: B
prev: [m4c3]
next: [m4c5]
---

公式法要求知道统计量的抽样分布。均值有中心极限定理，比例有大样本近似，中位数、相关系数、两个分位数之差却没有简单的公式。Bootstrap 换一个思路，不再推导公式，直接用样本模拟抽样过程，用计算量换取适用范围的扩大。

## 重采样

**通俗理解**，把样本当作总体的替身，从样本中有放回地抽取同样多的观测，得到一个大小相同的新样本。原样本中出现两次的值，在新样本里可能出现零次、三次或更多次。每个新样本都算出一个估计值，重复很多次，就得到估计值的分布。

**定义**，从容量为 $n$ 的原样本中有放回地抽取 $n$ 个观测，得到一个重采样样本，重复 $B$ 次，每次重新计算统计量。

**通用符号**，第 $b$ 次重采样得到的估计记作 $\hat{\theta}^{*}_b$，重采样次数记作 $B$。

**公式**

$$
\widehat{SE}_{boot} = \sqrt{\frac{1}{B-1}\sum_{b=1}^{B}\left(\hat{\theta}^{*}_b-\bar{\hat{\theta}}^{*}\right)^2}
$$

Bootstrap 标准误就是重采样估计值的标准差。它不需要 $\sigma$，也不需要分布假设，只需要样本能够近似代表总体这一前提。

## 百分位区间

**通俗理解**，把 $B$ 个重采样估计值排序，砍掉两端各 2.5%，剩下中间 95% 的范围，就是 95% 的百分位区间。

**定义**，取重采样估计值的第 2.5 与第 97.5 百分位，构成 95% 的百分位区间。

**通用符号**，记作 $[\hat{\theta}^{*}_{2.5\%},\ \hat{\theta}^{*}_{97.5\%}]$。

**公式**

$$
\left[\hat{\theta}^{*}_{2.5\%},\ \hat{\theta}^{*}_{97.5\%}\right]
$$

百分位区间不需要对称，也不需要知道统计量的理论分布。它的形状由重采样分布直接决定，偏斜的数据会得到偏斜的区间。

## 与公式法的对比

公式法假设统计量近似正态，区间一定关于点估计对称。数据右偏时，真实的抽样分布往往也右偏，对称区间在左侧偏短、右侧偏长。Bootstrap 复制了抽样分布的形状，百分位区间可以不对称，这是它的主要优势。

代价有三点。计算量大，$B=2000$ 需要重采样两千次并计算两千次统计量；样本太小时不可靠，容量不足 10 的样本无法代表总体，重采样的结果也没有参考价值；样本本身有偏时，重采样只会重复这种偏差，Bootstrap 不能纠正抽样偏差。

适用条件可以概括为两条，观测相互独立，样本能够代表总体。满足这两条时，Bootstrap 对中位数、相关系数、分位数、回归系数一视同仁，不必为每个统计量单独推导公式。

## 一个右偏样本

30 个服务等待时间的样本，均值 21.8 分钟，中位数 15.2 分钟，均值远大于中位数，说明分布明显右偏。用 Bootstrap 重采样 2000 次，得到均值的标准误 3.82 分钟，95% 百分位区间为 14.70 到 29.70。用公式法得到 14.05 到 29.45，宽度接近，位置整体偏左约 0.5 分钟。差异来自右偏，对称的公式把左端拉得比实际更远。

> **本段用到**，`np.random.default_rng()` 生成随机数；`rng.integers(0, n, n)` 有放回地抽取下标；`data[idx].mean()` 计算重采样均值；`boot.mean()`、`boot.std(ddof=1)` 求重采样分布的中心与标准误；`np.percentile(boot, [2.5, 97.5])` 求百分位区间；`ax.hist()` 画直方图；`ax.axvline()` 画区间边界；`callout()` 添加箭头注记。

![图](../assets/figures/m4c4.png)

```python demo
import numpy as np
import matplotlib.pyplot as plt
from statviz import callout, note

# 30 个服务等待时间（分钟），右偏，少数订单等待很久
rng = np.random.default_rng(11)
data = np.round(rng.exponential(20.0, 30), 1)
n = data.size
print("样本均值 %.2f 分钟，中位数 %.2f 分钟" % (data.mean(), np.median(data)))

# 重采样 2000 次，每次有放回抽 30 个观测，记录均值
B = 2000
boot_means = np.empty(B)
for b in range(B):
    idx = rng.integers(0, n, n)
    boot_means[b] = data[idx].mean()

se_boot = boot_means.std(ddof=1)
lo, hi = np.percentile(boot_means, [2.5, 97.5])
print("bootstrap 标准误 %.2f 分钟" % se_boot)
print("95%% 百分位区间：[%.2f, %.2f]" % (lo, hi))

# 公式法区间，用于对照
se_formula = data.std(ddof=1) / np.sqrt(n)
lo_f, hi_f = data.mean() - 1.96 * se_formula, data.mean() + 1.96 * se_formula
print("公式法区间：[%.2f, %.2f]" % (lo_f, hi_f))

fig, ax = plt.subplots(figsize=(7.8, 3.9))
ax.hist(boot_means, bins=40, color="#c7d2fe", edgecolor="white", linewidth=0.4)
ax.axvline(lo, color="#d97706", ls=":", lw=1.8)
ax.axvline(hi, color="#d97706", ls=":", lw=1.8)
ax.axvline(lo_f, color="#1d4ed8", ls="--", lw=1.2)
ax.axvline(hi_f, color="#1d4ed8", ls="--", lw=1.2)
ax.set_xlabel("重采样的样本均值（分钟）")
ax.set_ylabel("出现次数")
ax.set_title("2000 次 Bootstrap 重采样的均值分布")
ax.set_ylim(0, ax.get_ylim()[1] * 1.24)

callout(ax, "① 分布右侧拖长", (np.percentile(boot_means, 92),
                                ax.get_ylim()[1] * 0.42), "data", slot="upper left")
callout(ax, "② 橙色点线 = 百分位区间", (hi, ax.get_ylim()[1] * 0.62), "ref",
        slot="upper right")
callout(ax, "③ 蓝色虚线 = 公式法区间", (lo_f, ax.get_ylim()[1] * 0.25), "warn",
        slot="lower left")

note(title="Bootstrap 重采样分布", x="重采样的样本均值（分钟）", y="出现次数",
     numbers={"bootstrap 标准误": se_boot, "百分位区间下端": lo,
              "百分位区间上端": hi},
     read="蓝色柱子的分布在右侧拖出一条长尾，橙色点线标出中间的 95%，蓝色虚线是对称的公式法区间。",
     explain="重采样分布保留了原始数据的偏斜形状，因此百分位区间不对称；公式法强制作对称假设，位置略有偏移。")
```

图中的分布本身也说明问题。① 指出右侧拖长的尾部，② 是两条橙色点线，它们标出重采样分布的中间 95%，③ 是蓝色虚线标出的对称区间。若抽样分布完全对称，橙线与蓝线会重合；实际是橙线整体右移。Bootstrap 把这个形状直接读出来，不需要正态假设。

当参数维度较高、后验分布没有解析形式时，连重采样也无法直接构造，需要借助马尔可夫链蒙特卡洛方法，这部分内容见 8.3 节。

```quiz
q: Bootstrap 的核心操作是？
options: [从总体中重新抽样, 从样本中有放回地重抽样, 增加样本量, 删除异常值]
answer: 从样本中有放回地重抽样
explain: Bootstrap 把样本当作总体的替身，有放回地抽取同样多的观测，用重采样分布近似统计量的抽样分布。
```

```quiz
q: 与公式法置信区间相比，Bootstrap 百分位区间的主要优势是？
options: [不需要任何假设, 能反映分布的不对称, 计算量更小, 一定更窄]
answer: 能反映分布的不对称
explain: Bootstrap 仍然要求观测独立同分布且样本有代表性，但它不假设统计量服从正态，因此能直接反映偏斜带来的区间不对称。
```
