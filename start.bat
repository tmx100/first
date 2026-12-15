@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

rem 星骸馆 · 线上科幻文物展览馆 一键启动（Windows 双击运行）
rem 可传参：start.bat --prod / --no-open / --reinstall

set "PYTHONUTF8=1"
where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 未找到 Python，请先安装 Python 3.11+ 并勾选 "Add python.exe to PATH"。
  pause
  exit /b 1
)

python "%~dp0scripts\start.py" %*
if errorlevel 1 (
  echo.
  echo 启动失败，请查看上方错误信息。
  pause
  exit /b 1
)
endlocal
