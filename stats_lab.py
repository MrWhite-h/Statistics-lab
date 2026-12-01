#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
统计学代码实验室 —— 一个本地运行的迷你 notebook，也是一套完整的统计课程。

用法：
    python stats_lab.py

然后浏览器会打开 http://127.0.0.1:8777 。
（默认端口 8777；如果被别的本地程序占了，会自动往后找一个空端口，并在黑窗口里告诉你。）

课程内容在 docs/ 目录（每个模块一个目录，一小节一个 Markdown 文件），由 course_loader.py 加载。
"""
import argparse
import base64
import json
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    # 打包后：exe 所在目录就是程序根目录，docs/ 与 vendor/ 放在它旁边
    ROOT = os.path.dirname(os.path.abspath(sys.executable))
else:
    ROOT = os.path.dirname(os.path.abspath(__file__))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
FIGDIR = os.path.join(ROOT, "figures")
KERNEL_PATH = os.path.join(ROOT, "lab_kernel.py")
PYLIBS = os.path.join(ROOT, ".pylibs")
GITHUB_REPO = "MrWhite-h/Statistics-lab"


def read_version():
    try:
        with open(os.path.join(ROOT, "VERSION"), "r", encoding="utf-8") as f:
            return f.read().strip() or "2.0.0"
    except Exception:
        return "2.0.0"


APP_VERSION = read_version()


def _ver_key(v):
    out = []
    for part in str(v).lstrip("vV").split("."):
        try:
            out.append(int(part))
        except ValueError:
            out.append(0)
    return tuple(out + [0] * (3 - len(out)))


def update_info():
    """查询 GitHub 最新 Release；失败时静默降级。"""
    info = {"current": APP_VERSION, "latest": "", "url": "", "newer": False, "ok": False}
    try:
        req = urllib.request.Request(
            "https://api.github.com/repos/%s/releases/latest" % GITHUB_REPO,
            headers={"User-Agent": "stats-lab", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=4) as r:
            data = json.loads(r.read().decode("utf-8"))
        latest = str(data.get("tag_name") or "").lstrip("vV")
        info.update(latest=latest, url=data.get("html_url") or "",
                    newer=_ver_key(latest) > _ver_key(APP_VERSION), ok=True)
    except Exception as exc:
        info["error"] = str(exc)[:160]
    return info
RUN_TIMEOUT = 120  # 秒
# 默认端口挑一个不常见的：8501/8765/8888 常被其他本地服务（例如量化学习台、Jupyter）占用
DEFAULT_PORT = 8777


def _pylibs_ok():
    """.pylibs 里是编好的二进制包，只对同版本的 Python 有效。"""
    try:
        with open(os.path.join(PYLIBS, ".python-version"), "r", encoding="utf-8") as f:
            return f.read().strip() == "%d.%d" % sys.version_info[:2]
    except Exception:
        return False


def _ensure_libs():
    """本机没装 matplotlib 时，退回到随软件附带的 .pylibs。"""
    try:
        import matplotlib  # noqa: F401
        return True
    except Exception:
        pass
    if _pylibs_ok():
        sys.path.insert(0, PYLIBS)
        try:
            import matplotlib  # noqa: F401
        except Exception:
            pass
    return False


_ensure_libs()


# ---------------------------------------------------------------- 内核管理
class Kernel:
    def __init__(self):
        self.proc = None
        self.q = None
        self.lock = threading.RLock()
        self.cid = 0
        self.alive = False
        self.last_err = ""

    def start(self):
        env = os.environ.copy()
        paths = [ROOT]
        if _pylibs_ok():
            paths.append(PYLIBS)
        env["PYTHONPATH"] = os.pathsep.join(paths + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
        env["MPLBACKEND"] = "Agg"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        if FROZEN:
            cmd = [sys.executable, "--kernel"]
        else:
            cmd = [sys.executable, "-u", KERNEL_PATH]
        self.proc = subprocess.Popen(
            cmd,
            cwd=ROOT, env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
        )
        self.q = queue.Queue()
        threading.Thread(target=self._pump_out, args=(self.proc.stdout, self.q), daemon=True).start()
        threading.Thread(target=self._pump_err, args=(self.proc.stderr,), daemon=True).start()
        self.alive = True
        try:
            line = self.q.get(timeout=60)
            data = json.loads(line)
            if not data.get("ready"):
                raise RuntimeError("内核没有报到")
        except Exception as exc:
            self.alive = False
            raise RuntimeError("内核启动失败：%s\n%s" % (exc, self.last_err[-3000:]))

    def _pump_out(self, stream, q):
        try:
            for line in iter(stream.readline, ""):
                q.put(line)
        except Exception:
            pass
        finally:
            self.alive = False

    def _pump_err(self, stream):
        try:
            for line in iter(stream.readline, ""):
                self.last_err = (self.last_err + line)[-8000:]
        except Exception:
            pass

    def kill(self):
        self.alive = False
        p = self.proc
        self.proc = None
        if p is None:
            return
        try:
            p.terminate()
            try:
                p.wait(timeout=3)
            except Exception:
                p.kill()
        except Exception:
            pass

    def restart(self):
        with self.lock:
            self.kill()
            self.start()
            return {"ok": True}

    def run(self, code, timeout=RUN_TIMEOUT):
        with self.lock:
            if not self.alive or self.proc is None or self.proc.poll() is not None:
                try:
                    self.start()
                except Exception as exc:
                    return {"ok": False, "stdout": "", "stderr": str(exc),
                            "figures": [], "cards": [], "elapsed": 0}
            self.cid += 1
            cid = self.cid
            try:
                self.proc.stdin.write(json.dumps({"id": cid, "code": code}, ensure_ascii=True) + "\n")
                self.proc.stdin.flush()
            except Exception:
                self.kill()
                return {"ok": False, "stdout": "", "stderr": "内核已断开，请点「重启内核」再试。",
                        "figures": [], "cards": [], "elapsed": 0}

            deadline = time.time() + timeout
            while True:
                remain = deadline - time.time()
                if remain <= 0:
                    self.kill()
                    return {"ok": False, "stdout": "",
                            "stderr": "⏱ 运行超过 %d 秒，已强制重启内核。\n"
                                      "常见原因：死循环，或者数据量太大。" % timeout,
                            "figures": [], "cards": [], "elapsed": timeout}
                try:
                    line = self.q.get(timeout=min(remain, 1.0))
                except queue.Empty:
                    if self.proc is not None and self.proc.poll() is not None:
                        self.kill()
                        return {"ok": False, "stdout": "",
                                "stderr": "内核意外退出。\n" + self.last_err[-3000:],
                                "figures": [], "cards": [], "elapsed": 0}
                    continue
                try:
                    resp = json.loads(line)
                except Exception:
                    continue
                if resp.get("id") == cid:
                    return resp


KERNEL = Kernel()


def env_info():
    info = {"python": sys.version.split()[0], "exe": sys.executable, "kernel": KERNEL.alive}
    for mod in ("numpy", "matplotlib", "pandas", "scipy"):
        try:
            m = __import__(mod)
            info[mod] = getattr(m, "__version__", "?")
        except Exception:
            info[mod] = None
    return info


# ---------------------------------------------------------------- 课程数据
try:
    from course_loader import load_course
    MODULES = load_course(os.path.join(ROOT, "docs"))
except Exception as exc:
    print("⚠ 课程加载失败：%s" % exc)
    MODULES = []

TYPE_LABEL = {"A": "概念型", "B": "现象型", "C": "计算型", "L": "实验"}

MODULE_META = []
for _m in MODULES:
    _secs = _m.get("sections") or []
    _quiz = sum(1 for _s in _secs for _b in _s["blocks"] if _b["kind"] == "quiz")
    _demo = sum(1 for _s in _secs for _b in _s["blocks"] if _b["kind"] == "demo")
    _lab = sum(1 for _s in _secs for _b in _s["blocks"] if _b["kind"] == "lab")
    MODULE_META.append({
        "id": _m["id"],
        "num": _m["num"],
        "title": _m["title"],
        "intro": _m["intro"],
        "count": len(_secs),
        "quiz": _quiz,
        "demo": _demo,
        "lab": _lab,
        "sections": [
            {"id": _s["id"], "title": _s["title"],
             "type": _s.get("type", "B"), "optional": bool(_s.get("optional"))}
            for _s in _secs
        ],
    })


def _for_app(text):
    """把 GitHub 用的相对图片路径改成软件里可访问的地址。"""
    return text.replace("](../assets/", "](/docs/assets/").replace("](assets/", "](/docs/assets/")


def cells_from_doc_module(mod):
    """把 Markdown 课程摊平成单元格：讲解 / 示例 / 小测 / 实验。"""
    cells = []
    mid = mod["id"]
    for i, sec in enumerate(mod["sections"], 1):
        first_prose = True
        n_md = n_q = n_lab = n_data = 0
        for b in sec["blocks"]:
            if b["kind"] == "prose":
                n_md += 1
                if first_prose:
                    mark = " · **选修**" if sec.get("optional") else ""
                    text = "# %s\n\n> %s · 第 %d 节%s\n\n%s" % (
                        sec["title"], TYPE_LABEL.get(sec["type"], ""), i, mark, b["md"])
                    first_prose = False
                else:
                    text = b["md"]
                cells.append({"id": "%s-md%d" % (sec["id"], n_md),
                              "kind": "md", "module": mid, "text": _for_app(text)})
            elif b["kind"] == "demo":
                cells.append({"id": sec["id"] + "-demo", "kind": "py",
                              "module": mid, "title": sec["title"], "text": b["code"]})
            elif b["kind"] == "quiz":
                n_q += 1
                cells.append({"id": "%s-q%d" % (sec["id"], n_q), "kind": "quiz",
                              "module": mid, "title": sec["title"], "quiz": b["quiz"]})
            elif b["kind"] == "lab":
                n_lab += 1
                cells.append({"id": "%s-lab%d" % (sec["id"], n_lab), "kind": "lab",
                              "module": mid, "title": sec["title"],
                              "answer": b.get("answer", ""), "text": ""})
            elif b["kind"] == "pre":
                cells.append({"id": "%s-pre%d" % (sec["id"], n_md + 100),
                              "kind": "md", "module": mid,
                              "text": "`\n" + b["code"].rstrip() + "\n`"})
            elif b["kind"] == "data":
                n_data += 1
                cells.append({"id": "%s-data%d" % (sec["id"], n_data), "kind": "data",
                              "module": mid, "title": sec["title"], "text": b["code"]})
    # 每节的第一个单元格就是该节的锚点，供小节索引和侧栏跳转
    for _sec in mod["sections"]:
        for _c in cells:
            if _c["id"].startswith(_sec["id"] + "-"):
                _c["anchor"] = _sec["id"]
                break

    return cells


CELLS = []
for _m in MODULES:
    CELLS += cells_from_doc_module(_m)

# 首页按模块显示小测完成度
for _meta in MODULE_META:
    _meta["taskIds"] = [c["id"] for c in CELLS
                        if c["module"] == _meta["id"] and c["kind"] == "quiz"]

N_QUIZ = sum(1 for c in CELLS if c["kind"] == "quiz")
N_LAB = sum(1 for c in CELLS if c["kind"] == "lab")
N_EX = sum(1 for c in CELLS if c["kind"] == "ex")
N_DEMOS = sum(1 for c in CELLS if c["kind"] == "py")
N_TASKS = N_QUIZ + N_EX  # 进度分母：新小测 + 旧作业


# ---------------------------------------------------------------- 页面
HTML = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>统计学代码实验室</title>
<link rel="stylesheet" href="/vendor/katex/katex.min.css">
<script src="/vendor/katex/katex.min.js"></script>
<style>
  *{box-sizing:border-box}
  body{margin:0;background:#f6f7f9;color:#1f2430;
    font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",system-ui,sans-serif;
    -webkit-font-smoothing:antialiased}
  .app{max-width:1440px;margin:0 auto;padding:18px 18px 80px}
  header{display:flex;justify-content:space-between;align-items:flex-end;gap:14px;flex-wrap:wrap;margin-bottom:12px}
  h1{font-size:26px;margin:0 0 6px}
  .sub{margin:0;color:#6b7280;font-size:15px}
  .env{font-size:14px;color:#6b7280;background:#fff;border:1px solid #e5e7eb;border-radius:8px;padding:6px 10px;line-height:1.6}
  .env b{color:#111827}
  .bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:12px}
  .btn{font-size:15px;padding:8px 13px;border-radius:9px;border:1px solid #e5e7eb;background:#fff;color:#374151;cursor:pointer;transition:.15s}
  .btn:hover{border-color:#c7d2fe;color:#1d4ed8}
  .btn.primary{background:#2563eb;border-color:#2563eb;color:#fff;font-weight:600}
  .btn.primary:hover{background:#1d4ed8;color:#fff}
  .btn.ghost{color:#6b7280}
  .btn:disabled{opacity:.5;cursor:not-allowed}
  .status{font-size:14px;color:#6b7280;margin-left:4px}
  .warn{background:#fef2f2;border:1px solid #fecaca;color:#991b1b;border-radius:10px;padding:10px 14px;font-size:15px;margin-bottom:12px;line-height:1.7}
  .warn code{background:#fff;border:1px solid #fecaca;border-radius:5px;padding:1px 6px}
  .hidden{display:none}
  .wrap{display:grid;grid-template-columns:minmax(0,1fr) 288px;gap:16px;align-items:start}
  @media(max-width:1050px){.wrap{grid-template-columns:1fr}}
  .cells{display:flex;flex-direction:column;gap:12px;min-width:0}
  .mdcell{background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:16px 20px}
  .mdcell.header{background:linear-gradient(180deg,#eff6ff 0%,#fff 70%);border-color:#bfdbfe}
  .md h3{margin:0 0 10px;font-size:21px;letter-spacing:.2px}
  .md h4{margin:16px 0 8px;font-size:19px}
  .md h5{margin:14px 0 6px;font-size:17px}
  .md p{margin:8px 0;line-height:1.85;font-size:16px;color:#374151}
  .md ul,.md ol{margin:8px 0;padding-left:24px;line-height:1.85;font-size:16px;color:#374151}
  .md li{margin:3px 0}
  .md strong{color:#111827}
  .md code{background:#f3f4f6;border:1px solid #e5e7eb;border-radius:5px;padding:1px 6px;
    font:14px "Cascadia Code","Consolas",monospace;color:#b91c1c}
  .md blockquote{margin:12px 0;padding:10px 14px;background:#fffbeb;border-left:3px solid #f59e0b;
    border-radius:0 8px 8px 0;color:#78350f;font-size:15px;line-height:1.75}
  .md blockquote.usage{margin:14px 0;padding:12px 14px;background:#eff6ff;border:1px solid #bfdbfe;
    border-left:4px solid #2563eb;border-radius:8px;color:#1e3a8a;font-size:14.5px;line-height:1.8}
  .md blockquote.usage strong{color:#1d4ed8}
  .md table{border-collapse:collapse;margin:10px 0;font-size:15px}
  .md th,.md td{border:1px solid #e5e7eb;padding:6px 10px;text-align:left}
  .md th{background:#f9fafb;font-weight:600}
  .md hr{border:0;border-top:1px dashed #e5e7eb;margin:16px 0}
  .md-img{display:block;max-width:100%;margin:14px 0;border:1px solid #eef2f7;border-radius:10px;background:#fff}
  .katex-display{margin:16px 0;padding:10px 0;background:#f8fafc;border:1px solid #eef2f7;border-radius:10px}
  .katex-block{overflow-x:auto;overflow-y:hidden}
  .math-fallback{background:#f8fafc;border:1px solid #e5e7eb;border-radius:8px;padding:10px 12px;
    font:14px/1.7 "Cascadia Code",monospace;text-align:center;color:#374151}
  /* 数据块 */
  .cell.data{border-color:#cbd5e1;background:#f8fafc}
  .cell.data .cell-head{background:#f1f5f9;border-bottom-color:#e2e8f0}
  .badge.data{background:#e2e8f0;color:#334155}
  .data-pre{margin:0;padding:12px 14px;font:14px/1.7 "Cascadia Code",monospace;white-space:pre-wrap;color:#1f2430}
  .md-pre{background:#0f172a;color:#e2e8f0;border-radius:9px;padding:12px 14px;overflow-x:auto;
    font:13.5px/1.7 "Cascadia Code","Consolas",monospace;white-space:pre-wrap}
  .modbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-top:14px;padding-top:12px;border-top:1px dashed #bfdbfe}
  .modbar .muted{font-size:14px;color:#64748b}
  .cell{background:#fff;border:1px solid #e5e7eb;border-radius:12px;overflow:hidden;transition:.15s}
  .cell.ex{border-color:#fde68a;background:#fffdf7}
  .cell.busy{border-color:#93c5fd;box-shadow:0 0 0 3px rgba(37,99,235,.08)}
  .cell.passed{border-color:#86efac}
  .cell-head{display:flex;align-items:center;gap:8px;padding:8px 12px;background:#fbfbfc;border-bottom:1px solid #f1f3f6}
  .cell.ex .cell-head{background:#fef9ec;border-bottom-color:#fde68a}
  .cell.passed .cell-head{background:#f0fdf4;border-bottom-color:#bbf7d0}
  .badge{font-size:12.5px;padding:2px 8px;border-radius:6px;font-weight:600;white-space:nowrap}
  .badge.py{background:#eff6ff;color:#1d4ed8}
  .badge.ex{background:#fef3c7;color:#92400e}
  .cell-title{font-size:14px;color:#6b7280;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .mini{font-size:14px;padding:4px 10px;border-radius:7px;border:1px solid #e5e7eb;background:#fff;color:#374151;cursor:pointer}
  .mini:hover{border-color:#c7d2fe;color:#1d4ed8}
  .mini.go{background:#eff6ff;border-color:#bfdbfe;color:#1d4ed8;font-weight:600}
  .mini.go.ex{background:#fbbf24;border-color:#fbbf24;color:#fff}
  .mini.go.ex:hover{background:#f59e0b;color:#fff}
  .meta{font-size:14px;color:#9ca3af;margin-left:auto}
  .meta.ok{color:#16a34a}.meta.err{color:#dc2626}
  textarea{display:block;width:100%;border:0;outline:0;resize:vertical;padding:12px 14px;
    font:15.5px/1.75 "Cascadia Code","Consolas","SF Mono",Menlo,monospace;
    background:#fff;color:#1f2430;min-height:110px;tab-size:4}
  .cell.ex textarea{background:#fffdf7;min-height:90px}
  /* 小测 */
  .cell.quiz{border-color:#bfdbfe;background:#f8fbff}
  .cell.quiz .cell-head{background:#eff6ff;border-bottom-color:#bfdbfe}
  .badge.quiz{background:#dbeafe;color:#1d4ed8}
  .qz-body{padding:12px 14px}
  .qz-q{font-size:15.5px;line-height:1.75;margin-bottom:10px;color:#1f2430}
  .qz-opts{display:flex;flex-wrap:wrap;gap:8px}
  .qz-opts button{font-size:14.5px;padding:8px 14px;border-radius:8px;border:1px solid #bfdbfe;background:#fff;color:#1e3a8a;cursor:pointer}
  .qz-opts button:hover{background:#eff6ff}
  .qz-opts button.on{background:#2563eb;border-color:#2563eb;color:#fff;font-weight:600}
  .qz-input{font-size:15px;padding:8px 12px;border:1px solid #bfdbfe;border-radius:8px;width:220px;outline:none}
  .qz-input:focus{border-color:#2563eb}
  .qz-fb{margin-top:10px;font-size:14.5px;line-height:1.75;display:none}
  .qz-fb.show{display:block;border-radius:8px;padding:9px 12px}
  .qz-fb.ok{background:#f0fdf4;border:1px solid #bbf7d0;color:#166534}
  .qz-fb.bad{background:#fef2f2;border:1px solid #fecaca;color:#991b1b}
  /* 实验 */
  .cell.lab{border-color:#ddd6fe;background:#fbfaff}
  .cell.lab .cell-head{background:#f5f3ff;border-bottom-color:#ddd6fe}
  .badge.lab{background:#ede9fe;color:#6d28d9}
  .mini.go.lab{background:#7c3aed;border-color:#7c3aed;color:#fff}
  .mini.go.lab:hover{background:#6d28d9;color:#fff}
  .lab-hint{padding:8px 14px 2px;font-size:13.5px;color:#6b7280}
  .lab-answer{margin:0 14px 14px;background:#f8fafc;border:1px solid #e5e7eb;border-radius:8px;
    padding:10px 12px;font:13.5px/1.7 "Cascadia Code",monospace;white-space:pre-wrap;overflow-x:auto}
  .lab-answer.hidden{display:none}
  .out{padding:0 12px 12px}
  .out:empty{display:none}
  pre{margin:8px 0 0;padding:10px 12px;border-radius:9px;font:14px/1.65 "Cascadia Code","Consolas",monospace;
    white-space:pre-wrap;word-break:break-word}
  pre.out-pre{background:#f8fafc;border:1px solid #eef2f7;color:#374151}
  pre.err-pre{background:#fef2f2;border:1px solid #fecaca;color:#991b1b}
  .figblock{margin-top:10px;border:1px solid #eef2f7;border-radius:10px;overflow:hidden;background:#fff}
  .fig-img{display:block;width:100%;cursor:zoom-in;background:#fff}
  .fig-bar{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 10px;
    border-top:1px solid #f1f3f6;background:#fcfcfd;font-size:14px;color:#6b7280}
  .rc{border-top:1px dashed #e5e7eb;background:#fffbeb;padding:10px 12px}
  .rc summary{cursor:pointer;font-size:15px;color:#78350f;font-weight:600;outline:none}
  .rc summary .tag{font-size:11.5px;font-weight:400;background:#fde68a;color:#92400e;padding:1px 6px;border-radius:5px;margin-left:6px}
  .rc-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:10px 0 6px}
  .rc-grid div{background:#fff;border:1px solid #fde68a;border-radius:8px;padding:7px 9px;font-size:14.5px}
  .rc-grid span{display:block;color:#a16207;font-size:12.5px;margin-bottom:2px}
  .rc-grid b{color:#78350f;font-weight:600}
  .rc-nums{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}
  .rc-nums .num{display:inline-flex;align-items:center;gap:6px;background:#fff;border:1px solid #fde68a;
    border-radius:999px;padding:3px 10px;font-size:14px;color:#78350f}
  .rc-nums .num i{font-style:normal;color:#a16207;font-size:12.5px}
  .rc p{font-size:15px;line-height:1.75;margin:6px 0 0;color:#78350f}
  .rc p b{color:#92400e}
  .rc p.exp{background:#fff;border:1px solid #fde68a;border-radius:8px;padding:8px 10px}
  .side{display:flex;flex-direction:column;gap:12px;position:sticky;top:14px;max-height:calc(100vh - 28px);overflow:auto}
  .card{background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:14px}
  .card h2{font-size:13px;letter-spacing:.6px;text-transform:uppercase;color:#9ca3af;margin:0 0 10px}
  .progress{display:flex;align-items:center;gap:10px;margin-bottom:8px}
  .bar-bg{flex:1;height:9px;background:#eef2f7;border-radius:999px;overflow:hidden}
  .bar-fg{height:100%;width:0;background:linear-gradient(90deg,#34d399,#10b981);transition:width .3s}
  .progress b{font-size:16px;color:#111827}
  .progress span{font-size:13.5px;color:#6b7280}
  .outline{list-style:none;margin:0;padding:0}
  .outline li{display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px dashed #f1f3f6;cursor:pointer}
  .outline li:last-child{border-bottom:0}
  .outline li:hover .ol-title{color:#1d4ed8}
  .ol-num{flex:0 0 auto;width:22px;height:22px;border-radius:50%;background:#eff6ff;color:#1d4ed8;
    font-size:12.5px;display:flex;align-items:center;justify-content:center;font-weight:600}
  .ol-title{font-size:14px;color:#374151;line-height:1.4}
  .ol-count{font-size:12.5px;color:#9ca3af;margin-left:auto;white-space:nowrap}
  .steps{margin:0;padding-left:20px;font-size:14.5px;line-height:1.8;color:#4b5563}
  .steps li{margin-bottom:4px}
  .hint{font-size:14px;color:#6b7280;line-height:1.7;margin:8px 0 0}
  kbd{font:12.5px "Cascadia Code",monospace;background:#f3f4f6;border:1px solid #e5e7eb;border-bottom-width:2px;
    border-radius:4px;padding:1px 5px;color:#374151}
  .update-bar{display:flex;align-items:center;gap:12px;margin:0 0 14px;padding:10px 14px;
    background:#fffbeb;border:1px solid #fde68a;border-left:4px solid #f59e0b;border-radius:10px;
    color:#78350f;font-size:14.5px}
  .update-bar.hidden{display:none}
  .update-bar a{color:#b45309;font-weight:600;text-decoration:underline;white-space:nowrap}
  .update-bar button{margin-left:auto;border:0;background:transparent;color:#92400e;
    font-size:20px;line-height:1;cursor:pointer;padding:0 4px}
  .toast{position:fixed;right:18px;bottom:18px;background:#111827;color:#fff;font-size:15px;padding:10px 14px;
    border-radius:9px;opacity:0;transform:translateY(8px);transition:.2s;pointer-events:none;max-width:380px;line-height:1.5}
  .toast.show{opacity:1;transform:none}
  .lightbox{position:fixed;inset:0;background:rgba(17,24,39,.82);display:none;align-items:center;justify-content:center;
    z-index:50;padding:24px;cursor:zoom-out}
  .lightbox.show{display:flex}
  .lightbox img{max-width:96vw;max-height:94vh;background:#fff;border-radius:8px}
  .home-link{color:inherit;text-decoration:none}
  .home{max-width:980px}
  .hero{background:linear-gradient(135deg,#eff6ff,#f8fafc);border:1px solid #dbeafe;
    border-radius:16px;padding:24px 26px;margin-bottom:20px}
  .hero h2{margin:0 0 8px;font-size:25px}
  .hero-sub{color:#4b5563;font-size:15px;line-height:1.7;margin:0 0 14px}
  .hero-actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:4px}
  .mod-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:14px}
  .mod-card{display:block;background:#fff;border:1px solid #e5e7eb;border-radius:12px;
    padding:14px 16px;text-decoration:none;color:inherit;transition:.15s}
  .mod-card:hover{border-color:#93c5fd;box-shadow:0 4px 14px rgba(37,99,235,.08)}
  .mc-top{display:flex;justify-content:space-between;color:#6b7280;font-size:13px}
  .mc-num{font-weight:700;color:#1d4ed8}
  .mc-title{font-weight:600;font-size:16px;margin:6px 0 10px;line-height:1.45}
  .mc-bar{height:5px;background:#eff6ff;border-radius:3px;overflow:hidden}
  .mc-bar i{display:block;height:100%;background:#2563eb}
  .mc-meta{color:#6b7280;font-size:12.5px;margin-top:8px}
  .module-hero{margin-bottom:16px}
  .crumb{font-size:13.5px;color:#6b7280;margin-bottom:8px;display:flex;gap:8px;align-items:center}
  .crumb a{color:#1d4ed8;text-decoration:none}
  .module-hero h2{font-size:24px;margin:0 0 6px}
  .intro{margin:12px 0 16px}
  .toc{border:1px solid #e5e7eb;background:#fafafa;border-radius:12px;padding:12px 16px}
  .toc h3{margin:0 0 8px;font-size:15px}
  .toc ol{margin:0;padding-left:22px;line-height:1.9}
  .toc a{color:#1f2430;text-decoration:none}
  .toc a:hover{color:#1d4ed8;text-decoration:underline}
  .toc-meta{margin-left:10px;color:#9ca3af;font-size:12.5px}
  .outline .ol-group{padding:0;border-bottom:1px dashed #f1f3f6}
  .outline .ol-home{padding:0;border-bottom:1px dashed #f1f3f6;display:block}
  .outline .ol-home a{display:flex;align-items:center;gap:8px;padding:8px 0;color:#1f2430;
    font-size:14px;font-weight:600;text-decoration:none}
  .outline .ol-home a:hover{color:#1d4ed8}
  .outline .ol-home.current a{color:#1d4ed8}
  .outline .ol-group{display:block;cursor:default}
  .outline .ol-row{display:flex;align-items:center;gap:2px}
  .ol-toggle{flex:0 0 auto;width:26px;height:26px;border:0;background:transparent;color:#6b7280;
    font-size:18px;line-height:1;cursor:pointer;border-radius:6px;padding:0}
  .ol-toggle:hover{background:#eef2ff;color:#1d4ed8}
  .outline .ol-title{flex:1 1 auto;display:flex;align-items:center;gap:8px;padding:6px 0;
    color:#1f2430;font-size:14px;font-weight:500;text-decoration:none;line-height:1.4}
  .outline .ol-title:hover{color:#1d4ed8}
  .outline .ol-num{color:#6b7280;font-size:12.5px}
  .outline .ol-count{color:#9ca3af;font-size:12px;flex:0 0 auto}
  .outline .ol-sub{list-style:none;margin:0 0 8px;padding:0 0 0 30px;display:none}
  .outline .ol-group.open .ol-sub{display:block}
  .outline .ol-sub li{padding:3px 0;border:0;display:block}
  .outline .ol-sub a{color:#4b5563;font-size:13.5px;text-decoration:none;line-height:1.5}
  .outline .ol-sub a:hover{color:#1d4ed8}
  .ol-opt{margin-left:6px;font-size:11px;color:#b45309;background:#fef3c7;border-radius:4px;padding:0 4px}
  .ol-group.current .ol-title{color:#1d4ed8;font-weight:600}
  .sec-anchor{display:block;height:0;visibility:hidden;overflow:hidden}
</style>
</head>
<body>
<div class="app">
  <header>
    <div>
      <h1><a class="home-link" href="/">统计学代码实验室</a></h1>
      <p class="sub"><b id="nmod">—</b> 个模块 · <b id="nconcept">—</b> 段示例 · 每个概念都有讲解、示例代码和一道作业</p>
    </div>
    <div class="env" id="env">检测环境中…</div>
  </header>

  <div class="bar">
    <button class="btn primary" id="runAll">▶ 运行全部示例</button>
    <button class="btn" id="restart">↻ 重启内核</button>
    <button class="btn" id="openFig">📂 打开图片文件夹</button>
    <button class="btn ghost" id="reset">恢复课程</button>
    <span class="status" id="status"></span>
  </div>

  <div class="warn hidden" id="warn"></div>
  <div class="update-bar hidden" id="updateBar">
    <span id="updateText"></span>
    <a id="updateLink" href="#" target="_blank" rel="noopener">前往下载</a>
    <button id="updateClose" type="button" aria-label="关闭">×</button>
  </div>

  <main class="wrap">
    <div class="cells" id="cells"></div>
    <aside class="side">
      <section class="card">
        <h2>课程大纲</h2>
        <ul class="outline" id="outline"></ul>
      </section>
      <section class="card">
        <h2>作业进度</h2>
        <div class="progress">
          <b id="doneNum">0</b><span id="doneTotal">/ 0</span>
          <div class="bar-bg"><div class="bar-fg" id="bar"></div></div>
        </div>
        <p class="hint" id="progressHint">作业没做时直接运行，会看到提示，不会报错。</p>
      </section>
      <section class="card">
        <h2>读图四步法</h2>
        <ol class="steps">
          <li><b>横轴是谁？</b>哪个变量、什么单位。</li>
          <li><b>纵轴是谁？</b>次数、概率，还是另一个变量。</li>
          <li><b>找参照。</b>0 线、均值线、阈值线在哪。</li>
          <li><b>一句话结论。</b>形状 + 一个关键数字。</li>
        </ol>
      </section>
      <section class="card">
        <h2>快捷键</h2>
        <p class="hint"><kbd>Shift</kbd> + <kbd>Enter</kbd> 运行当前单元格</p>
        <p class="hint">改过的代码会自动存在浏览器里。</p>
      </section>
    </aside>
  </main>
  <div class="toast" id="toast"></div>
  <div class="lightbox" id="lightbox"><img id="lightimg" alt=""></div>
</div>

<script>
const CELLS = __CELLS__;
const MODULES = __MODULES__;
const N_TASKS = __NTASKS__;
const PAGE = __PAGE__;
const CURRENT = __CURRENT__;
const ALL_IDS = __ALLIDS__;
const LS_KEY = "statslab.course.v3";
const LS_OUTLINE = "statslab.outline.v1";
const LS_LAST = "statslab.last.v1";

let edits = {};
let passed = {};
const dom = {};
const cellEl = document.getElementById("cells");
const toastEl = document.getElementById("toast");
const lb = document.getElementById("lightbox");
const lbImg = document.getElementById("lightimg");

function esc(s){
  return String(s === undefined || s === null ? "" : s)
    .replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
}
function toast(msg){
  toastEl.textContent = msg;
  toastEl.classList.add("show");
  clearTimeout(toast._t);
  toast._t = setTimeout(()=>toastEl.classList.remove("show"), 2400);
}
function save(){
  try{ localStorage.setItem(LS_KEY, JSON.stringify({edits, passed})); }catch(e){}
}
function load(){
  try{
    const d = JSON.parse(localStorage.getItem(LS_KEY) || "{}");
    if(d.edits) edits = d.edits;
    if(d.passed) passed = d.passed;
  }catch(e){}
}

function renderTex(tex, display){
  if(window.katex && typeof katex.renderToString === "function"){
    try{
      return katex.renderToString(tex, {displayMode: !!display, throwOnError: false});
    }catch(e){}
  }
  return '<pre class="math-fallback">' + esc(tex) + "</pre>";
}

function fmtText(text){
  return esc(text)
    .replace(/!\[([^\]]*)\]\(([^)]+)\)/g, '<img class="md-img" alt="$1" src="$2">')
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>");
}
function inline(s){
  // 先把 $...$ 数学段切出来，原样交给 KaTeX；其余文本再做 HTML 转义。
  // 顺序颠倒会让 > 变成 &gt;，KaTeX 不认识实体，于是显示成乱码。
  const src = String(s);
  let out = "", last = 0, m;
  const re = /\$([^$\n]+?)\$/g;
  while((m = re.exec(src)) !== null){
    out += fmtText(src.slice(last, m.index));
    out += renderTex(m[1], false);
    last = m.index + m[0].length;
  }
  return out + fmtText(src.slice(last));
}

function renderMd(src){
  const lines = String(src).split("\n");
  let html = "", i = 0;
  while(i < lines.length){
    const line = lines[i];
    // 独立成行的 LaTeX 公式：$$ ... $$
    if(line.trim().startsWith("$$")){
      const buf = [line.trim()];
      i++;
      while(i < lines.length){
        buf.push(lines[i].trim());
        if(lines[i].trim().endsWith("$$")){ i++; break; }
        i++;
      }
      const tex = buf.join("\n").replace(/^\$\$/, "").replace(/\$\$$/, "").trim();
      html += '<div class="katex-block">' + renderTex(tex, true) + "</div>";
      continue;
    }
    if(/^```/.test(line)){
      i++; const buf = [];
      while(i < lines.length && !/^```/.test(lines[i])){ buf.push(lines[i]); i++; }
      i++;
      html += '<pre class="md-pre">' + esc(buf.join("\n")) + "</pre>";
      continue;
    }
    if(!line.trim()){ i++; continue; }
    if(/^#{1,4}\s/.test(line)){
      const lv = line.match(/^#+/)[0].length;
      const tag = "h" + Math.min(lv + 1, 5);
      html += "<" + tag + ">" + inline(line.replace(/^#+\s*/, "")) + "</" + tag + ">";
      i++; continue;
    }
    if(/^---+\s*$/.test(line)){ html += "<hr>"; i++; continue; }
    if(/^>\s?/.test(line)){
      const buf = [];
      while(i < lines.length && /^>\s?/.test(lines[i])){ buf.push(lines[i].replace(/^>\s?/, "")); i++; }
      const plain = buf.length ? buf[0].replace(/\*\*/g, "") : "";
      const cls = /^(本段用到|本实验用到)/.test(plain) ? ' class="usage"' : "";
      html += "<blockquote" + cls + ">" + buf.map(x=>inline(x)).join("<br>") + "</blockquote>";
      continue;
    }
    if(/^\s*[-*]\s+/.test(line)){
      const buf = [];
      while(i < lines.length && /^\s*[-*]\s+/.test(lines[i])){ buf.push(lines[i].replace(/^\s*[-*]\s+/, "")); i++; }
      html += "<ul>" + buf.map(x=>"<li>"+inline(x)+"</li>").join("") + "</ul>";
      continue;
    }
    if(/^\s*\d+\.\s+/.test(line)){
      const buf = [];
      while(i < lines.length && /^\s*\d+\.\s+/.test(lines[i])){ buf.push(lines[i].replace(/^\s*\d+\.\s+/, "")); i++; }
      html += "<ol>" + buf.map(x=>"<li>"+inline(x)+"</li>").join("") + "</ol>";
      continue;
    }
    if(/^\s*\|.*\|\s*$/.test(line)){
      const rows = [];
      while(i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])){ rows.push(lines[i].trim()); i++; }
      if(rows.length >= 2){
        const cells = r => r.replace(/^\||\|$/g, "").split("|").map(x=>x.trim());
        let t = '<table><thead><tr>' + cells(rows[0]).map(x=>"<th>"+inline(x)+"</th>").join("") + "</tr></thead><tbody>";
        for(let k = 2; k < rows.length; k++){
          t += "<tr>" + cells(rows[k]).map(x=>"<td>"+inline(x)+"</td>").join("") + "</tr>";
        }
        html += t + "</tbody></table>";
      }
      continue;
    }
    const buf = [line]; i++;
    while(i < lines.length && lines[i].trim() &&
          !/^(#{1,4}\s|>\s?|\s*[-*]\s+|\s*\d+\.\s+|```|\||---)/.test(lines[i])){
      buf.push(lines[i]); i++;
    }
    html += "<p>" + inline(buf.join(" ")) + "</p>";
  }
  return html;
}

function autoSize(ta){
  ta.style.height = "auto";
  ta.style.height = Math.max(Number(ta.dataset.min) || 110, ta.scrollHeight + 2) + "px";
}

function buildMd(cell){
  const el = document.createElement("div");
  el.className = "mdcell" + (cell.header ? " header" : "");
  el.id = "cell-" + cell.id;
  const body = document.createElement("div");
  body.className = "md";
  body.innerHTML = renderMd(cell.text);
  el.appendChild(body);
  if(cell.header){
    const mod = MODULES.find(m=>m.id === cell.module);
    const bar = document.createElement("div");
    bar.className = "modbar";
    const btn = document.createElement("button");
    btn.className = "btn";
    btn.textContent = "▶ 运行本模块的 " + (mod ? mod.count : 0) + " 段示例";
    btn.addEventListener("click", ()=>runModule(cell.module));
    const muted = document.createElement("span");
    muted.className = "muted";
    muted.textContent = "作业在这一模块每个小节的末尾";
    bar.appendChild(btn); bar.appendChild(muted);
    el.appendChild(bar);
  }
  cellEl.appendChild(el);
  dom[cell.id] = {el, kind: "md"};
}

function buildCode(cell){
  const isEx = cell.kind === "ex";
  const el = document.createElement("div");
  el.className = "cell " + (isEx ? "ex" : "py") + (passed[cell.id] ? " passed" : "");
  el.id = "cell-" + cell.id;

  const head = document.createElement("div");
  head.className = "cell-head";
  const badge = document.createElement("span");
  badge.className = "badge " + (isEx ? "ex" : "py");
  badge.textContent = isEx ? "作业" : "示例代码";
  const title = document.createElement("span");
  title.className = "cell-title";
  title.textContent = cell.title || "";
  const run = document.createElement("button");
  run.className = "mini go" + (isEx ? " ex" : "");
  run.textContent = "▶ 运行";
  const meta = document.createElement("span");
  meta.className = "meta";
  const toggle = document.createElement("button");
  toggle.className = "mini";
  const isDemo = !isEx;
  toggle.textContent = isDemo ? "展开代码" : "收起代码";
  toggle.style.display = isDemo ? "" : "none";
  head.appendChild(badge); head.appendChild(title); head.appendChild(toggle);
  head.appendChild(run); head.appendChild(meta);

  const ta = document.createElement("textarea");
  ta.spellcheck = false;
  ta.value = edits[cell.id] !== undefined ? edits[cell.id] : cell.text;
  ta.dataset.min = isEx ? 90 : 110;

  const out = document.createElement("div");
  out.className = "out";

  el.appendChild(head); el.appendChild(ta); el.appendChild(out);
  cellEl.appendChild(el);
  dom[cell.id] = {el, ta, out, meta, kind: cell.kind, module: cell.module};

  ta.addEventListener("input", ()=>{
    edits[cell.id] = ta.value; autoSize(ta);
    clearTimeout(ta._t); ta._t = setTimeout(save, 400);
  });
  ta.addEventListener("keydown", (e)=>{
    if(e.key === "Enter" && (e.shiftKey || e.ctrlKey || e.metaKey)){ e.preventDefault(); runCell(cell); return; }
    if(e.key === "Tab"){
      e.preventDefault();
      const s = ta.selectionStart, t = ta.selectionEnd;
      ta.setRangeText("    ", s, t, "end");
      edits[cell.id] = ta.value; save();
    }
  });
  run.addEventListener("click", ()=>runCell(cell));
  autoSize(ta);
  if(isDemo){
    ta.style.display = "none";
    toggle.addEventListener("click", ()=>{
      const shown = ta.style.display !== "none";
      ta.style.display = shown ? "none" : "block";
      toggle.textContent = shown ? "展开代码" : "收起代码";
      if(!shown) autoSize(ta);
    });
  }
}

/* ---------------- 小测单元格 ---------------- */
function buildQuiz(cell){
  const q = cell.quiz || {};
  const el = document.createElement("div");
  el.className = "cell quiz" + (passed[cell.id] ? " passed" : "");
  el.id = "cell-" + cell.id;

  const head = document.createElement("div");
  head.className = "cell-head";
  const badge = document.createElement("span");
  badge.className = "badge quiz"; badge.textContent = "小测";
  const title = document.createElement("span");
  title.className = "cell-title"; title.textContent = cell.title || "";
  head.appendChild(badge); head.appendChild(title);

  const body = document.createElement("div");
  body.className = "qz-body";
  const qEl = document.createElement("div");
  qEl.className = "qz-q"; qEl.textContent = q.q || "";
  body.appendChild(qEl);

  let chosen = null;
  let input = null;
  if (Array.isArray(q.options) && q.options.length){
    const opts = document.createElement("div");
    opts.className = "qz-opts";
    q.options.forEach(o=>{
      const btn = document.createElement("button");
      btn.textContent = o;
      btn.addEventListener("click", ()=>{
        chosen = o;
        Array.prototype.forEach.call(opts.children, b=>b.classList.toggle("on", b === btn));
      });
      opts.appendChild(btn);
    });
    body.appendChild(opts);
  } else {
    input = document.createElement("input");
    input.className = "qz-input";
    input.placeholder = "在这里填写";
    body.appendChild(input);
  }

  const row = document.createElement("div");
  row.className = "modbar";
  const submit = document.createElement("button");
  submit.className = "mini go"; submit.textContent = "提交答案";
  row.appendChild(submit);
  body.appendChild(row);

  const fb = document.createElement("div");
  fb.className = "qz-fb";
  body.appendChild(fb);

  submit.addEventListener("click", ()=>{
    let ok = false, userAns = "";
    if (Array.isArray(q.options) && q.options.length){
      if (!chosen){ fb.className = "qz-fb show bad"; fb.textContent = "先选一个选项再提交。"; return; }
      userAns = chosen;
      ok = chosen === q.answer;
    } else {
      const raw = (input.value || "").trim();
      if (!raw){ fb.className = "qz-fb show bad"; fb.textContent = "先填一个答案再提交。"; return; }
      userAns = raw;
      if (q.input === "number"){
        const a = parseFloat(raw), b = parseFloat(q.answer);
        const tol = (typeof q.tol === "number") ? q.tol : 0.02;
        ok = isFinite(a) && isFinite(b) && Math.abs(a - b) <= tol * Math.max(1, Math.abs(b));
      } else {
        ok = raw === String(q.answer).trim();
      }
    }
    fb.className = "qz-fb show " + (ok ? "ok" : "bad");
    fb.innerHTML = (ok ? "✅ 正确。" : "❌ 还不对，正确答案是「" + esc(q.answer) + "」。")
      + (q.explain ? "<br><b>解析：</b>" + esc(q.explain) : "");
    if (ok){
      passed[cell.id] = true;
      el.classList.add("passed");
      save(); updateProgress();
    }
  });

  el.appendChild(head); el.appendChild(body);
  cellEl.appendChild(el);
  dom[cell.id] = {el, kind: "quiz", module: cell.module};
}

/* ---------------- 实验单元格 ---------------- */
function buildLab(cell){
  const el = document.createElement("div");
  el.className = "cell lab";
  el.id = "cell-" + cell.id;

  const head = document.createElement("div");
  head.className = "cell-head";
  const badge = document.createElement("span");
  badge.className = "badge lab"; badge.textContent = "实验";
  const title = document.createElement("span");
  title.className = "cell-title"; title.textContent = cell.title || "";
  const meta = document.createElement("span");
  meta.className = "meta";
  head.appendChild(badge); head.appendChild(title); head.appendChild(meta);

  const hint = document.createElement("div");
  hint.className = "lab-hint";
  hint.textContent = "先自己写，运行看结果；卡住了再点「看参考答案」。";

  const ta = document.createElement("textarea");
  ta.spellcheck = false;
  ta.placeholder = "# 在这里写代码\n";
  ta.dataset.min = 120;
  ta.value = "";

  const out = document.createElement("div");
  out.className = "out";

  const row = document.createElement("div");
  row.className = "modbar";
  const run = document.createElement("button");
  run.className = "mini go lab"; run.textContent = "▶ 运行";
  const reveal = document.createElement("button");
  reveal.className = "mini"; reveal.textContent = "看参考答案";
  row.appendChild(run); row.appendChild(reveal);

  const answer = document.createElement("pre");
  answer.className = "lab-answer hidden";
  answer.textContent = cell.answer || "（本题没有参考答案）";

  el.appendChild(head); el.appendChild(hint); el.appendChild(ta);
  el.appendChild(row); el.appendChild(out); el.appendChild(answer);
  cellEl.appendChild(el);
  dom[cell.id] = {el, ta, out, meta, kind: "lab", module: cell.module};

  ta.addEventListener("input", ()=>autoSize(ta));
  ta.addEventListener("keydown", (e)=>{
    if(e.key === "Enter" && (e.shiftKey || e.ctrlKey || e.metaKey)){ e.preventDefault(); runClick(); }
  });
  run.addEventListener("click", runClick);
  reveal.addEventListener("click", ()=>{
    const hidden = answer.classList.toggle("hidden");
    reveal.textContent = hidden ? "看参考答案" : "收起参考答案";
  });
  autoSize(ta);

  async function runClick(){
    meta.textContent = "运行中…"; meta.className = "meta"; out.innerHTML = "";
    try{
      const res = await postJSON("/api/run", {code: ta.value});
      renderResult(cell, res);
    }catch(e){
      meta.textContent = "✗ 连接失败"; meta.className = "meta err";
    }
  }
}

/* ---------------- 数据块（只读、可复制） ---------------- */
function buildData(cell){
  const el = document.createElement("div");
  el.className = "cell data";
  el.id = "cell-" + cell.id;

  const head = document.createElement("div");
  head.className = "cell-head";
  const badge = document.createElement("span");
  badge.className = "badge data"; badge.textContent = "数据";
  const title = document.createElement("span");
  title.className = "cell-title"; title.textContent = cell.title || "";
  const copy = document.createElement("button");
  copy.className = "mini";
  copy.textContent = "复制";
  copy.addEventListener("click", ()=>{
    const text = (cell.text || "").trim();
    if(navigator.clipboard && navigator.clipboard.writeText){
      navigator.clipboard.writeText(text).then(
        ()=>{ copy.textContent = "✓ 已复制"; toast("数据已复制"); },
        ()=>{ toast("复制失败，请手动选中复制"); }
      );
    }else{
      toast("浏览器不支持自动复制，请手动选中复制");
    }
  });
  head.appendChild(badge); head.appendChild(title); head.appendChild(copy);

  const pre = document.createElement("pre");
  pre.className = "data-pre";
  pre.textContent = cell.text || "";

  el.appendChild(head); el.appendChild(pre);
  cellEl.appendChild(el);
  dom[cell.id] = {el, kind: "data", module: cell.module};
}

function moduleURL(num){ return "/module/" + num; }

function buildAll(){
  cellEl.innerHTML = "";
  Object.keys(dom).forEach(k=>delete dom[k]);
  if(PAGE === "home"){
    buildHome();
  }else{
    const mod = MODULES.find(m=>m.id === CURRENT);
    if(mod) renderModuleHero(mod);
    CELLS.forEach(c=>{
      if(c.kind === "md") buildMd(c);
      else if(c.kind === "quiz") buildQuiz(c);
      else if(c.kind === "lab") buildLab(c);
      else if(c.kind === "data") buildData(c);
      else buildCode(c);
      if(c.anchor && dom[c.id]){
        const a = document.createElement("span");
        a.id = "sec-" + c.anchor;
        a.className = "sec-anchor";
        cellEl.insertBefore(a, dom[c.id].el);
      }
    });
  }
  buildOutline();
  updateProgress();
}

function buildHome(){
  const last = Number(localStorage.getItem(LS_LAST) || -1);
  const resume = MODULES.find(m=>m.num === last && m.num > 0);
  let cards = "";
  MODULES.forEach(m=>{
    const ids = m.taskIds || [];
    const done = ids.filter(id=>passed[id]).length;
    const pct = ids.length ? Math.round(done / ids.length * 100) : 0;
    cards += '<a class="mod-card" href="' + moduleURL(m.num) + '">' +
      '<div class="mc-top"><span class="mc-num">模块 ' + m.num + '</span>' +
      '<span class="mc-count">' + m.count + ' 节 · ' + m.quiz + ' 题</span></div>' +
      '<div class="mc-title">' + esc(m.title) + '</div>' +
      '<div class="mc-bar"><i style="width:' + pct + '%"></i></div>' +
      '<div class="mc-meta">' + (ids.length ? "小测已完成 " + done + " / " + ids.length : "无小测") + '</div>' +
      '</a>';
  });
  const wrap = document.createElement("div");
  wrap.className = "home";
  wrap.innerHTML =
    '<section class="hero">' +
      '<h2>统计学代码实验室</h2>' +
      '<p class="hero-sub">11 个模块、57 个小节。每节由讲解、示例代码与小测组成，每章末有实验。</p>' +
      '<div class="hero-actions">' +
        (resume ? '<a class="btn primary" href="' + moduleURL(resume.num) + '">继续上次 · 模块 ' +
          resume.num + ' · ' + esc(resume.title) + '</a>' : '') +
        '<a class="btn" href="' + moduleURL(0) + '">从模块 0 开始</a>' +
      '</div>' +
    '</section>' +
    '<section class="mod-grid">' + cards + '</section>';
  cellEl.appendChild(wrap);
}

function renderModuleHero(mod){
  const typeLabel = {A:"概念型", B:"现象型", C:"计算型", L:"实验"};
  let toc = "";
  (mod.sections || []).forEach(s=>{
    toc += '<li><a href="#sec-' + s.id + '">' + esc(s.title) + '</a>' +
           '<span class="toc-meta">' + (typeLabel[s.type] || "") +
           (s.optional ? " · 选修" : "") + '</span></li>';
  });
  const demoN = CELLS.filter(c=>c.kind === "py").length;
  const el = document.createElement("div");
  el.className = "module-hero";
  el.innerHTML =
    '<div class="crumb"><a href="/">课程首页</a><span>/</span>模块 ' + mod.num + '</div>' +
    '<h2>' + esc(mod.title) + '</h2>' +
    '<p class="hero-sub">模块 ' + mod.num + ' · 共 ' + mod.count + ' 节 · ' + mod.quiz + ' 道小测' +
      (mod.lab ? ' · ' + mod.lab + ' 个实验' : '') + '</p>' +
    '<div class="hero-actions"><button class="btn" id="runModuleBtn">▶ 运行本章的 ' +
      demoN + ' 段示例</button></div>' +
    '<div class="intro md">' + renderMd(mod.intro || "") + '</div>' +
    '<div class="toc"><h3>本章小节</h3><ol>' + toc + '</ol></div>';
  cellEl.appendChild(el);
  const b = document.getElementById("runModuleBtn");
  if(b) b.addEventListener("click", ()=>runModule(mod.id));
}

function readOutlineState(){
  try{ return JSON.parse(localStorage.getItem(LS_OUTLINE) || "{}"); }catch(e){ return {}; }
}

function buildOutline(){
  const ul = document.getElementById("outline");
  ul.innerHTML = "";
  const state = readOutlineState();

  // 课程首页入口
  const homeLi = document.createElement("li");
  homeLi.className = "ol-home" + (PAGE === "home" ? " current" : "");
  const homeA = document.createElement("a");
  homeA.href = "/";
  homeA.innerHTML = '<span class="ol-num">⌂</span><span>课程首页</span>';
  homeLi.appendChild(homeA);
  ul.appendChild(homeLi);

  MODULES.forEach(m=>{
    const li = document.createElement("li");
    li.className = "ol-group";

    const row = document.createElement("div");
    row.className = "ol-row";

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "ol-toggle";
    btn.textContent = "▸";
    btn.setAttribute("aria-label", "展开或收起本章小节");
    btn.addEventListener("click", e=>{
      e.preventDefault();
      e.stopPropagation();
      const open = !li.classList.contains("open");
      li.classList.toggle("open", open);
      btn.textContent = open ? "▾" : "▸";
      const st = readOutlineState();
      if(open){ st[m.id] = true; }else{ delete st[m.id]; }
      try{ localStorage.setItem(LS_OUTLINE, JSON.stringify(st)); }catch(err){}
    });

    const title = document.createElement("a");
    title.className = "ol-title";
    title.href = moduleURL(m.num);
    title.innerHTML = '<span class="ol-num">' + m.num + "</span>" + esc(m.title);

    const count = document.createElement("span");
    count.className = "ol-count";
    count.textContent = m.count + " 节";

    row.appendChild(btn); row.appendChild(title); row.appendChild(count);
    li.appendChild(row);

    const sub = document.createElement("ul");
    sub.className = "ol-sub";
    (m.sections || []).forEach(s=>{
      const sli = document.createElement("li");
      const a = document.createElement("a");
      a.href = CURRENT === m.id ? ("#sec-" + s.id) : (moduleURL(m.num) + "#sec-" + s.id);
      a.textContent = s.title;
      if(s.optional){
        const tag = document.createElement("span");
        tag.className = "ol-opt"; tag.textContent = "选修";
        a.appendChild(tag);
      }
      if(CURRENT === m.id){
        a.addEventListener("click", e=>{
          e.preventDefault();
          const el = document.getElementById("sec-" + s.id);
          if(el) el.scrollIntoView({behavior:"smooth", block:"start"});
        });
      }
      sli.appendChild(a); sub.appendChild(sli);
    });
    li.appendChild(sub);

    const open = (CURRENT === m.id) || !!state[m.id];
    li.classList.toggle("open", open);
    if(open) btn.textContent = "▾";

    ul.appendChild(li);
  });
}

function updateProgress(){
  const done = Object.keys(passed).filter(k=>passed[k]).length;
  document.getElementById("doneNum").textContent = done;
  document.getElementById("doneTotal").textContent = "/ " + N_TASKS;
  const pct = N_TASKS ? Math.round(done / N_TASKS * 100) : 0;
  document.getElementById("bar").style.width = pct + "%";
  const hint = document.getElementById("progressHint");
  if(done >= N_TASKS && N_TASKS > 0){
    hint.textContent = "🎉 全部作业完成，你已经把统计学的骨干跑了一遍。";
  }else if(done === 0){
    hint.textContent = "作业没做时直接运行，会看到提示，不会报错。";
  }else{
    hint.textContent = "已完成 " + pct + "%，继续。";
  }
}

async function postJSON(url, body){
  const r = await fetch(url, {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify(body)});
  if(!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}

function cardHTML(c){
  let h = '<details class="rc" open><summary>读图卡 · ' + esc(c.title || "读图卡") +
          (c.auto ? '<span class="tag">自动生成</span>' : "") + "</summary>";
  h += '<div class="rc-grid"><div><span>横轴</span><b>' + esc(c.x || "—") + "</b></div>" +
       '<div><span>纵轴</span><b>' + esc(c.y || "—") + "</b></div></div>";
  const nums = c.numbers || {};
  const keys = Object.keys(nums);
  if(keys.length){
    h += '<div class="rc-nums">' + keys.map(k=>'<span class="num"><i>'+esc(k)+"</i>"+esc(nums[k])+"</span>").join("") + "</div>";
  }
  if(c.read) h += "<p><b>怎么读：</b>" + esc(c.read) + "</p>";
  if(c.explain) h += '<p class="exp"><b>结论：</b>' + esc(c.explain) + "</p>";
  return h + "</details>";
}

function renderResult(cell, res){
  const d = dom[cell.id];
  if(!d) return;
  d.el.classList.remove("busy");
  d.meta.textContent = (res.ok ? "✓ " : "✗ ") + (res.elapsed || 0).toFixed(2) + "s";
  d.meta.className = "meta " + (res.ok ? "ok" : "err");
  d.out.innerHTML = "";

  const stdout = res.stdout || "";
  const stderr = res.stderr || "";

  if(stdout.trim()){
    const pre = document.createElement("pre");
    pre.className = "out-pre"; pre.textContent = stdout;
    d.out.appendChild(pre);
  }
  if(stderr.trim()){
    const pre = document.createElement("pre");
    pre.className = "err-pre"; pre.textContent = stderr;
    d.out.appendChild(pre);
  }
  (res.figures || []).forEach((f, k)=>{
    const block = document.createElement("div");
    block.className = "figblock";
    const img = document.createElement("img");
    img.className = "fig-img";
    img.src = "data:image/png;base64," + f.b64;
    img.addEventListener("click", ()=>{ lbImg.src = img.src; lb.classList.add("show"); });
    const bar = document.createElement("div");
    bar.className = "fig-bar";
    const label = document.createElement("span");
    label.textContent = "图 " + (k + 1);
    const btn = document.createElement("button");
    btn.className = "mini";
    btn.textContent = "保存图片";
    btn.addEventListener("click", ()=>saveOne(f.b64, figName(cell), btn));
    bar.appendChild(label); bar.appendChild(btn);
    block.appendChild(img); block.appendChild(bar);
    const card = (res.cards || [])[k];
    if(card) block.insertAdjacentHTML("beforeend", cardHTML(card));
    d.out.appendChild(block);
  });

  if(cell.kind === "ex" && res.ok && stdout.indexOf("✅") >= 0 && stdout.indexOf("❌") < 0){
    passed[cell.id] = true;
    d.el.classList.add("passed");
    save(); updateProgress();
  }
}

async function runCell(cell){
  const d = dom[cell.id];
  if(!d || !d.ta) return;
  d.el.classList.add("busy");
  d.meta.textContent = "运行中…";
  d.meta.className = "meta";
  try{
    const res = await postJSON("/api/run", {code: d.ta.value});
    renderResult(cell, res);
  }catch(e){
    d.el.classList.remove("busy");
    d.meta.textContent = "✗ 连接失败";
    d.meta.className = "meta err";
    d.out.innerHTML = '<pre class="err-pre">连不上本地服务。确认 stats_lab.py 还在运行。</pre>';
  }
}

async function runModule(mid){
  const list = CELLS.filter(c=>c.kind === "py" && c.module === mid);
  for(let i = 0; i < list.length; i++){
    document.getElementById("status").textContent = "运行模块 " + mid + "：" + (i + 1) + " / " + list.length;
    await runCell(list[i]);
  }
  document.getElementById("status").textContent = "本模块示例跑完了";
}

function figName(cell){
  const d = new Date();
  const p = n => String(n).padStart(2, "0");
  return (cell.id || "fig") + "_" + p(d.getHours()) + p(d.getMinutes()) + p(d.getSeconds());
}

async function saveOne(b64, name, btn){
  try{
    const r = await postJSON("/api/save", {b64, name});
    if(btn) btn.textContent = "✓ 已保存";
    toast("已保存到 " + r.rel);
  }catch(e){ toast("保存失败：" + e.message); }
}

async function runAll(){
  const btn = document.getElementById("runAll");
  btn.disabled = true;
  const list = CELLS.filter(c=>c.kind === "py");
  for(let i = 0; i < list.length; i++){
    document.getElementById("status").textContent = "运行示例 " + (i + 1) + " / " + list.length;
    await runCell(list[i]);
  }
  btn.disabled = false;
  document.getElementById("status").textContent = "全部 " + list.length + " 段示例运行完成";
}

async function checkUpdate(){
  try{
    const r = await fetch("/api/update");
    const info = await r.json();
    if(!info || !info.ok || !info.newer || !info.url) return;
    const bar = document.getElementById("updateBar");
    document.getElementById("updateText").textContent =
      "发现新版本 v" + info.latest + "（当前 v" + info.current + "）";
    const link = document.getElementById("updateLink");
    link.href = info.url;
    bar.classList.remove("hidden");
    document.getElementById("updateClose").addEventListener("click", ()=>bar.classList.add("hidden"));
  }catch(e){}
}

async function loadEnv(){
  try{
    const r = await fetch("/api/env");
    const e = await r.json();
    const pill = ["端口 <b>" + (location.port || "80") + "</b>",
                  "Python <b>" + esc(e.python) + "</b>"];
    if(e.matplotlib) pill.push("matplotlib <b>" + esc(e.matplotlib) + "</b>");
    if(e.numpy) pill.push("numpy <b>" + esc(e.numpy) + "</b>");
    document.getElementById("env").innerHTML = pill.join(" · ");
    if(!e.matplotlib || !e.numpy){
      const w = document.getElementById("warn");
      w.classList.remove("hidden");
      w.innerHTML = "缺少绘图库，示例会报错。在当前 Python 里运行：<br>" +
        '<code>pip install numpy matplotlib</code><br>装完点「重启内核」再试。';
    }
  }catch(err){}
}

document.getElementById("runAll").addEventListener("click", runAll);
document.getElementById("restart").addEventListener("click", async ()=>{
  document.getElementById("status").textContent = "重启内核中…";
  try{ await postJSON("/api/restart", {}); document.getElementById("status").textContent = "内核已重启"; }
  catch(e){ document.getElementById("status").textContent = "重启失败"; }
});
document.getElementById("openFig").addEventListener("click", async ()=>{
  try{ const r = await postJSON("/api/openfigures", {}); toast(r.msg || "已打开"); }
  catch(e){ toast("打开失败：" + e.message); }
});
document.getElementById("reset").addEventListener("click", ()=>{
  if(!confirm("恢复课程？你改过的代码和作业进度会清空。")) return;
  edits = {}; passed = {};
  try{ localStorage.removeItem(LS_KEY); }catch(e){}
  buildAll();
  document.getElementById("status").textContent = "课程已恢复";
});
lb.addEventListener("click", ()=>lb.classList.remove("show"));
document.addEventListener("keydown", e=>{ if(e.key === "Escape") lb.classList.remove("show"); });

document.getElementById("nmod").textContent = MODULES.length;
const _mod = MODULES.find(m=>m.id === CURRENT);
const _demoTotal = MODULES.reduce((s,m)=>s + (m.demo || 0), 0);
document.getElementById("nconcept").textContent =
  (PAGE === "module" && _mod) ? (_mod.demo || 0) : _demoTotal;
if(PAGE === "home"){
  document.getElementById("runAll").style.display = "none";
}
if(PAGE === "module" && _mod){
  document.title = "模块 " + _mod.num + " · " + _mod.title + " · 统计学代码实验室";
  try{ localStorage.setItem(LS_LAST, String(_mod.num)); }catch(e){}
}else{
  document.title = "统计学代码实验室";
}
load();
checkUpdate();
(function prune(){
  const ids = new Set(ALL_IDS);
  Object.keys(edits).forEach(k=>{ if(!ids.has(k)) delete edits[k]; });
  Object.keys(passed).forEach(k=>{ if(!ids.has(k)) delete passed[k]; });
})();
buildAll();
loadEnv();
if(location.hash && location.hash.indexOf("#sec-") === 0){
  setTimeout(()=>{ const el = document.querySelector(location.hash); if(el) el.scrollIntoView({block:"start"}); }, 120);
}

if(new URLSearchParams(location.search).get("run") === "1"){
  setTimeout(()=>runAll(), 400);
}
</script>
</body>
</html>
'''


def render_page(current_num=None):
    """current_num 为 None 时渲染课程首页，否则渲染单个模块页。"""
    if current_num is None:
        cells, page, current_id = [], "home", ""
    else:
        mod = next((m for m in MODULES if m["num"] == current_num), None)
        if mod is None:
            return None
        cells = [c for c in CELLS if c["module"] == mod["id"]]
        page, current_id = "module", mod["id"]
    return (HTML
            .replace("__CELLS__", json.dumps(cells, ensure_ascii=False))
            .replace("__MODULES__", json.dumps(MODULE_META, ensure_ascii=False))
            .replace("__NTASKS__", str(N_TASKS))
            .replace("__PAGE__", json.dumps(page))
            .replace("__CURRENT__", json.dumps(current_id))
            .replace("__ALLIDS__", json.dumps([c["id"] for c in CELLS], ensure_ascii=False)))


# ---------------------------------------------------------------- HTTP 服务
class Handler(BaseHTTPRequestHandler):
    server_version = "StatsLab/2.0"

    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            return {}
        if n > 40 * 1024 * 1024:
            raise ValueError("请求过大")
        return json.loads(self.rfile.read(n).decode("utf-8"))

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            self._send(200, render_page(None), "text/html; charset=utf-8")
        elif re.match(r"^/module/(\d+)/?$", path):
            num = int(re.match(r"^/module/(\d+)/?$", path).group(1))
            html = render_page(num)
            if html is None:
                self._send(404, "没有这个模块", "text/plain; charset=utf-8")
            else:
                self._send(200, html, "text/html; charset=utf-8")
        elif path == "/api/env":
            self._json(env_info())
        elif path == "/api/health":
            self._json({"ok": True, "version": APP_VERSION,
                        "kernel": KERNEL.alive, "cells": len(CELLS)})
        elif path == "/api/update":
            self._json(update_info())
        elif path == "/favicon.ico":
            self._send(204, b"")
        elif path.startswith("/vendor/"):
            vroot = os.path.normpath(os.path.join(ROOT, "vendor"))
            full = os.path.normpath(os.path.join(vroot, path[len("/vendor/"):]))
            if not full.startswith(vroot + os.sep) or not os.path.isfile(full):
                self._send(404, "not found", "text/plain; charset=utf-8")
            else:
                ext = os.path.splitext(full)[1].lower()
                ctype = {".js": "application/javascript; charset=utf-8",
                         ".css": "text/css; charset=utf-8",
                         ".woff2": "font/woff2", ".woff": "font/woff",
                         ".ttf": "font/ttf"}.get(ext, "application/octet-stream")
                with open(full, "rb") as f:
                    self._send(200, f.read(), ctype)
        elif path.startswith("/docs/"):
            docs_root = os.path.normpath(os.path.join(ROOT, "docs"))
            full = os.path.normpath(os.path.join(docs_root, path[len("/docs/"):]))
            if not full.startswith(docs_root + os.sep) or not os.path.isfile(full):
                self._send(404, "not found", "text/plain; charset=utf-8")
            else:
                ext = os.path.splitext(full)[1].lower()
                ctype = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                         ".svg": "image/svg+xml", ".gif": "image/gif",
                         ".webp": "image/webp"}.get(ext, "application/octet-stream")
                with open(full, "rb") as f:
                    self._send(200, f.read(), ctype)
        else:
            self._send(404, "not found", "text/plain; charset=utf-8")

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            data = self._body()
        except Exception as exc:
            self._json({"ok": False, "stderr": "请求解析失败：%s" % exc}, 400)
            return

        if path == "/api/run":
            code = data.get("code", "")
            if not str(code).strip():
                self._json({"ok": True, "stdout": "", "stderr": "", "figures": [], "cards": [], "elapsed": 0})
                return
            self._json(KERNEL.run(code))
        elif path == "/api/restart":
            try:
                self._json(KERNEL.restart())
            except Exception as exc:
                self._json({"ok": False, "stderr": str(exc)}, 500)
        elif path == "/api/save":
            try:
                b64 = data["b64"]
                name = re.sub(r'[\\/:*?"<>|]', "_", str(data.get("name") or "figure")).strip() or "figure"
                if not name.lower().endswith(".png"):
                    name += ".png"
                os.makedirs(FIGDIR, exist_ok=True)
                path_out = os.path.join(FIGDIR, name)
                stem, ext = os.path.splitext(name)
                i = 2
                while os.path.exists(path_out):
                    path_out = os.path.join(FIGDIR, "%s_%d%s" % (stem, i, ext))
                    i += 1
                with open(path_out, "wb") as f:
                    f.write(base64.b64decode(b64))
                self._json({"ok": True, "path": path_out,
                            "rel": "figures/" + os.path.basename(path_out)})
            except Exception as exc:
                self._json({"ok": False, "stderr": str(exc)}, 500)
        elif path == "/api/openfigures":
            os.makedirs(FIGDIR, exist_ok=True)
            msg = FIGDIR
            try:
                if sys.platform.startswith("win"):
                    os.startfile(FIGDIR)  # noqa: S606
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", FIGDIR])
                else:
                    subprocess.Popen(["xdg-open", FIGDIR])
                msg = "已打开 figures 文件夹"
            except Exception as exc:
                msg = "打不开文件夹，路径是：%s（%s）" % (FIGDIR, exc)
            self._json({"ok": True, "msg": msg, "path": FIGDIR})
        else:
            self._send(404, "not found", "text/plain; charset=utf-8")


class LabServer(ThreadingHTTPServer):
    """本地服务。

    Windows 上 SO_REUSEADDR 允许两个程序绑同一个端口（正是「和量化学习台抢 8765」的根源），
    所以这里一律关掉复用：端口被占就直接换下一个，绝不和别的程序共用。
    """

    allow_reuse_address = False
    daemon_threads = True


def port_busy(port):
    """有程序在监听、或者绑定失败，都算被占用。"""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.25):
            return True
    except OSError:
        pass
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", port))
        return False
    except OSError:
        return True
    finally:
        s.close()


def pick_port(preferred, span=40):
    for port in range(preferred, preferred + span):
        if not port_busy(port):
            return port
    raise RuntimeError("端口 %d～%d 都被占用了，用 --port 指定一个空端口吧" %
                       (preferred, preferred + span - 1))


def main():
    if "--kernel" in sys.argv:
        # 打包后由 exe 自身再启动一个内核进程
        import lab_kernel  # noqa: F401  导入即进入 stdin 循环
        return
    ap = argparse.ArgumentParser(description="统计学代码实验室")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT,
                    help="默认 %d；被占用会自动往后找空端口" % DEFAULT_PORT)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    if not FROZEN and not os.path.exists(KERNEL_PATH):
        print("找不到内核文件 lab_kernel.py，请把它和 stats_lab.py 放在同一个文件夹。")
        sys.exit(1)

    port = pick_port(args.port)
    url = "http://127.0.0.1:%d" % port
    server = LabServer(("127.0.0.1", port), Handler)

    info = env_info()
    print("=" * 60)
    print("  统计学代码实验室 v%s —— 完整课程" % APP_VERSION)
    print("  地址：%s" % url)
    if port != args.port:
        print("  ⚠ 端口 %d 已被其他本地程序占用（常见：量化学习台、Jupyter 等），"
              "已自动改用 %d" % (args.port, port))
        print("     浏览器请打开上面的地址；两个软件可以同时开着，互不影响。")
    n_sections = sum(len(m.get("sections") or m.get("concepts") or []) for m in MODULES)
    print("  模块 %d 个 · 小节 %d 个 · 示例 %d 段 · 小测 %d 题 · 实验 %d 个" % (
        len(MODULES), n_sections, N_DEMOS, N_QUIZ, N_LAB))
    print("  Python %s" % info["python"])
    if info.get("matplotlib"):
        print("  matplotlib %s ✓" % info["matplotlib"])
    else:
        print("  ⚠ 没检测到 matplotlib，先运行：pip install numpy matplotlib")
    print("  版本：%s（更新检查：GitHub Releases）" % APP_VERSION)
    print("  图片目录：%s" % FIGDIR)
    print("  关闭窗口或按 Ctrl+C 退出")
    print("=" * 60)

    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n再见。")
    finally:
        KERNEL.kill()


if __name__ == "__main__":
    main()
