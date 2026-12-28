#!/bin/bash
cd "$(dirname "$0")" || exit 1

if ! command -v python3 >/dev/null 2>&1; then
  echo "未检测到 python3，请先安装 Python 3.9+（https://www.python.org/downloads/macos/）"
  read -n 1 -s -r -p "按任意键退出"
  exit 1
fi

if [ ! -x ".venv/bin/python3" ]; then
  echo "首次运行：创建运行环境并安装依赖，请保持网络畅通..."
  python3 -m venv .venv || exit 1
  ./.venv/bin/python3 -m pip install -q --upgrade pip
  ./.venv/bin/python3 -m pip install -q -r requirements.txt || {
    echo "依赖安装失败，请检查网络后重试。"
    read -n 1 -s -r -p "按任意键退出"
    exit 1
  }
fi

exec ./.venv/bin/python3 main.py
