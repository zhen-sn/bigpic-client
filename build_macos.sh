#!/bin/bash
# 在 macOS 上打包为 .app：./build_macos.sh
# 产物：dist/BigpicClient.app（已带 .icns 图标，版本号 1.0）
cd "$(dirname "$0")" || exit 1

if [ ! -x ".venv/bin/python3" ]; then
  python3 -m venv .venv || exit 1
fi

./.venv/bin/python3 -m pip install -q --upgrade pip
./.venv/bin/python3 -m pip install -q -r requirements.txt pyinstaller || exit 1

./.venv/bin/pyinstaller --noconfirm --clean bigpic_client.spec || exit 1

echo "打包完成：dist/BigpicClient.app"
echo "分发给他人时建议先签名并公证：codesign --deep --force -s \"Developer ID Application: xxx\" dist/BigpicClient.app"
