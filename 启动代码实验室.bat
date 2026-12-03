@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
title 统计学代码实验室
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PY="
set "BUNDLED="

rem 1) 优先用本机装好的 Python
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
    where python >nul 2>nul
    if not errorlevel 1 (
        python -c "import sys" >nul 2>nul
        if not errorlevel 1 set "PY=python"
    )
)

rem 2) 本机没装 Python，就借 DeepSeek Harness 自带的运行时
if not defined PY (
    for /d %%D in ("%USERPROFILE%\.dsh\dsh-runtimes\*") do (
        if defined PY goto :havepy
        if exist "%%~fD\dependencies\python\python.exe" (
            set PY="%%~fD\dependencies\python\python.exe"
            set "BUNDLED=1"
        )
    )
)

:havepy
if not defined PY (
    echo.
    echo   没有找到可用的 Python。
    echo   请安装 Python 3.12（安装时勾选 Add Python to PATH），然后重新双击本文件。
    echo.
    pause
    exit /b 1
)

if defined BUNDLED (
    set "PYTHONPATH=%~dp0.pylibs;%~dp0;%PYTHONPATH%"
) else (
    set "PYTHONPATH=%~dp0;%PYTHONPATH%"
)

echo   正在启动，浏览器会自动打开……
echo   这个黑窗口不要关，关了程序就退出了。
echo.
%PY% "%~dp0stats_lab.py" %*
if errorlevel 1 (
    echo.
    echo   启动失败，把上面几行报错发给我。
    pause
)
