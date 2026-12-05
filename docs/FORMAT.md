# 课程文件格式（v0.1）

每个小节一个 Markdown 文件，放在 `docs/m<模块号>/` 下；模块信息放在同目录的 `_index.md`。

```
docs/
├─ m0/
│  ├─ _index.md              # 模块标题与导读
│  ├─ 01-这个软件怎么用.md
│  └─ …
├─ m1/
│  ├─ _index.md
│  ├─ 01-变量类型与测量尺度.md
│  └─ …
└─ assets/                   # 课程图片（相对路径引用）
```

文件名用 `01-`、`02-` 前缀保证排序。

## 一、`_index.md`

```markdown
---
id: m1
num: 1
title: 描述统计：先把数据说清楚
---

模块导语（2～4 段 Markdown，讲这一模块解决什么问题、学完能干什么）。
```

## 二、小节文件

```markdown
---
id: m1c1
title: 1.1 变量类型与测量尺度
type: A
prev: []
next: [m1c2]
---

## 讲解

正文……

## 例子

正文……

## 关键点

- 要点 1
- 要点 2
```

字段说明：

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | `m<模块号>c<序号>`，全课程唯一 |
| `title` | 是 | 显示标题，如 `1.1 变量类型与测量尺度` |
| `type` | 是 | `A` 概念型 / `B` 现象型 / `C` 计算型 |
| `prev` / `next` | 否 | 小节 id 列表，用于生成前后链接；没有就写 `[]` |

正文用二级标题（`##`）分节，标题名自定，不必拘泥"讲解/例子/关键点"，但要便于阅读。

## 三、代码块

### 1. 示例代码（可运行）

````markdown
```python demo
import numpy as np
import matplotlib.pyplot as plt
from statviz import callout, note

# 本小节要展示的现象
...
```
````

规则：

- 必须能独立运行（`np`、`plt` 已预置，但仍建议写 import 让 GitHub 上可读）；
- 出图必须调用 `note(...)` 登记读图卡；图上的箭头用 `callout(...)`；
- 不写 `plt.show()`、不依赖外部文件；
- 随机数用 `rng = np.random.default_rng(种子)`。

### 2. 小测（表单，提交即出解析）

单选：

````markdown
```quiz
q: 血型（A/B/O/AB）属于哪种测量尺度？
options: [定类, 定序, 定距, 定比]
answer: 定类
explain: 血型只有标签，没有顺序，也不能做加减，所以是定类。
```
````

数值填空：

````markdown
```quiz
q: 这组数据的标准差是多少？（保留一位小数）
input: number
answer: 5.6
tol: 0.05
explain: 先求均值 20，再算离差平方和 186，除以 6 得 31，开方约 5.6。
```
````

文字填空：

````markdown
```quiz
q: 均值比中位数大，说明分布往哪边偏？
input: text
answer: 右偏
explain: 长尾巴在右边，少数很大的值把均值抬高了。
```
````

规则：

- 一个 quiz 块只放一道题；
- 选项/答案里**不要出现英文逗号**（逗号是分隔符）；
- `explain` 必填，提交后立刻显示；
- 数值题必须给 `answer`，可选 `tol`（默认 0.02，即 2%）。

### 3. 实验（空白代码框 + 参考答案）

````markdown
```python lab
# 目标：用 10000 次模拟，估计"多少抽能出一张金卡"
# 提示：rng.random() < 0.006 表示命中
# 在这里写你的代码
```

```python answer
rng = np.random.default_rng(0)
counts = []
for _ in range(10000):
    draws = 0
    while True:
        draws += 1
        if rng.random() < 0.006:
            break
    counts.append(draws)
print("平均抽数:", np.mean(counts))
```
````

规则：

- 一个 lab 必须配一个 answer 块，且顺序紧跟在 lab 后面；
- answer 代码必须能跑通、有输出；
- lab 块里的注释负责写"目标 + 提示"，不写答案。

## 四、自测

```bash
python validate_course.py                  # 校验全部
python validate_course.py docs/m1/01-变量类型与测量尺度.md
```

校验内容：front matter 完整、id 唯一、quiz 字段完整、demo 与 answer 能跑通、
出图必须带 `note(`。

## 五、写作要求

- 全中文；不要"首先/其次/最后"式排比，不要"让我们"；
- 每节 600～900 字，例子 2～3 个（至少一个生活场景）；
- 关键先验/后续关系写进 `prev`/`next`，正文里不必强行呼应；
- A 类不给代码；B 类给图+代码；C 类可有手算演示，代码只用来核对。
