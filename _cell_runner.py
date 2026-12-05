# -*- coding: utf-8 -*-
"""开发期：在子进程里执行一段课程单元格代码，回报是否成功、有没有出图。

用法（通常由 validate_lessons.py 调用）：
    echo {"code": "..."} | python _cell_runner.py
输出：{"ok": true, "stdout": "...", "nfig": 1, "error": ""}
"""
import contextlib
import io
import json
import os
import sys
import traceback

os.environ.setdefault("MPLBACKEND", "Agg")
ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import statviz

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["axes.grid"] = True
plt.rcParams["grid.alpha"] = 0.25


def main():
    req = json.loads(sys.stdin.read() or "{}")
    code = req.get("code", "")

    ns = {"__name__": "__main__", "__file__": "<cell>", "np": np, "plt": plt}
    for name in ("note", "hint", "check", "save_fig", "seed", "describe",
                 "ci_mean", "cohens_d", "perm_test"):
        ns[name] = getattr(statviz, name)
    ns["statviz"] = statviz

    out = io.StringIO()
    ok, err = True, ""
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            exec(compile(code, "<cell>", "exec"), ns)
    except BaseException:
        ok = False
        err = traceback.format_exc()

    nfig = len(plt.get_fignums())
    for n in plt.get_fignums():
        plt.close(n)

    sys.stdout.write(json.dumps({
        "ok": ok,
        "stdout": out.getvalue()[-8000:],
        "nfig": nfig,
        "error": err[-4000:],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
