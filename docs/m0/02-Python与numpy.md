---
id: m0c2
title: 0.2 Python 与 numpy
type: B
prev: [m0c1]
next: [m0c3]
---

Python 列表可以混合存放不同类型，逐元素计算要写循环。numpy 数组把同类型数字放在连续内存中，`np.sin(2 * x)`、`y.mean()` 这类写法把循环交给 C 层执行，称为向量化；Python 解释器仍在运行，只是逐元素的重活由数组层完成。逐元素函数会自动作用到每个元素，不需要写 `for` 循环。

## 数组：先看形状，再做运算

`x = np.linspace(0, 4 * np.pi, 200)` 生成 0 到 $4\pi$ 之间的 200 个等间隔时刻。`x.shape` 是 `(200,)`，表示一维数组；`x[0]` 是第一个值，`x[1:3]` 取下标 1 与 2，`x[::50]` 每隔 50 个取一个。两个数组形状相同才能逐点相加；打印形状或前几个值，可以先确认数组长度与噪声是否对齐，形状不对时后面的均值和画图都会出错。

## 含噪正弦：随机数与统计量

取 $y=\sin(2x)+\varepsilon$，其中 $\varepsilon$ 是均值为 0、标准差为 0.3 的高斯噪声。`rng = np.random.default_rng(7)` 固定随机序列的起点，之后 `rng.normal(0, 0.3, x.size)` 生成与 `x` 等长的噪声。`y.mean()` 求均值，`y.std(ddof=1)` 求样本标准差，`ddof=1` 表示分母取 $n-1$。

固定种子的意义在于复现，同一个 seed 每次得到同一串噪声；换 seed 只改变噪声，不改变正弦模型。本信号的均值接近 0，样本标准差约为 0.73，这个数值同时包含正弦振幅与噪声，后续会学习如何把模型与噪声分开。

`np.sin`、`np.exp`、`np.sqrt` 等函数会对数组逐元素生效；`x` 与 `y` 的对应关系由下标保持一致，画图时也按同一组下标配对。

> **本段用到**，`np.linspace()` 生成等间隔时刻；`rng.normal()` 生成高斯噪声；`np.sin()` 计算正弦；`x.shape` 查看形状；`x[::50]` 切片；`y.mean()`、`y.std(ddof=1)` 求均值与样本标准差。

```python demo
import numpy as np

rng = np.random.default_rng(7)
x = np.linspace(0, 4 * np.pi, 200)       # 0 到 4π 的 200 个时刻
noise = rng.normal(0, 0.3, x.size)       # 零均值、标准差 0.3 的噪声
y = np.sin(2 * x) + noise                # 含噪正弦信号

print("x.shape:", x.shape, "y.shape:", y.shape)
print("x[0], x[1:3]:", x[0], x[1:3])
print("每 50 个取一个:", x[::50])
print("y 的均值 %.3f，样本标准差 %.3f" % (y.mean(), y.std(ddof=1)))
print("大于 0.5 的观测数:", (y > 0.5).sum())
```

## 实验：8 次脉冲到达时刻

下面给出 8 次脉冲到达时刻（毫秒）。请用 numpy 计算样本量、均值与样本标准差，结果应与预期输出一致。

**本实验用到**

| 函数 | 用途 |
|---|---|
| `np.array(列表, dtype=float)` | 把列表转换为浮点数组 |
| `arrivals.size` | 元素个数 |
| `arrivals.mean()` | 均值 |
| `arrivals.std(ddof=1)` | 样本标准差 |

数据，可直接复制：

```python data
arrivals = [12, 15, 18, 20, 22, 25, 28, 90]
```

**步骤**

1. 用 `np.array` 把上面的列表转换为浮点数组；
2. 输出样本量；
3. 输出均值，保留两位小数；
4. 输出样本标准差，保留两位小数。

**预期输出**

```
样本量: 8
均值: 28.75 毫秒
样本标准差: 25.28 毫秒
```

```python lab
# 在这里写代码
```

```python answer
import numpy as np

arrivals = np.array([12, 15, 18, 20, 22, 25, 28, 90], dtype=float)
print("样本量:", arrivals.size)
print("均值: %.2f 毫秒" % arrivals.mean())
print("样本标准差: %.2f 毫秒" % arrivals.std(ddof=1))
```
