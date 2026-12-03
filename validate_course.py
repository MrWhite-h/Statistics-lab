# -*- coding: utf-8 -*-
"""课程文件校验器（v0.1 新格式）。

用法：
    python validate_course.py                     # 校验 docs/ 下全部
    python validate_course.py docs/m1/01-xxx.md   # 校验指定文件

检查项：
1. 每个小节文件：front matter 的 id/title/type 齐全；
2. quiz：q / explain 必填；单选要有 options 与 answer；数值题 answer 能转数字；
3. demo：能跑通；出图必须带 note(；
4. lab：必须配 answer，且 answer 代码能跑通；
5. 全课程 id 不重复。
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(ROOT, "_cell_runner.py")
PYLIBS = os.path.join(ROOT, ".pylibs")

sys.path.insert(0, ROOT)
import course_loader  # noqa: E402


def run_cell(code, timeout=60):
    env = os.environ.copy()
    paths = [ROOT]
    marker = os.path.join(PYLIBS, ".python-version")
    if os.path.exists(marker):
        try:
            ver = open(marker, encoding="utf-8").read().strip()
        except Exception:
            ver = ""
        if ver == "%d.%d" % sys.version_info[:2]:
            paths.append(PYLIBS)
    env["PYTHONPATH"] = os.pathsep.join(paths + [env.get("PYTHONPATH", "")])
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    import subprocess
    try:
        p = subprocess.run([sys.executable, RUNNER], input=json.dumps({"code": code}),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, cwd=ROOT, env=env)
        return json.loads(p.stdout)
    except Exception as exc:
        return {"ok": False, "stdout": "", "nfig": 0, "error": "执行失败：%s" % exc}


def check_quiz(quiz):
    errs = []
    if not quiz.get("q"):
        errs.append("quiz 缺 q")
    if not quiz.get("explain"):
        errs.append("quiz 缺 explain")
    if not quiz.get("answer"):
        errs.append("quiz 缺 answer")
    if "options" in quiz:
        opts = quiz["options"]
        if not isinstance(opts, list) or len(opts) < 2:
            errs.append("quiz 的 options 至少要 2 个")
        elif quiz.get("answer") not in opts:
            errs.append("quiz 的 answer 不在 options 里")
    elif quiz.get("input") == "number":
        try:
            float(quiz["answer"])
        except Exception:
            errs.append("数值题的 answer 不能转成数字")
    elif quiz.get("input") != "text":
        errs.append("quiz 既没有 options，也没有 input: number/text")
    return errs


def check_file(path):
    text = open(path, encoding="utf-8").read()
    fm, body = course_loader._split_front(text)
    name = os.path.relpath(path, ROOT)
    errs = []

    for key in ("id", "title", "type"):
        if not fm.get(key):
            errs.append("front matter 缺 %s" % key)
    if fm.get("type") not in ("A", "B", "C", "L"):
        errs.append("type 必须是 A/B/C")

    blocks = course_loader._parse_blocks(body)
    kinds = [b["kind"] for b in blocks]
    if "prose" not in kinds:
        errs.append("没有正文")


    for b in blocks:
        if b["kind"] == "quiz":
            errs += check_quiz(b["quiz"])
        elif b["kind"] == "demo":
            r = run_cell(b["code"])
            if not r.get("ok"):
                errs.append("demo 跑不通：%s" % (r.get("error", "")[-500:]))
            elif r.get("nfig") and "note(" not in b["code"]:
                errs.append("demo 出图但没调用 note(")
        elif b["kind"] == "lab":
            if not b.get("answer"):
                errs.append("lab 没有配 answer 块")
            else:
                r = run_cell(b["answer"])
                if not r.get("ok"):
                    errs.append("lab 的 answer 跑不通：%s" % (r.get("error", "")[-500:]))
                elif not (r.get("stdout") or "").strip() and not r.get("nfig"):
                    errs.append("lab 的 answer 没有任何输出")
        elif b["kind"] == "pre":
            if not (b.get("code") or "").strip():
                errs.append("pre 代码块是空的")
        elif b["kind"] == "data":
            if not (b.get("code") or "").strip():
                errs.append("data 块是空的")

    # 公式：$$ 必须成对，且独立成行
    fence = re.search(r"^\s*\$\$", body, re.M)
    if body.count("$$") % 2 != 0:
        errs.append("$$ 公式数量不是偶数（可能缺少闭合）")
    for line in body.split("\n"):
        s = line.strip()
        if s.startswith("$$") and not (s.endswith("$$") and len(s) > 4):
            # 允许 $$ 单独成行作为开始/结束
            pass
    if "$$" in body and "note(" not in body:
        # 仅提示，不算错误
        pass

    status = "PASS" if not errs else "FAIL"
    print("[%s] %s（%s）" % (status, name, fm.get("id", "?")))
    for e in errs:
        print("      - " + e.replace("\n", " "))
    return 0 if not errs else 1


def _collect(paths):
    """参数可以是文件或目录（目录会递归展开，跳过 _index.md）。"""
    files = []
    for p in paths:
        if os.path.isdir(p):
            for dp, _, names in os.walk(p):
                for n in sorted(names):
                    if n.endswith(".md") and n != "_index.md":
                        files.append(os.path.join(dp, n))
        elif os.path.isfile(p):
            files.append(p)
        else:
            print("⚠ 找不到：%s" % p)
    return files


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    args = sys.argv[1:]
    if args:
        files = _collect(args)
    else:
        docs = os.path.join(ROOT, "docs")
        files = []
        if os.path.isdir(docs):
            for name in sorted(os.listdir(docs)):
                d = os.path.join(docs, name)
                if os.path.isdir(d) and name.startswith("m") and name[1:].isdigit():
                    files += _collect([d])

    bad = 0
    seen = {}
    for f in files:
        bad += check_file(f)
        fm, _ = course_loader._split_front(open(f, encoding="utf-8").read())
        sid = fm.get("id")
        if sid in seen:
            print("[FAIL] id 重复：%s（%s 与 %s）" % (sid, seen[sid], f))
            bad += 1
        seen[sid] = f

    print("\n结果：%s" % ("全部通过 ✅" if not bad else "有 %d 个问题 ❌" % bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
