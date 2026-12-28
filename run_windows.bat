@echo off
chcp 65001 >nul
cd /d %~dp0
setlocal enabledelayedexpansion

set PY=
where py >nul 2>nul && set PY=py -3
if "%PY%"=="" (where python >nul 2>nul && set PY=python)
if "%PY%"=="" (
  echo.
  echo 未检测到 Python，请先安装 Python 3.9 及以上版本：https://www.python.org/downloads/
  echo 安装时请勾选 "Add Python to PATH"。
  echo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo 首次运行：正在创建运行环境并安装依赖，请保持网络畅通...
  %PY% -m venv .venv || goto :fail
  ".venv\Scripts\python.exe" -m pip install -q --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || goto :fail
)

start "" ".venv\Scripts\pythonw.exe" main.py
exit /b 0

:fail
echo.
echo 依赖安装失败，请检查网络后重试。
pause
exit /b 1
