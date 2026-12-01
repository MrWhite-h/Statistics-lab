---
id: m8c3
title: 8.3 后验采样：MCMC 入门
type: B
prev: [m8c2]
next: [m8c4]
---

8.1 的后验能写成 Beta 分布，依靠的是 Beta 先验与二项似然的共轭关系。换一个稍复杂的模型，例如带多个预测变量的贝叶斯逻辑回归，或者一层套一层的分层模型，后验就很难写成已知分布。此时仍然需要后验均值、后验分位数和可信区间，MCMC 提供了通用的解法。

## 为什么需要 MCMC

后验密度的形状由先验与似然相乘决定，真正难算的是分母上的归一化常数。

$$
p(\theta\mid y)=\frac{p(y\mid\theta)p(\theta)}{\int p(y\mid\theta')p(\theta')\,\mathrm{d}\theta'}
$$

积分要对参数空间里每一个可能取值求和或求积。参数只有一两个时还能数值积分，参数增加到十几个、几十个时，网格数量随维数指数增长，直接积分不可行。

退一步看，实际需要的往往不是后验密度的完整表达式，而是后验均值、后验中位数、可信区间这类汇总。这些量都可以写成某个函数在后验分布下的期望。只要能拿到一串服从后验的样本 $\theta^{(1)},\dots,\theta^{(N)}$，期望就可以用样本平均近似。

$$
E[f(\theta)\mid y]\approx\frac{1}{N}\sum_{i=1}^{N}f\left(\theta^{(i)}\right)
$$

于是问题从计算积分变成获取样本。MCMC 解决的正是这件事，它不需要知道归一化常数，只需要一个与后验密度成正比的函数。

## 马尔可夫链蒙特卡罗的基本思想

**通俗理解**，让一个点在参数空间里随机走动。它在某个区域停留的时间越长，说明该区域的后验密度越高。走得足够久之后，路径上留下的点就近似服从后验分布，把这些点收集起来当作样本使用。

**定义**，构造一条马尔可夫链，使它的平稳分布恰好是目标后验分布 $\pi(\theta)=p(\theta\mid y)$。从任意初值出发迭代足够多步，链上各时刻的取值近似服从 $\pi$。

**通用符号**，第 $t$ 步的取值记作 $\theta^{(t)}$，从 $\theta$ 转移到 $\theta'$ 的概率记作 $P(\theta\to\theta')$，目标分布记作 $\pi$。

**公式**，平稳分布满足

$$
\pi(\theta')=\int \pi(\theta)P(\theta\to\theta')\,\mathrm{d}\theta
$$

这条式子说的是，链运行到稳定状态以后，每一处点的"流入量"与"流出量"相等，整体分布不再变化。MCMC 的样本前后相关，并非独立样本，所以有效样本量通常小于迭代次数，这一点在评估精度时要记住。

## Metropolis-Hastings 算法

**通俗理解**，每一步先随机提议一个新位置。新位置的后验密度更高就接受，更低也按一定比例接受。允许偶尔走向更低的区域，链才不会卡在局部高点，长时间停留的分布才与后验一致。

**定义**，Metropolis-Hastings 算法从提议分布 $q(\theta'\mid\theta)$ 中生成候选值，再按接受概率决定是否移动，转移核由提议分布与接受概率共同确定。

**通用符号**，当前值记作 $\theta$，候选值记作 $\theta'$，目标密度记作 $\pi(\theta)$，提议密度记作 $q(\theta'\mid\theta)$。

**公式**

$$
\alpha(\theta,\theta')=\min\left(1,\ \frac{\pi(\theta')\,q(\theta\mid\theta')}{\pi(\theta)\,q(\theta'\mid\theta)}\right)
$$

采样时用正态随机游走作为提议，$\theta'=\theta+\varepsilon$，其中 $\varepsilon\sim N(0,\sigma^2)$。正态分布关于 0 对称，因此 $q(\theta\mid\theta')=q(\theta'\mid\theta)$，提议密度在比值中约掉，接受概率化简为后验密度之比。

$$
\alpha(\theta,\theta')=\min\left(1,\ \frac{\pi(\theta')}{\pi(\theta)}\right)
$$

