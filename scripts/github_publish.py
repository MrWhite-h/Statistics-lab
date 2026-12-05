# -*- coding: utf-8 -*-
"""把源码与课程提交到 GitHub，并创建 Release 上传安装包（无需 git）。

用法：
    set GITHUB_TOKEN=... 
    python scripts/github_publish.py --repo MrWhite-h/Statistics-lab --version 2.0.0
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROXY = os.environ.get("HTTPS_PROXY") or "http://127.0.0.1:7890"

INCLUDE_FILES = [
    "README.md", "LICENSE", "WORKFLOW.md", "VERSION", ".gitignore",
    "统计学代码实验室-使用说明.md", "启动代码实验室.bat",
    "stats_lab.py", "lab_kernel.py", "course_loader.py", "statviz.py",
    "validate_course.py", "_cell_runner.py",
]
INCLUDE_DIRS = ["docs", "vendor", "scripts"]
SKIP_DIRS = {"__pycache__", "out", ".tmp"}
BINARY_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".woff", ".woff2",
              ".ttf", ".otf", ".exe", ".zip", ".ico"}


def opener():
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": PROXY, "https": PROXY}))


def _retry(fn, attempts=8, base=2.0):
    """网络抖动时重试，指数退避。"""
    last = None
    for i in range(attempts):
        try:
            return fn()
        except Exception as exc:
            last = exc
            time.sleep(min(20.0, base * (i + 1)))
    raise last


def api(op, path, data=None, token=None, raw=False, timeout=120):
    url = "https://api.github.com" + path
    body = json.dumps(data).encode("utf-8") if data is not None else None

    def call():
        req = urllib.request.Request(url, data=body, method=op)
        req.add_header("Authorization", "Bearer " + token)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("User-Agent", "stats-lab-release")
        if body:
            req.add_header("Content-Type", "application/json")
        with opener().open(req, timeout=timeout) as r:
            text = r.read().decode("utf-8")
        return text if raw else json.loads(text)

    return _retry(call)


def collect_files():
    files = []
    for name in INCLUDE_FILES:
        p = os.path.join(ROOT, name)
        if os.path.isfile(p):
            files.append(p)
    for d in INCLUDE_DIRS:
        base = os.path.join(ROOT, d)
        if not os.path.isdir(base):
            continue
        for cur, dirs, names in os.walk(base):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            for n in names:
                p = os.path.join(cur, n)
                rel = os.path.relpath(p, base)
                if rel.startswith("out" + os.sep):
                    continue
                files.append(p)
    return files


def blob_for(path, token, repo):
    data = open(path, "rb").read()
    payload = {"content": base64.b64encode(data).decode("ascii"), "encoding": "base64"}
    return api("POST", "/repos/%s/git/blobs" % repo, payload, token)["sha"]


def ensure_initialized(repo, token):
    """空仓库没有 commit 时，Git Data API 会失败；先用 Contents API 建一个占位文件。"""
    try:
        api("GET", "/repos/%s/git/ref/heads/main" % repo, token=token)
        return
    except Exception:
        pass
    print("初始化空仓库…")
    api("PUT", "/repos/%s/contents/.gitkeep" % repo, {
        "message": "init",
        "content": "",
    }, token, timeout=60)


def publish(repo, token, version, tag, setup, portable):
    ensure_initialized(repo, token)
    # 1) 单个提交：blobs → tree → commit
    files = collect_files()
    entries = []
    for i, path in enumerate(files, 1):
        rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
        sha = blob_for(path, token, repo)
        mode = "100755" if rel.endswith(".bat") else "100644"
        entries.append({"path": rel, "mode": mode, "type": "blob", "sha": sha})
        if i % 20 == 0:
            print("  已上传 %d / %d" % (i, len(files)))
    print("文件总数：", len(files))

    tree = api("POST", "/repos/%s/git/trees" % repo,
               {"tree": entries}, token)
    commit = api("POST", "/repos/%s/git/commits" % repo,
                 {"message": "v%s：免安装安装包与 GitHub 发布" % version,
                  "tree": tree["sha"], "parents": []}, token)
    print("提交：", commit["sha"])

    try:
        api("PATCH", "/repos/%s/git/refs/heads/main" % repo,
            {"sha": commit["sha"], "force": True}, token)
    except Exception:
        api("POST", "/repos/%s/git/refs" % repo,
            {"ref": "refs/heads/main", "sha": commit["sha"]}, token)
    print("main 已更新")

    try:
        api("POST", "/repos/%s/git/refs" % repo,
            {"ref": "refs/tags/" + tag, "sha": commit["sha"]}, token)
    except Exception as exc:
        print("tag 已存在或创建失败：", exc)

    try:
        release = api("GET", "/repos/%s/releases/tags/%s" % (repo, tag), token=token)
        print("Release 已存在，复用：", release["html_url"])
    except Exception:
        release = api("POST", "/repos/%s/releases" % repo, {
            "tag_name": tag,
            "target_commitish": "main",
            "name": "v%s" % version,
            "body": ("统计学代码实验室 v%s\n\n"
                     "- 免安装安装包：下载 `统计学代码实验室-Setup.exe`，双击安装\n"
                     "- 免安装版：下载 `统计学代码实验室-%s-portable.zip`\n"
                     "- 已安装用户启动后会自动检查新版本" % (version, version)),
            "draft": False, "prerelease": False,
        }, token, timeout=60)
        print("Release：", release["html_url"])

    for path in (setup, portable):
        if not path or not os.path.exists(path):
            continue
        name = os.path.basename(path)
        size = os.path.getsize(path)
        print("上传 %s（%.1f MB）…" % (name, size / 1024 / 1024))
        url = ("https://uploads.github.com/repos/%s/releases/%d/assets?name=%s"
               % (repo, release["id"], urllib.parse.quote(name)))

        def do_upload():
            data = open(path, "rb").read()
            req = urllib.request.Request(url, data=data, method="POST")
            req.add_header("Authorization", "Bearer " + token)
            req.add_header("Content-Type", "application/octet-stream")
            req.add_header("User-Agent", "stats-lab-release")
            with opener().open(req, timeout=1800) as r:
                return json.loads(r.read().decode("utf-8"))

        asset = _retry(do_upload, attempts=5, base=5.0)
        print("  资产：", asset["browser_download_url"])
    return release["html_url"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--tag", default=None)
    ap.add_argument("--setup", default=None)
    ap.add_argument("--portable", default=None)
    args = ap.parse_args()
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        print("缺少 GITHUB_TOKEN")
        return 1
    version = args.version
    tag = args.tag or ("v" + version)
    dist = os.path.join(ROOT, "dist")
    setup = args.setup or os.path.join(dist, "统计学代码实验室-Setup.exe")
    portable = args.portable or os.path.join(
        dist, "统计学代码实验室-%s-portable.zip" % version)
    print(publish(args.repo, token, version, tag, setup, portable))
    return 0


if __name__ == "__main__":
    sys.exit(main())
