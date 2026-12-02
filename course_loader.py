# -*- coding: utf-8 -*-
"""课程加载器：把 docs/ 下的 Markdown 解析成结构化课程。

解析结果（每个模块）：
{
  "id": "m1", "num": 1, "title": "...", "intro": "markdown",
  "sections": [
     {"id": "m1c1", "title": "1.1 ...", "type": "A", "prev": [], "next": ["m1c2"],
      "blocks": [
          {"kind": "prose", "md": "..."},
          {"kind": "demo",  "code": "..."},
          {"kind": "quiz",  "quiz": {...}},
          {"kind": "lab",   "code": "...", "answer": "..."},
      ]}
  ]
}
"""
import os
import re

DOCS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs")

_FENCE = re.compile(r"^(`{3,})\s*([\w +-]*)\s*$")


def _split_front(text):
    """拆出 --- ... --- 之间的键值对。"""
    meta = {}
    text = text.lstrip("\ufeff")
    if not text.startswith("---"):
        return meta, text
    lines = text.split("\n")
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return meta, text
    for line in lines[1:end]:
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        val = val.strip()
        if val.startswith("[") and val.endswith("]"):
            items = [x.strip() for x in val[1:-1].split(",") if x.strip()]
            meta[key.strip()] = items
        else:
            meta[key.strip()] = val
    return meta, "\n".join(lines[end + 1:])


def _parse_quiz(text):
    """解析 quiz 块的 key: value 行。多行值向后追加。"""
    quiz = {}
    last = None
    for raw in text.split("\n"):
        line = raw.rstrip()
        if not line.strip():
            continue
        if ":" in line:
            key, _, val = line.partition(":")
            key = key.strip().lower()
            quiz[key] = val.strip()
            last = key
        elif last:
            quiz[last] = (quiz[last] + " " + line.strip()).strip()

    if "options" in quiz and isinstance(quiz["options"], str):
        opts = quiz["options"].strip()
        if opts.startswith("[") and opts.endswith("]"):
            opts = opts[1:-1]
        quiz["options"] = [x.strip() for x in opts.split(",") if x.strip()]

    for key in ("tol",):
        if key in quiz:
            try:
                quiz[key] = float(quiz[key])
            except ValueError:
                pass
    return quiz


def _parse_blocks(body):
    """把正文拆成 prose / demo / quiz / lab(+answer)。"""
    blocks = []
    lines = body.split("\n")
    i = 0
    buf = []

    def flush():
        md = "\n".join(buf).strip()
        if md:
            blocks.append({"kind": "prose", "md": md})
        buf.clear()

    while i < len(lines):
        m = _FENCE.match(lines[i].strip())
        if not m:
            buf.append(lines[i])
            i += 1
            continue

        fence = m.group(1)
        info = m.group(2).strip().lower()
        close = None
        j = i + 1
        while j < len(lines):
            if lines[j].strip().startswith(fence):
                close = j
                break
            j += 1
        if close is None:
            buf.append(lines[i])
            i += 1
            continue

        code = "\n".join(lines[i + 1:close])
        flush()

        if not info:
            blocks.append({"kind": "pre", "code": code})
        elif "quiz" in info:
            blocks.append({"kind": "quiz", "quiz": _parse_quiz(code)})
        elif "lab" in info:
            blocks.append({"kind": "lab", "code": code})
        elif "answer" in info:
            # 挂到最近的 lab 上
            for b in reversed(blocks):
                if b["kind"] == "lab" and "answer" not in b:
                    b["answer"] = code
                    break
            else:
                blocks.append({"kind": "answer", "code": code})
        elif "data" in info:
            # 只展示、可复制的数据块，不执行
            blocks.append({"kind": "data", "code": code})
        elif "demo" in info or info == "python":
            blocks.append({"kind": "demo", "code": code})
        else:
            blocks.append({"kind": "pre", "code": code})
        i = close + 1

    flush()
    return blocks


def _load_module(dir_path):
    index = os.path.join(dir_path, "_index.md")
    if not os.path.exists(index):
        return None
    meta, _ = _split_front(open(index, encoding="utf-8").read())
    if not meta.get("id"):
        return None

    sections = []
    for name in sorted(os.listdir(dir_path)):
        if not name.endswith(".md") or name == "_index.md":
            continue
        path = os.path.join(dir_path, name)
        text = open(path, encoding="utf-8").read()
        fm, body = _split_front(text)
        if not fm.get("id") or not fm.get("title"):
            print("⚠ 跳过（缺 id/title）：%s" % path)
            continue
        sections.append({
            "id": fm["id"],
            "title": fm["title"],
            "type": fm.get("type", "B"),
            "optional": str(fm.get("optional", "")).lower() in ("true", "1", "yes"),
            "prev": fm.get("prev") or [],
            "next": fm.get("next") or [],
            "blocks": _parse_blocks(body),
            "file": path,
        })

    return {
        "id": meta["id"],
        "num": int(meta.get("num", 99)),
        "title": meta.get("title", ""),
        "intro": _split_front(open(index, encoding="utf-8").read())[1].strip(),
        "sections": sections,
    }


def load_course(docs_dir=DOCS):
    """返回按 num 排序的模块列表；目录不存在时返回空列表。"""
    if not os.path.isdir(docs_dir):
        return []
    modules = []
    for name in sorted(os.listdir(docs_dir)):
        d = os.path.join(docs_dir, name)
        if not os.path.isdir(d) or not re.match(r"m\d+", name):
            continue
        m = _load_module(d)
        if m:
            modules.append(m)
    modules.sort(key=lambda x: x["num"])
    return modules


if __name__ == "__main__":
    for mod in load_course():
        print("模块 %d：%s（%d 节）" % (mod["num"], mod["title"], len(mod["sections"])))
        for s in mod["sections"]:
            kinds = [b["kind"] for b in s["blocks"]]
            print("   ", s["id"], s["title"], "|", s["type"], "|", kinds)
