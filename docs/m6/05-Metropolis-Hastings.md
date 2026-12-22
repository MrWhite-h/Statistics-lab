---
id: m6c5
title: 6.5 Metropolis-Hastings 算法
type: B
prev: [m6c4]
next: [m6c6]
---

Metropolis-Hastings 是构造 MCMC 的通用方法：从当前位置提议一个新点，按后验概率比决定接受还是拒绝。它的关键好处是——后验的归一化常数在比值里约掉了。

## 算法

**通俗理解**，从当前位置随机走一步；新位置后验更高就接受，低一些也按比例接受，避免卡在局部。走足够多步后，链在高概率区域停留得多。

**定义**，提议分布 $q(\theta'\mid\theta)$，接受概率

$$
\alpha=\min\left(1,\ \frac{p(\theta'\mid D)q(\theta\mid\theta')}{p(\theta\mid D)q(\theta'\mid\theta)}\right)
$$

对称提议（如高斯随机游走）时 $q$ 约掉，只剩后验比值。

**通用符号**，当前 $\theta$，提议 $\theta'$，接受概率 $\alpha$。

**公式**

$$
\alpha=\min\left(1,\ \frac{L(\theta')p(\theta')}{L(\theta)p(\theta)}\right)
$$

**关键点**：后验 $p(\theta\mid D)=L(\theta)p(\theta)/P(D)$ 中的 $P(D)$ 在比值里消掉，所以 MCMC 只需知道似然与先验的乘积，不需要算证据。这正是它适合贝叶斯推断的原因。

## 算法步骤

1. 选初始值 $\theta^{(0)}$；
2. 从提议分布生成 $\theta'$；
3. 计算接受概率 $\alpha$；
4. 生成均匀随机数 $u$：若 $u<\alpha$ 接受，否则保持原地；
5. 重复，丢掉开头一段，保留后面的样本。

## 信号例子

模型 $y_i=\sin(a x_i)+\varepsilon_i$，真实 $a=1.0$，$\sigma=0.3$，120 个观测点，先验均匀 $a\in[0.8,1.2]$。用步长 0.02 的高斯随机游走跑 20000 步，丢掉前 2000 步。

> **本段用到**，`rng.normal()` 生成提议；`np.log()` 计算接受比；`rng.random()` 判断接受；`np.percentile()` 求可信区间；`ax.plot()` 画轨迹；`ax.hist()` 画后验直方图；`callout()` 添加箭头注记。

![图](../assets/figures/m6c5.png)

```python demo
import numpy as np
import matplotlib.pyplot as plt
from statviz import callout, note

# 信号模型与对数后验
rng = np.random.default_rng(2024)
x = np.linspace(0, 4 * np.pi, 120)
y = np.sin(1.0 * x) + rng.normal(0, 0.3, x.size)


def logpost(a):
    return -0.5 * np.sum(((y - np.sin(a * x)) / 0.3) ** 2)


cur, step = 1.0, 0.02
n_steps, burn = 20000, 2000
samples = np.empty(n_steps)
accepted = 0
# 一维随机游走 Metropolis
for i in range(n_steps):
    prop = cur + rng.normal(0, step)
    if np.log(rng.random()) < logpost(prop) - logpost(cur):
        cur = prop
        accepted += 1
    samples[i] = cur

# 丢弃烧入期，汇总接受率与可信区间
post = samples[burn:]
lo, hi = np.percentile(post, [16, 84])
print("接受率 %.2f" % (accepted / n_steps))
print("后验均值 %.4f，68%% 可信区间 [%.4f, %.4f]"
      % (post.mean(), lo, hi))

# 左图画轨迹，右图画后验直方图
fig, (a0, a1) = plt.subplots(1, 2, figsize=(10.6, 3.6))
a0.plot(np.arange(n_steps), samples, color="#0f766e", lw=0.6)
a0.set_xlabel("迭代步数")
a0.set_ylabel("参数 a")
a0.set_title("轨迹图")
a0.set_ylim(0.96, 1.04)

a1.hist(post, bins=50, color="#c7d2fe", edgecolor="white", linewidth=0.3)
a1.axvline(lo, color="#d97706", ls=":", lw=1.4)
a1.axvline(hi, color="#d97706", ls=":", lw=1.4)
a1.set_xlabel("参数 a")
a1.set_ylabel("出现次数")
a1.set_title("后验样本直方图")

callout(a0, "① 丢掉开头一段", (600, 1.03), "warn", slot="upper left")
callout(a0, "② 之后围绕 1.0 波动", (12000, 1.025), "data", slot="upper right")
callout(a1, "③ 点线 = 68% 区间", (hi, a1.get_ylim()[1] * 0.6), "ref", slot="upper right")

note(title="一维 Metropolis", x="参数 a", y="出现次数",
     numbers={"接受率": accepted / n_steps, "后验均值": post.mean(),
              "区间下端": lo, "区间上端": hi},
     read="左图链先收敛，之后围绕 1.0 小幅波动；右图样本集中成钟形，点线标出中间 68%。",
     explain="样本近似后验；接受率约 0.3，步长合适；直方图与网格后验一致。")
```

输出显示接受率约 0.30，后验均值约 0.9974，68% 可信区间约 [0.9923, 1.0025]，与网格后验一致。

## 步长与接受率

- 步长太小：几乎每一步都接受，但链走得很慢，样本高度相关；
- 步长太大：多数提议落在低概率区域被拒绝，链长时间停在原地；
- 一维高斯目标的理论最优接受率约 0.44，高维约 0.234；实际调参目标通常是 0.2–0.5。

```quiz
q: Metropolis-Hastings 的接受概率中，后验的归一化常数为什么可以忽略？
options: [它在后验比值中约掉了, 它等于 1, 它不影响似然, 它不需要计算]
answer: 它在后验比值中约掉了
explain: 接受比是 p(θ')/p(θ)，证据 P(D) 在分子分母同时出现，约掉；所以只需似然×先验。
```

```quiz
q: 随机游走步长太大时会发生什么？
options: [大多数提议被拒绝，链停在原地, 接受率接近 1, 链移动更快, 样本变得独立]
answer: 大多数提议被拒绝，链停在原地
explain: 大步长容易跳到低概率区域，接受率下降，链混合变慢；步长要调到合适范围。
```
