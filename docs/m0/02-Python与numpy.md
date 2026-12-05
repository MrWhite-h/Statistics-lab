---
id: m0c2
title: 0.2 Python 与 numpy
type: B
prev: [m0c1]
next: [m0c3]
---

Python 列表什么都能装，字符串、字典、另一个列表。用起来方便，代价是它不知道"数"应该如何快速相加。100 万个数字求平方和，纯 Python 写循环需要零点几秒，numpy 数组一行 `(x ** 2).sum()` 只要一两毫秒，结果相同，速度差几十倍到上百倍，具体倍数取决于机器。

原因并不复杂。列表里的每个元素是一个分散在内存中的对象，循环时 Python 需要逐个取出、检查类型、调用乘法。`np.array` 把同一类数字排列在一段连续内存中，运算交给编译好的 C 代码一次完成。这种做法称为向量化，循环依然存在，只是从 Python 层移到了数组层。

## 先看 shape，再谈数据

`np.array([3, 1, 4, 1, 5])` 是一维数组，`x.shape` 为 `(5,)`；`np.zeros((2, 3))` 是两行三列，shape 为 `(2, 3)`。索引从 0 开始，`x[0]` 是 3，切片 `x[1:3]` 取 `[1, 4]`，包含起点、不包含终点。二维索引用逗号分隔，`m[0, 2]` 是第 0 行第 2 列，`m[:, 1]` 取整列。

另一种常用写法是布尔索引。`x[x > 2]` 直接挑出大于 2 的元素并返回新数组。拿到数组后先 `print(x.shape)` 是一个好习惯，形状不正确时，后续运算与画图都会出错。

## 广播：形状不同也可以相加

形状相同的数组逐元素相加，这种情况很直接。形状不同时，numpy 从最右边一维开始对齐，长度为 1 的那一维自动扩展，这就是广播。

最常用的一例是标准化，`(x - x.mean()) / x.std()`。长度 1000 的数组减去一个标量，相当于每个元素减去同一个数，不需要写循环。再看 `np.arange(3).reshape(3, 1) + np.arange(4)`，结果是一个 3×4 矩阵，第 i 行整体加 i，第 j 列整体加 j，一行代码得到完整的加法表。

## 随机数用 default_rng

`rng = np.random.default_rng(42)` 创建一个随机数生成器，之后 `rng.normal(0, 1, 1000)` 抽取 1000 个标准正态随机数，`rng.random(1000)` 抽取 [0, 1) 上的均匀分布，`rng.integers(1, 7, 10)` 模拟掷十次骰子。

种子 42 的作用是让每次运行结果一致，便于对照与排错，也便于他人复现图形。它不决定随机数的质量，只决定序列的起点。旧的 `np.random.seed()` 仍然可用，新代码统一使用 `default_rng`，本课程所有随机数都按这种方式书写。

## 一次看清慢与快

下面的示例把 100 万个随机数分别用列表和数组求平方和，同时验证 shape、布尔索引与广播。运行后比较两根横条的长度。

> **本段用到**，`time.perf_counter()` 计时；`np.random.default_rng()` 创建随机数生成器；`values.tolist()` 把数组转成列表；`(values ** 2).sum()` 向量化求平方和；`np.arange().reshape()` 构造矩阵；`ax.barh()` 画横向条形图；`callout()` 添加箭头注记。

![图](../assets/figures/m0c2.png)

```python demo
import time

import numpy as np
import matplotlib.pyplot as plt
from statviz import callout, note

# 输入：100 万个 [0, 1) 上的随机数
rng = np.random.default_rng(42)
values = rng.random(1_000_000)

# 写法一：转成列表，用生成器表达式逐个平方后求和
t0 = time.perf_counter()
s_list = sum(v * v for v in values.tolist())
t_list = time.perf_counter() - t0

# 写法二：数组整体平方，再求和
t0 = time.perf_counter()
s_array = (values ** 2).sum()
t_array = time.perf_counter() - t0

print("列表用时 %.3f 秒，数组用时 %.3f 秒" % (t_list, t_array))
print("相差 %.0f 倍" % (t_list / t_array))
print("两种写法结果一致:", np.isclose(s_list, s_array))

# 验证 shape、二维索引与广播
m = np.arange(6).reshape(2, 3)
print("shape:", m.shape, "| m[0, 2] =", m[0, 2], "| m[:, 1] =", m[:, 1])
print("广播后的形状:", (np.arange(3).reshape(3, 1) + np.arange(4)).shape)
print("大于 0.9 的有 %d 个" % (values > 0.9).sum())

# 用横向条形图对比两种写法的耗时
fig, ax = plt.subplots(figsize=(6.6, 3.2))
ax.barh(["列表循环", "numpy 数组"], [t_list, t_array], color=["#fca5a5", "#93c5fd"])
ax.set_xlabel("耗时（秒）")
ax.set_ylabel("写法")
ax.set_title("100 万个数的平方和：列表与数组")
ax.set_xlim(0, t_list * 1.35)

callout(ax, "① 逐个取出、查类型、再相加", (t_list * 0.55, 0), "warn", slot="lower right")
callout(ax, "② 一次算完，循环在 C 里", (max(t_array * 0.5, t_list * 0.02), 1), "data", slot="upper right")

note(title="列表与 numpy 数组", x="耗时（秒）", y="写法",
     numbers={"列表": t_list, "数组": t_array, "样本量": values.size},
     read="两根横条比较长度，红色是列表循环，蓝色是数组，越短越快。",
     explain="数组把同类数字放在连续内存中，运算交给编译好的代码，因此快几十倍到上百倍。")
```

两条横条的差距就是向量化的意义。后面课程里出现 `(x - x.mean()) / x.std()` 这样的写法时，它实际是把 100 万次减法与除法交给 C 一次完成。

列表慢并不是因为 Python 语言本身，而是因为每一步都要解释代码。numpy 省略了解释这一步。

```quiz
q: np.arange(12).reshape(3, 4) 的第一维（行数）是多少？
options: [3, 4, 12, 无法确定]
answer: 3
explain: shape 的顺序是（行数，列数）。reshape(3, 4) 排列成 3 行 4 列，第一维是 3。
```

## 实验：计算一组通勤时间

下面给出 8 个人的单程通勤时间（分钟）。请用 numpy 计算样本量与两个统计量，运行结果应与预期输出一致。

**本实验用到**

| 函数 | 用途 |
|---|---|
| `np.array(列表, dtype=float)` | 把列表转换为浮点数组 |
| `x.size` | 元素个数 |
| `x.mean()` | 均值 |
| `x.std(ddof=1)` | 样本标准差 |

数据，可直接复制：

```python data
commute = [12, 15, 18, 20, 22, 25, 28, 90]
```

**步骤**

1. 用 `np.array` 把上面的列表转换为浮点数组；
2. 输出样本量；
3. 输出均值，保留两位小数；
4. 输出样本标准差，保留两位小数。

**预期输出**

```
样本量: 8
均值: 28.75 分钟
样本标准差: 25.28 分钟
```

```python lab
# 在这里写代码
```

```python answer
import numpy as np

commute = np.array([12, 15, 18, 20, 22, 25, 28, 90], dtype=float)
print("样本量:", commute.size)
print("均值: %.2f 分钟" % commute.mean())
print("样本标准差: %.2f 分钟" % commute.std(ddof=1))
```
