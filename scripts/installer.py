# -*- coding: utf-8 -*-
"""统计学代码实验室安装器（PyInstaller 单文件）。

payload.zip 由 build_release.py 生成，包含：启动.exe、_internal/、docs/、vendor/、VERSION 等。
运行时把 payload 解压到 %LOCALAPPDATA%\\Programs\\统计学代码实验室，创建快捷方式与卸载信息。
"""
import os
import shutil
import subprocess
import sys
import tempfile
import winreg
import zipfile

APP_NAME = "统计学代码实验室"
PUBLISHER = "统计学代码实验室"
REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\StatsLab"


def app_dir():
    override = os.environ.get("STATSLAB_INSTALL_DIR")
    if override:
        return override
    return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                        "Programs", APP_NAME)


def ask(prompt):
    try:
        return input(prompt).strip().lower()
    except EOFError:
        return ""


def payload_path():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "payload.zip")


def shell_folders():
    ps = ("$d=[Environment]::GetFolderPath('Desktop');"
          "$s=[Environment]::GetFolderPath('Programs');"
          "Write-Output $d; Write-Output $s")
    out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps],
                                  text=True, encoding="utf-8", errors="replace")
    lines = [x.strip() for x in out.splitlines() if x.strip()]
    return lines[0], lines[1]


def make_shortcut(link_path, target):
    ps = ('$ws = New-Object -ComObject WScript.Shell; '
          '$s = $ws.CreateShortcut("%s"); '
          '$s.TargetPath = "%s"; $s.WorkingDirectory = "%s"; '
          '$s.IconLocation = "%s"; $s.Save()') % (
        link_path, target, os.path.dirname(target), target)
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def write_uninstaller(target):
    ps1 = r'''$ErrorActionPreference = "SilentlyContinue"
Start-Sleep -Milliseconds 800
$target = Join-Path $env:LOCALAPPDATA "Programs\统计学代码实验室"
$desktop = [Environment]::GetFolderPath("Desktop")
$programs = [Environment]::GetFolderPath("Programs")
Remove-Item (Join-Path $desktop "统计学代码实验室.lnk") -Force
Remove-Item (Join-Path $programs "统计学代码实验室.lnk") -Force
$reg = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\StatsLab"
Remove-Item $reg -Recurse -Force
Get-Process -Name "启动" -ErrorAction SilentlyContinue | Stop-Process -Force
for ($i = 0; $i -lt 10; $i++) {
    Remove-Item $target -Recurse -Force
    if (-not (Test-Path $target)) { break }
    Start-Sleep -Milliseconds 500
}
Remove-Item $MyInvocation.MyCommand.Path -Force
'''
    with open(os.path.join(target, "uninstall.ps1"), "w", encoding="utf-8-sig") as f:
        f.write(ps1)
    bat = ('@echo off\r\n'
           'copy /y "%~dp0uninstall.ps1" "%TEMP%\\statslab_uninstall.ps1" >nul\r\n'
           'powershell -NoProfile -ExecutionPolicy Bypass -File "%TEMP%\\statslab_uninstall.ps1"\r\n')
    with open(os.path.join(target, "uninstall.bat"), "w", encoding="ascii") as f:
        f.write(bat)


def register_uninstall(target, version, exe):
    key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY)
    values = {
        "DisplayName": "%s %s" % (APP_NAME, version),
        "DisplayVersion": version,
        "Publisher": PUBLISHER,
        "InstallLocation": target,
        "DisplayIcon": exe,
        "UninstallString": 'cmd /c "%s"' % os.path.join(target, "uninstall.bat"),
        "NoModify": "1",
        "NoRepair": "1",
    }
    for name, value in values.items():
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
    winreg.CloseKey(key)


def read_payload_version():
    try:
        with zipfile.ZipFile(payload_path()) as z:
            return z.read("VERSION").decode("utf-8").strip()
    except Exception:
        return "2.0.0"


def main():
    print("=" * 56)
    print("  %s 安装程序" % APP_NAME)
    print("=" * 56)
    src = payload_path()
    if not os.path.exists(src):
        print("安装包缺少 payload.zip，请重新下载。")
        input("按回车退出…")
        return 1
    target = app_dir()
    version = read_payload_version()

    if os.path.isdir(target) and os.listdir(target):
        ans = ask("检测到已安装 %s，是否覆盖更新？(Y/n) " % target)
        if ans not in ("", "y", "yes"):
            print("已取消。")
            ask("按回车退出…")
            return 0

    print("正在解压到 %s …" % target)
    if os.path.isdir(target):
        shutil.rmtree(target, ignore_errors=True)
    os.makedirs(target, exist_ok=True)
    with zipfile.ZipFile(src) as z:
        z.extractall(target)

    exe = os.path.join(target, "启动.exe")
    if os.environ.get("STATSLAB_SKIP_SHORTCUTS") == "1":
        print("（测试模式：跳过快捷方式与注册表）")
    else:
        print("正在创建快捷方式与卸载信息…")
        try:
            desktop, programs = shell_folders()
            make_shortcut(os.path.join(desktop, APP_NAME + ".lnk"), exe)
            make_shortcut(os.path.join(programs, APP_NAME + ".lnk"), exe)
            write_uninstaller(target)
            register_uninstall(target, version, exe)
        except Exception as exc:
            print("快捷方式创建失败（不影响使用）：", exc)

    print("安装完成：%s" % target)
    ans = ask("现在启动吗？(Y/n) ")
    if ans in ("", "y", "yes"):
        subprocess.Popen([exe], cwd=target)
    ask("按回车退出…")
    return 0


if __name__ == "__main__":
    sys.exit(main())
