"""
statviz —— 让图自己说话的小工具。

在代码单元格里直接使用（统计实验室的每个格子都会自动导入它）：

    note(title="...", x="...", y="...", numbers={...},
         read="怎么看这张图", explain="一句话结论")
    save_fig("我的图")

以及几个常用的小函数：
    seed(42)                固定随机种子
    describe(x)             样本量 / 均值 / 标准差 / 标准误
    ci_mean(x)              均值的 95% 置信区间
    perm_test(a, b)          置换检验的 p 值
    cohens_d(a, b)           效应量
"""
import os

import numpy as np

# 每张图的手写「读图卡」都会记在这里，运行结束后由内核取走。
INSIGHTS = []


def clear():
    INSIGHTS.clear()


def note(title="", x="", y="", numbers=None, read="", explain=""):
    """给这张图贴一张读图卡。四个字段分别对应：标题、横轴、纵轴、怎么读、结论。"""
    nums = {}
    for k, v in (numbers or {}).items():
        try:
            if isinstance(v, (np.floating, float)):
                nums[str(k)] = round(float(v), 4)
            elif isinstance(v, (np.integer, int)):
                nums[str(k)] = int(v)
            else:
                nums[str(k)] = str(v)
        except Exception:
            nums[str(k)] = str(v)
    INSIGHTS.append({
        "title": title or "读图卡",
        "x": x,
        "y": y,
        "numbers": nums,
        "read": read,
        "explain": explain,
        "auto": False,
    })


def auto_read(fig):
    """没人写读图卡时，系统自己看图说一句话。"""
    parts = []
    title = ""
    xl = yl = ""
    for i, ax in enumerate(fig.axes):
        if i == 0:
            title = ax.get_title() or ""
            xl = ax.get_xlabel() or ""
            yl = ax.get_ylabel() or ""
        ax_x = ax.get_xlabel() or "未命名"
        ax_y = ax.get_ylabel() or "未命名"
        if ax.patches:
            kind = "柱状图（比较高矮）"
        elif ax.lines and len(ax.lines) > 1:
            kind = "折线图（看趋势）"
        elif ax.lines:
            kind = "折线图（看趋势）"
        elif ax.collections:
            kind = "散点/点集（看分布与关系）"
        elif ax.images:
            kind = "图像"
        else:
            kind = "空白子图"
        parts.append("第 %d 个子图：横轴「%s」，纵轴「%s」，画的是%s" % (i + 1, ax_x, ax_y, kind))
    return {
        "title": title or "读图卡（自动生成）",
        "x": xl,
        "y": yl,
        "numbers": {},
        "read": "；".join(parts) + "。先回答：横轴是谁、纵轴是谁，再看形状。",
        "explain": "想得到更具体的解读，在代码里加一句 note(...)，把这张图在讲什么写下来。",
        "auto": True,
    }


# ---------------------------------------------------------------- 保存图片
def figures_dir():
    d = os.path.join(os.getcwd(), "figures")
    os.makedirs(d, exist_ok=True)
    return d


def save_fig(name, fig=None, dpi=160):
    """把当前图保存到 figures/ 目录，返回路径。"""
    import matplotlib.pyplot as plt

    if fig is None:
        fig = plt.gcf()
    safe = "".join(ch for ch in str(name) if ch not in '\\/:*?"<>|').strip() or "figure"
    path = os.path.join(figures_dir(), safe + ".png")
    fig.savefig(path, dpi=dpi, bbox_inches="tight", facecolor="white")
    print("✅ 已保存图片：figures/%s.png" % safe)
    return path


# ---------------------------------------------------------------- 统计小工具
def seed(s=42):
    np.random.seed(s)
    print("🌱 随机种子固定为 %s（每次运行结果一致）" % s)


def describe(x):
    x = np.asarray(x, dtype=float)
    n = len(x)
    sd = x.std(ddof=1) if n > 1 else 0.0
    return {"n": n, "均值": float(x.mean()), "标准差": float(sd),
            "标准误": float(sd / np.sqrt(n)) if n else 0.0}


def ci_mean(x, level=0.95):
    """均值的置信区间（用正态近似 z 值）。"""
    z = {0.8: 1.2816, 0.9: 1.6449, 0.95: 1.9600, 0.99: 2.5758}[level]
    x = np.asarray(x, dtype=float)
    se = x.std(ddof=1) / np.sqrt(len(x))
    return float(x.mean() - z * se), float(x.mean() + z * se)


def cohens_d(a, b):
    """两组均值差除以合并标准差，0.2 小 / 0.5 中 / 0.8 大。"""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    s = np.sqrt(((len(a) - 1) * a.var(ddof=1) + (len(b) - 1) * b.var(ddof=1)) / (len(a) + len(b) - 2))
    return float((b.mean() - a.mean()) / s)


def perm_test(a, b, n_perm=2000):
    """置换检验：把两组标签打乱很多次，看真实差有这么极端吗。"""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    obs = abs(a.mean() - b.mean())
    pool = np.concatenate([a, b])
    na = len(a)
    m = 0
    for _ in range(n_perm):
        np.random.shuffle(pool)
        if abs(pool[:na].mean() - pool[na:].mean()) >= obs - 1e-12:
            m += 1
    return (m + 1) / (n_perm + 1)


