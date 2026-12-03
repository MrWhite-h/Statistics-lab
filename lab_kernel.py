"""统计实验室的内核进程：一个常驻的 Python，按行接收 JSON 指令并执行代码。

协议（每行一个 JSON）：
    父进程 -> 内核: {"id": 1, "code": "..."}
    内核 -> 父进程: {"id": 1, "ok": true, "stdout": "...", "stderr": "...",
                     "figures": [{"b64": "..."}], "cards": [...], "elapsed": 0.12}
"""
import base64
import contextlib
import io
import json
import os
import sys
import time
import traceback

os.environ.setdefault("MPLBACKEND", "Agg")

ROOT = os.getcwd()


def _pylibs_ok():
    """随软件附带的 .pylibs 只对同版本的 Python 有效。"""
    try:
        marker = os.path.join(ROOT, ".pylibs", ".python-version")
        with open(marker, "r", encoding="utf-8") as f:
            return f.read().strip() == "%d.%d" % sys.version_info[:2]
    except Exception:
        return False


try:
    import matplotlib
except ImportError:
    # 没装 matplotlib 时，试着用随软件附带的 .pylibs
    _pylibs = os.path.join(ROOT, ".pylibs")
    if _pylibs_ok():
        sys.path.insert(0, _pylibs)
    import matplotlib

matplotlib.use("Agg")
import matplotlib as mpl
import matplotlib.pyplot as plt

mpl.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "SimSun", "DejaVu Sans"]
mpl.rcParams["axes.unicode_minus"] = False
mpl.rcParams["figure.dpi"] = 110
mpl.rcParams["axes.grid"] = True
mpl.rcParams["grid.alpha"] = 0.25
mpl.rcParams["axes.spines.top"] = False
mpl.rcParams["axes.spines.right"] = False
mpl.rcParams["figure.facecolor"] = "white"

if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import statviz  # noqa: E402

NS = {"__name__": "__main__", "__file__": "<cell>"}
exec(compile(
    "import numpy as np\n"
    "import matplotlib.pyplot as plt\n"
    "from statviz import *\n",
    "<preamble>", "exec"), NS)

_OUT = sys.__stdout__


def reply(obj):
    _OUT.write(json.dumps(obj, ensure_ascii=True) + "\n")
    _OUT.flush()


reply({"id": 0, "ready": True})

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        req = json.loads(line)
    except Exception:
        continue
    if req.get("op") == "ping":
        reply({"id": req.get("id", 0), "ok": True, "pong": True})
        continue

    cid = req.get("id", 0)
    code = req.get("code", "")

    statviz.clear()
    for n in plt.get_fignums():
        plt.close(n)

    out, err = io.StringIO(), io.StringIO()
    t0 = time.time()
    ok = True
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            exec(compile(code, "<cell>", "exec"), NS)
    except BaseException:
        ok = False
        err.write(traceback.format_exc())
    elapsed = time.time() - t0

    figures, cards = [], []
    try:
        for n in plt.get_fignums():
            fig = plt.figure(n)
            try:
                buf = io.BytesIO()
                fig.savefig(buf, format="png", dpi=130, bbox_inches="tight", facecolor="white")
                figures.append({"b64": base64.b64encode(buf.getvalue()).decode("ascii")})
            except Exception:
                ok = False
                err.write("\n[截图失败]\n" + traceback.format_exc())
            cards.append(statviz.auto_read(fig))
            plt.close(fig)
    except Exception:
        ok = False
        err.write("\n[收尾失败]\n" + traceback.format_exc())

    if statviz.INSIGHTS:
        cards = list(statviz.INSIGHTS)

    reply({
        "id": cid,
        "ok": ok,
        "stdout": out.getvalue()[-20000:],
        "stderr": err.getvalue()[-20000:],
        "figures": figures,
        "cards": cards,
        "elapsed": round(elapsed, 3),
        "nfig": len(figures),
    })
