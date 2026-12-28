@echo off
chcp 65001 >nul
rem 在 Windows 上打包为独立 exe（无需目标机器安装 Python）
cd /d %~dp0

set PY=
where py >nul 2>nul && set PY=py -3
if "%PY%"=="" (where python >nul 2>nul && set PY=python)
if "%PY%"=="" (
  echo 未检测到 Python，请先安装 Python 3.9+（安装时勾选 Add Python to PATH）。
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv || goto :fail
)
".venv\Scripts\python.exe" -m pip install -q --upgrade pip
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt pyinstaller || goto :fail

".venv\Scripts\pyinstaller.exe" --noconfirm --clean bigpic_client.spec || goto :fail

echo.
echo 打包完成：dist\BigpicClient\BigpicClient.exe
pause
exit /b 0

:fail
echo.
echo 打包失败，请查看上方日志。
pause
exit /b 1