# ---------------------------------------------------------------- 作业自检
def hint(text):
    """作业里卡住时，点运行就会看到提示。"""
    print("💡 提示：" + str(text))


def check(name, actual, expected, tol=0.02):
    """检查作业答案：数字按相对误差 2% 判定，文字按完全相同判定。"""
    ok = False
    try:
        if isinstance(expected, str):
            ok = str(actual).strip() == expected.strip()
        else:
            a = float(actual)
            e = float(expected)
            ok = abs(a - e) <= tol * max(1.0, abs(e))
    except Exception:
        ok = False

    if ok:
        print("✅ %s 正确" % name)
    else:
        print("❌ %s 还不对：你的是 %r，参考值是 %r" % (name, actual, expected))
    return ok


# ---------------------------------------------------------------- 图上注记
# 颜色语义固定：蓝=数据本身，橙=参照线/参照量，红=陷阱或错误结论，灰=辅助说明
ANNOTATION_COLORS = {
    "data": "#1d4ed8",
    "ref": "#d97706",
    "warn": "#dc2626",
    "muted": "#64748b",
}

_SLOTS = [
    ("upper right", 0.97, 0.94, "right", "top"),
    ("upper left", 0.03, 0.94, "left", "top"),
    ("middle right", 0.97, 0.50, "right", "center"),
    ("middle left", 0.03, 0.50, "left", "center"),
    ("lower right", 0.97, 0.10, "right", "bottom"),
    ("lower left", 0.03, 0.10, "left", "bottom"),
    ("top center", 0.55, 0.94, "center", "top"),
    ("bottom center", 0.55, 0.10, "center", "bottom"),
]


def _text_bbox(ann):
    """只取注记的文本框（不含箭头），否则会误判重叠。"""
    patch = ann.get_bbox_patch()
    if patch is not None:
        return patch.get_window_extent()
    return ann.get_window_extent()


def callout(ax, text, xy, color="data", slot=None, fontsize=9.5, xycoords="data"):
    """在图上加一个带箭头的说明，位置自动避开越界和已放的注记。

    参数：
        ax    : matplotlib 的 Axes
        text  : 说明文字，建议不超过 22 字
        xy    : 箭头指向的数据坐标，例如 (x均值, 0.3*ylim上限)
        color : "data" 蓝 / "ref" 橙 / "warn" 红 / "muted" 灰，也可以直接给 #RRGGBB
        slot  : 手动指定位置（"upper right"/"upper left"/"lower right"/"lower left"）；
                不指定则自动挑一个不越界、不重叠的
    返回：
        True  = 自动位置可用（或手动位置可用）
        False = 四个位置都被占，已退回默认位置，建议手动指定 slot
    """
    if isinstance(color, str) and color in ANNOTATION_COLORS:
        color = ANNOTATION_COLORS[color]

    fig = ax.figure
    fig.canvas.draw()
    ax_bb = ax.get_window_extent()
    used = getattr(ax, "_statviz_callouts", [])

    if slot is None:
        order = list(_SLOTS)
    else:
        order = [s for s in _SLOTS if s[0] == slot] + [s for s in _SLOTS if s[0] != slot]

    for i, (name, tx, ty, ha, va) in enumerate(order):
        ann = ax.annotate(
            text, xy=xy, xycoords=xycoords, xytext=(tx, ty),
            textcoords="axes fraction", fontsize=fontsize, color=color,
            ha=ha, va=va, zorder=6,
            bbox=dict(boxstyle="round,pad=0.32", fc="white", ec=color,
                      lw=0.9, alpha=0.93),
            arrowprops=dict(arrowstyle="-|>", color=color, lw=1.5,
                            shrinkA=2, shrinkB=6),
        )
        fig.canvas.draw()
        bb = _text_bbox(ann)
        inside = (bb.x0 >= ax_bb.x0 and bb.x1 <= ax_bb.x1
                  and bb.y0 >= ax_bb.y0 and bb.y1 <= ax_bb.y1)
        clash = any(bb.overlaps(u) for u in used)
        if inside and not clash:
            ax._statviz_callouts = used + [bb]
            return True
        ann.remove()

    # 四个位置都排不下：放回第一个位置，交给用户手动指定
    name, tx, ty, ha, va = order[0]
    ann = ax.annotate(
        text, xy=xy, xycoords=xycoords, xytext=(tx, ty),
        textcoords="axes fraction", fontsize=fontsize, color=color,
        ha=ha, va=va, zorder=6,
        bbox=dict(boxstyle="round,pad=0.32", fc="white", ec=color, lw=0.9, alpha=0.93),
        arrowprops=dict(arrowstyle="-|>", color=color, lw=1.5, shrinkA=2, shrinkB=6),
    )
    fig.canvas.draw()
    ax._statviz_callouts = used + [_text_bbox(ann)]
    print("⚠ 注记「%s」没找到空位，已放在 %s，建议手动指定 slot" % (text[:12], name))
    return False

