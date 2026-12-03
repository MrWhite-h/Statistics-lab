# -*- coding: utf-8 -*-
"""导出课程图片：跑一遍每个小节的示例代码，把图存到 docs/assets/figures/，
并在 Markdown 里自动补上图片引用（GitHub 上直接能看到图）。

用法：
    python scripts/export_figures.py            # 全部
    python scripts/export_figures.py docs/m1    # 只处理一个模块

重复运行是安全的：已有图片引用不会重复插入，图片会覆盖更新。
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

os.environ["MPLBACKEND"] = "Agg"
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import statviz
from statviz import callout, note, hint, check, save_fig, perm_test, describe, ci_mean, cohens_d, seed

import course_loader

FIG_DIR = os.path.join(ROOT, "docs", "assets", "figures")
FENCE = re.compile(r"^(```+)python demo\s*$")


def _ns():
    ns = {"__name__": "__main__", "np": np, "plt": plt}
    for fn in (callout, note, hint, check, save_fig, perm_test, describe, ci_mean, cohens_d, seed):
        ns[fn.__name__] = fn
    return ns


def _style():
    plt.rcParams.update({
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
        "axes.unicode_minus": False,
        "axes.grid": True,
        "grid.alpha": 0.18,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.facecolor": "white",
    })


def _demo_blocks(text):
    """返回 [(start_line, end_line, code)]，行号 0 起。"""
    lines = text.split("\n")
    out = []
    i = 0
    while i < len(lines):
        if FENCE.match(lines[i].strip()):
            fence = lines[i].strip()[:3]
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith(fence):
                j += 1
            out.append((i, j, "\n".join(lines[i + 1:j])))
            i = j + 1
        else:
            i += 1
    return out, lines


def export_file(path):
    text = open(path, encoding="utf-8").read()
    fm, _ = course_loader._split_front(text)
    sid = fm.get("id", "section")
    blocks, lines = _demo_blocks(text)
    if not blocks:
        return 0

    os.makedirs(FIG_DIR, exist_ok=True)
    inserts = []  # (行号, 相对路径)
    made = 0

    for k, (start, _end, code) in enumerate(blocks, 1):
        for n in plt.get_fignums():
            plt.close(n)
        statviz.clear()
        _style()
        try:
            exec(compile(code, "<demo>", "exec"), _ns())
        except Exception as exc:
            print("  ⚠ 示例运行失败（%s 第 %d 段）：%s" % (sid, k, exc))
            for n in plt.get_fignums():
                plt.close(n)
            continue

        for fi in plt.get_fignums():
            fig = plt.figure(fi)
            suffix = "" if k == 1 else "-%d" % k
            name = "%s%s.png" % (sid, suffix)
            out = os.path.join(FIG_DIR, name)
            fig.savefig(out, dpi=150, bbox_inches="tight", facecolor="white")
            plt.close(fig)
            made += 1
            rel = "../assets/figures/" + name
            if name not in text:
                inserts.append((start, rel))

    if inserts:
        for start, rel in sorted(inserts, reverse=True):
            lines.insert(start, "![图](%s)\n" % rel)
        open(path, "w", encoding="utf-8").write("\n".join(lines))
        print("  插入 %d 张图片引用" % len(inserts))
    return made


def main():
    targets = sys.argv[1:]
    if targets:
        files = []
        for t in targets:
            if os.path.isdir(t):
                for dp, _, names in os.walk(t):
                    files += [os.path.join(dp, n) for n in sorted(names)
                              if n.endswith(".md") and n != "_index.md"]
            else:
                files.append(t)
    else:
        files = []
        for dp, _, names in os.walk(os.path.join(ROOT, "docs")):
            files += [os.path.join(dp, n) for n in sorted(names)
                      if n.endswith(".md") and n != "_index.md"]

    total = 0
    for f in files:
        print("处理", os.path.relpath(f, ROOT))
        total += export_file(f)
    print("\n共导出 %d 张图到 %s" % (total, os.path.relpath(FIG_DIR, ROOT)))


if __name__ == "__main__":
    main()
