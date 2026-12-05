---
id: m9c1
title: 9.1 ANOVA 的直觉
type: B
prev: []
next: [m9c2]
---

三种教学法分别在一批学生中试用，期末成绩整理成三列。直接比较三个平均分会遇到一个问题，均值之间的差距总会出现，多大才算真的不同。学生本身的水平有高有低，即使三种教学法完全没有区别，三个班的平均分也会因为分到不同的学生而出现差异。判断时需要把这种个体差异考虑进去。

## 两类差异

**通俗理解**，每个学生的成绩与总平均之间的差距，可以拆成两部分。一部分来自他所在组的平均分与总平均的差距，另一部分来自他个人与本组平均分的差距。前者是组间的，后者是组内的。

**定义**，总平方和等于组间平方和加组内平方和。组间平方和衡量各组均值离总均值有多远，按组样本量加权；组内平方和衡量每个观测离本组均值有多远。

**通用符号**，总平方和记作 $SST$，组间平方和记作 $SSB$，组内平方和记作 $SSW$。共有 $k$ 组，第 j 组有 $n_j$ 个观测，总样本量为 $n$。

**公式**

$$
SST=SSB+SSW
$$

$$
SSB=\sum_{j=1}^{k}n_j(\bar x_j-\bar x)^2,\qquad
SSW=\sum_{j=1}^{k}\sum_{i=1}^{n_j}(x_{ij}-\bar x_j)^2
$$

这个分解恒成立，与各组均值是否相同无关。它的用处在于把“总的参差不齐”分成两笔账，一笔记在组与组之间，一笔记在组内部。

## F 比

**通俗理解**，把组间差异与组内差异相比。组间差异大、组内差异小，说明各组均值确实拉开了距离；组间差异小、组内差异大，说明看到的均值差距很可能只是个体差异造成的。

**定义**，组间平方和除以自由度得到组间方差，组内平方和除以自由度得到组内方差，两者之比称为 F 统计量。自由度分别为 $k-1$ 与 $n-k$。

**通用符号**，组间方差记作 $MSB$，组内方差记作 $MSW$，比值记作 $F$。

**公式**

$$
F=\frac{MSB}{MSW}=\frac{SSB/(k-1)}{SSW/(n-k)}
$$

如果各组均值完全相同，$SSB$ 只反映抽样波动，$F$ 通常在 1 附近。组均值拉得越开，分子越大，$F$ 越大；组内越分散，分母越大，$F$ 越小。F 的具体分布取决于两个自由度，判断是否显著需要查分布表或做置换检验，7.5 会用到置换检验。

## 三组数据的对比

设想三种教学法，每组 12 人，三组均值分别为 70、74、78 分。第一种情形组内标准差约为 3.5 分，学生水平接近，组间 8 分的差距相对明显，算出的 $F$ 约为 15.9。第二种情形组内标准差约为 11 分，学生水平参差，同样的组均值算出的 $F$ 只有 1.63。

两批数据的组均值完全相同，结论却相反。原因不在均值，而在分母。这就是 ANOVA 与“比较平均值”最根本的区别，它同时使用了组内信息来判断组间差距的可靠性。

## 让图说话

下图把两种情形画在一起。左右两图的横轴都是组别，纵轴是成绩，蓝点代表学生，橙色短横线是各组均值。左图每组内的点紧贴均值，右图每组内的点铺得很开，但两图的组均值位置完全一样。

> **本段用到**，`np.random.default_rng()` 生成随机数；`np.concatenate()` 拼接各组；`g.mean()` 求组均值；列表推导求组间与组内平方和；`ax.scatter()` 画散点；`ax.hlines()` 画组均值线；`callout()` 添加箭头注记。

![图](../assets/figures/m9c1.png)

```python demo
import numpy as np
import matplotlib.pyplot as plt
from statviz import callout, note

rng = np.random.default_rng(7)
means = [70, 74, 78]
tight = [rng.normal(m, 3.5, 12) for m in means]   # 组内很整齐
loose = [rng.normal(m, 11, 12) for m in means]    # 组内很分散

def f_stat(groups):
    """按组间方差与组内方差的比值计算 F。"""
    k = len(groups)
    n = sum(len(g) for g in groups)
    grand = np.concatenate(groups).mean()
    ssb = sum(len(g) * (g.mean() - grand) ** 2 for g in groups)
    ssw = sum(((g - g.mean()) ** 2).sum() for g in groups)
    return (ssb / (k - 1)) / (ssw / (n - k))

print("组内整齐时 F = %.2f" % f_stat(tight))
print("组内分散时 F = %.2f" % f_stat(loose))

fig, (a0, a1) = plt.subplots(1, 2, figsize=(10.8, 4.2))
fig.subplots_adjust(top=0.85, bottom=0.16, wspace=0.24, left=0.07, right=0.98)
for ax, groups, title in [(a0, tight, "组内很整齐（F = %.1f）" % f_stat(tight)),
                          (a1, loose, "组内很分散（F = %.2f）" % f_stat(loose))]:
    for j, g in enumerate(groups):
        jitter = rng.uniform(-0.16, 0.16, len(g))   # 横向抖动，避免点重叠
        ax.scatter(np.full(len(g), j) + jitter, g, s=26,
                   color="#bfdbfe", edgecolor="#1d4ed8", linewidth=0.6, zorder=3)
        ax.hlines(g.mean(), j - 0.28, j + 0.28, color="#d97706", lw=2.2, zorder=4)
    ax.set_xticks([0, 1, 2])
    ax.set_xticklabels(["甲组", "乙组", "丙组"])
    ax.set_ylim(30, 110)
    ax.set_ylabel("成绩（分）")
    ax.set_title(title)

callout(a0, "① 橙线是各组均值，彼此拉开", (0.0, 70), "ref", slot="upper left")
callout(a0, "② 组内点挤在均值附近", (1.0, 74), "data", slot="middle left")
callout(a1, "③ 组内一散，F 立刻变小", (1.0, 74), "warn", slot="middle right")

note(title="组间差异与组内差异", x="组别", y="成绩（分）",
     numbers={"左 F": f_stat(tight), "右 F": f_stat(loose)},
     read="左右两图的三个组均值都一样；左图每组内的点紧贴均值，右图每组内铺得很开。",
     explain="F 是组间方差与组内方差的比值。组均值拉得越开、组内越整齐，F 越大；组内一散，同样的均值差也会被淹没。")
```

程序输出中，左图 $F$ 为 15.94，右图 $F$ 为 1.63。① 指向三组均值的高度差，② 与 ③ 分别指向两种情形下的组内分布。F 的差别全部来自分母，组均值在两种情形下是相同的设定。

```quiz
q: ANOVA 的 F 值很大，说明什么？
options: [组间差异相对组内差异大, 组内差异相对组间差异大, 三组均值一定两两都不同, 样本量一定很小]
answer: 组间差异相对组内差异大
explain: F 是组间方差与组内方差的比值。F 大表示组均值拉开的距离，相对于组内个体的波动更明显。它只说明至少有一组均值不同，具体哪几组不同需要事后比较。
```