实际计算时后验密度很小，连乘容易下溢，因此全程取对数。

$$
\log\alpha=\min\left(0,\ \log\pi(\theta')-\log\pi(\theta)\right)
$$

算法按下列顺序执行。

1. 选择初值 $\theta_0$、提议步长 $\sigma$、总迭代次数 $N$ 与 burn-in 长度 $m$；
2. 从 $\theta+\varepsilon$ 生成候选值 $\theta'$；
3. 计算对数接受率 $\log\alpha$；
4. 抽取 $u\sim\mathrm{Uniform}(0,1)$，若 $\log u<\log\alpha$ 则接受，$\theta$ 更新为 $\theta'$，否则保持不变；
5. 记录当前 $\theta$；
6. 重复第 2 步至第 5 步，最后丢弃前 $m$ 个记录。

步长决定接受率。步长太小，几乎每步都接受，链移动缓慢，样本高度相关；步长太大，候选值经常落在低密度区，绝大多数提议被拒绝，链长时间不动。一维随机游走的经验范围是接受率 0.2 到 0.5，多维问题的最优接受率更低，接近 0.234。步长可以在预热阶段调整，收敛之后再固定下来。

## burn-in 与收敛判断

**通俗理解**，链从初值出发，最初若干步还带着起点的痕迹。丢弃这一段，后面的样本才更接近后验。

**定义**，burn-in 是正式采样前丢弃的初始迭代次数，目的是消除初值的影响。丢弃之后仍需检查链是否稳定，burn-in 本身不是收敛的证明。

**通用符号**，迭代总数记作 $N$，丢弃的前 $m$ 次记作 burn-in，参与统计的样本为 $\{\theta^{(m+1)},\dots,\theta^{(N)}\}$。

判断一条链是否可信，常用四种检查。第一种是 trace 图，横轴为迭代次数，纵轴为参数的当前取值。收敛的链看起来像毛毛虫，围绕一条水平线上下抖动，没有上升或下降的趋势，也没有长时间停在同一处。第二种是接受率，落在 0.2 到 0.5 之间通常说明步长合适。第三种是多条链对照，用不同的初值各跑一条，收敛之后几条链应当重叠在一起，如果各自停在不同的峰上，说明链还没有探索完整个后验。第四种是与已知结果对照，本例的后验可以解析求出，直接比较样本与理论分布，这是最有力的检查。

自相关与有效样本量也值得关注。相邻样本高度相关时，两万个样本的信息量可能只相当于几千个独立样本。常用的汇总量是 $\hat R$，它比较链内方差与链间方差，接近 1 说明各条链一致，通常以小于 1.01 作为参考。

## 硬币例子

先验取 Beta(2,8)，相当于先看过 10 次实验、其中 2 次成功，先验均值为 0.2。观测到 10 次抛掷中 7 次正面、3 次反面，解析后验为 Beta(2+7, 8+3) = Beta(9,11)，均值 9/20 等于 0.45。下面用 Metropolis-Hastings 采样 20000 次，丢弃前 1000 次，再与解析结果对照。

> **本段用到**，`rng.normal(0, 步长)` 生成对称随机游走的候选值；`np.log(rng.random()) < 对数接受率` 判断是否接受；`np.empty()` 预分配轨迹数组；`chain[burn:]` 丢弃 burn-in；`np.percentile()` 求百分位区间；`math.gamma()` 计算解析 Beta 密度；`ax.plot()` 画 trace 图与密度曲线；`callout()` 添加箭头注记。

![图](../assets/figures/m8c3.png)

```python demo
import math

import matplotlib.pyplot as plt
import numpy as np

from statviz import callout, note

# 数据与先验：10 次抛掷中 7 次正面，先验 Beta(2,8)
heads, tails = 7, 3
a0, b0 = 2, 8


def log_post(theta):
    """未归一化的对数后验：Beta(2,8) 先验乘以二项似然。"""
    if theta <= 0 or theta >= 1:
        return -np.inf
    return (a0 + heads - 1) * np.log(theta) + (b0 + tails - 1) * np.log(1 - theta)


rng = np.random.default_rng(2026)
n_steps, burn = 20000, 1000
step_sd = 0.30          # 正态随机游走的步长
theta = 0.5             # 链的起点
chain = np.empty(n_steps)
accepted = 0

for i in range(n_steps):
    proposal = theta + rng.normal(0, step_sd)          # 对称提议
    log_ratio = log_post(proposal) - log_post(theta)
    if np.log(rng.random()) < log_ratio:               # 按接受概率决定是否移动
        theta = proposal
        accepted += 1
    chain[i] = theta

keep = chain[burn:]      # 丢掉前 1000 次
acc_rate = accepted / n_steps
mean_ = keep.mean()
lo, hi = np.percentile(keep, [2.5, 97.5])


def beta_pdf(x, a, b):
    """解析后验 Beta(9,11) 的密度，用于与抽样结果对照。"""
    coef = math.gamma(a + b) / (math.gamma(a) * math.gamma(b))
    return coef * x ** (a - 1) * (1 - x) ** (b - 1)


grid = np.linspace(0.001, 0.999, 400)
fig, (ax0, ax1) = plt.subplots(1, 2, figsize=(10.8, 3.9))
fig.subplots_adjust(top=0.82, bottom=0.18, wspace=0.24, left=0.07, right=0.98)

# 左：trace 图，检查链是否稳定
ax0.plot(np.arange(burn, n_steps), keep, color="#0f766e", lw=0.5, alpha=0.8)
ax0.axhline(0.45, color="#d97706", ls="--", lw=1.4)
ax0.set_ylim(0, 1)
ax0.set_xlabel("迭代次数（已去掉前 1000 次）")
ax0.set_ylabel("θ 的当前取值")
ax0.set_title("trace 图：链在 0.45 附近上下抖动")

# 右：后验直方图与解析密度曲线
ax1.hist(keep, bins=50, density=True, color="#bfdbfe",
         edgecolor="white", linewidth=0.3)
ax1.plot(grid, beta_pdf(grid, 9, 11), color="#dc2626", lw=1.8)
ax1.axvline(mean_, color="#d97706", ls="--", lw=1.4)
ax1.set_xlabel("θ")
ax1.set_ylabel("概率密度")
ax1.set_title("后验直方图与解析密度几乎重合")

callout(ax0, "① 没有上升或下降趋势", (n_steps * 0.55, 0.78), "data", slot="upper right")
callout(ax1, "② 直方图 = 抽样结果", (0.30, 2.2), "data", slot="upper left")
callout(ax1, "③ 红线 = Beta(9,11) 密度", (0.62, 3.0), "warn", slot="upper right")

print("接受率 %.3f" % acc_rate)
print("后验均值 %.3f，95%% 百分位区间 [%.3f, %.3f]" % (mean_, lo, hi))
print("解析后验 Beta(9,11) 均值 %.3f" % (9 / 20))

note(title="MCMC 采样结果", x="迭代次数 / θ", y="θ / 概率密度",
     numbers={"接受率": acc_rate, "后验均值": mean_, "区间下限": lo,
              "区间上限": hi, "解析均值": 0.45},
     read="左图链条围着 0.45 上下抖动、没有趋势；右图蓝色直方图与红色解析曲线几乎重合，橙色虚线是后验均值。",
     explain="采样 20000 次并丢弃前 1000 次后，后验均值与 95% 区间同解析后验 Beta(9,11) 基本一致，说明链已经收敛。")
```

输出中的接受率约 0.41，后验均值约 0.45，95% 百分位区间约 $[0.24,0.66]$。与解析后验相比，均值几乎相同，区间只差在抽样误差范围内。trace 图没有趋势，直方图与红色曲线贴合，三条证据共同支持链已收敛。

如果换一个随机种子或者换一个初值，结果应当只在小数点后第二位附近变动。若变动明显，说明迭代次数不够，需要加长链或改进提议步长。

```quiz
q: trace 图呈现出持续上升的趋势，最可能说明什么？
options: [链还没有收敛, 链已经收敛, 步长一定太小, 后验均值一定是 0.45]
answer: 链还没有收敛
explain: 收敛的 trace 图应当围绕水平线上下抖动、没有趋势。持续上升说明链仍在向高密度区域移动，前一段样本不能当作后验样本使用，应当延长预热或检查步长。
```
