# -*- coding: utf-8 -*-
"""一键出包：PyInstaller onedir → 免安装目录 → payload.zip → Setup.exe。

用法（在项目根目录）：
    python scripts/build_release.py            # 完整构建
    python scripts/build_release.py --skip-app  # 跳过 PyInstaller，用已有 dist/启动
"""
import argparse
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = open(os.path.join(ROOT, "VERSION"), encoding="utf-8").read().strip()
DIST = os.path.join(ROOT, "dist")
APP_SRC = os.path.join(DIST, "启动")
APP_OUT = os.path.join(DIST, "统计学代码实验室-" + VERSION)
TOOLS = os.path.join(ROOT, "build", "_tools")
PYLIBS = os.path.join(ROOT, ".pylibs")
PY = sys.executable
PAYLOAD = os.path.join(DIST, "payload.zip")
INSTALLER_NAME = "统计学代码实验室-Setup"


def run(cmd, env=None):
    print(">", " ".join(cmd))
    subprocess.run(cmd, check=True, env=env,
                   stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)


def build_app():
    if os.path.isdir(APP_SRC):
        shutil.rmtree(APP_SRC, ignore_errors=True)
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([PYLIBS, TOOLS])
    run([PY, "-m", "PyInstaller", "--noconfirm", "--clean", "--console",
         "--onedir", "--name", "启动",
         "--distpath", DIST, "--workpath", os.path.join(ROOT, "build", "work"),
         "--specpath", os.path.join(ROOT, "build"),
         "--hidden-import", "matplotlib.backends.backend_agg",
         os.path.join(ROOT, "stats_lab.py")], env=env)


def assemble():
    if os.path.isdir(APP_OUT):
        shutil.rmtree(APP_OUT, ignore_errors=True)
    os.makedirs(APP_OUT, exist_ok=True)
    for name in os.listdir(APP_SRC):
        shutil.move(os.path.join(APP_SRC, name), os.path.join(APP_OUT, name))
    shutil.copytree(os.path.join(ROOT, "docs"), os.path.join(APP_OUT, "docs"), dirs_exist_ok=True)
    shutil.copytree(os.path.join(ROOT, "vendor"), os.path.join(APP_OUT, "vendor"), dirs_exist_ok=True)
    for name in ("VERSION", "README.md", "LICENSE", "WORKFLOW.md",
                 "统计学代码实验室-使用说明.md"):
        src = os.path.join(ROOT, name)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(APP_OUT, name))


def make_zip(out_path):
    if os.path.exists(out_path):
        os.remove(out_path)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for base, _, files in os.walk(APP_OUT):
            for name in files:
                full = os.path.join(base, name)
                rel = os.path.relpath(full, APP_OUT)
                z.write(full, rel)
    return out_path


def build_installer():
    env = os.environ.copy()
    env["PYTHONPATH"] = TOOLS
    run([PY, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--console",
         "--name", INSTALLER_NAME,
         "--distpath", DIST,
         "--workpath", os.path.join(ROOT, "build", "installer_work"),
         "--specpath", os.path.join(ROOT, "build", "installer_spec"),
         "--add-data", PAYLOAD + ";.",
         os.path.join(ROOT, "scripts", "installer.py")], env=env)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-app", action="store_true")
    args = ap.parse_args()
    os.makedirs(DIST, exist_ok=True)
    if not args.skip_app:
        build_app()
    assemble()
    make_zip(PAYLOAD)
    portable = os.path.join(DIST, "统计学代码实验室-%s-portable.zip" % VERSION)
    shutil.copy2(PAYLOAD, portable)
    build_installer()
    setup = os.path.join(DIST, INSTALLER_NAME + ".exe")
    print("\n输出：")
    for p in (APP_OUT, portable, setup):
        print("  %s" % p)
    if os.path.exists(setup):
        print("  安装包大小：%.1f MB" % (os.path.getsize(setup) / 1024 / 1024))


if __name__ == "__main__":
    main()
