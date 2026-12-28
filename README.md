# 百亿大像素客户端（BigpicClient）

用于上传百亿级大像素图片的桌面客户端：选择本地图片 → 本机切片 → 分块上传 → 在网站上生成可浏览的全景 / 矩阵作品。基于 PySide6 桌面界面，切片与上传全部在本地完成，不经过第三方图床。

当前版本：**v1.0**

## 功能

- **两种上传模式**：大像素全景（pano）和大像素矩阵（flat）
- **本机切片**：使用 libvips（pyvips）在本地生成多级瓦片，支持超大分辨率图片
- **断点续传与任务管理**：上传记录、未完成任务、已上传作品列表，失败任务可续传或丢弃（丢弃后服务器未完成数据清除、额度自动返还）
- **账号与额度**：登录后显示可用上传张数与账户余额，支持记住账号（不保存密码）
- **会话安全**：token / secret 本地加密保存，可自动登录；接口通信由 `bpsecure.py` 负责签名与设备绑定
- **跨平台**：Windows 与 macOS，同一套源码

## 目录结构

```
bigpic-client/
├── main.py               # 程序入口与全部界面（登录页、主界面、上传页）
├── bpcore.py             # 业务编排：切片任务、上传流程、作品记录
├── bptiler.py            # libvips 切片（全景 / 矩阵瓦片生成）
├── bpapi.py              # 服务端接口客户端
├── bpsecure.py           # 会话加密、设备标识、请求签名
├── bigpic_client.spec    # PyInstaller 打包配置（Windows + macOS 通用）
├── version_info.txt      # Windows 可执行文件版本资源（1.0）
├── app_icon.ico          # Windows 图标（16~256 多尺寸）
├── app_icon.icns         # macOS 图标（16~1024 多尺寸）
├── app_icon.png          # 图标源图（1024×1024，透明底）
├── build_windows.bat     # Windows 一键打包脚本
├── build_macos.sh        # macOS 一键打包脚本
├── run_windows.bat       # Windows 源码直跑（自动建虚拟环境）
├── run_macos.command     # macOS 源码直跑
└── requirements.txt      # 运行依赖
```

## 环境要求

- Python 3.9+（CI 使用 3.12）
- 依赖：`PySide6-Essentials`、`pyvips` + `pyvips-binary`（自带 libvips 动态库）、`numpy`、`requests`

## 本地运行（源码）

Windows：

```bat
run_windows.bat
```

macOS：

```bash
./run_macos.command
```

首次运行会自动创建 `.venv` 并安装依赖，之后直接启动。

## 打包

PyInstaller 不支持跨平台编译，**Windows 包只能在 Windows 上打，macOS 包只能在 macOS 上打**。

Windows（产物为 `dist\BigpicClient\BigpicClient.exe`，需连同 `_internal` 目录一起分发）：

```bat
build_windows.bat
```

macOS（产物为 `dist/BigpicClient.app`）：

```bash
./build_macos.sh
```

两种平台共用 `bigpic_client.spec`：Windows 侧写入 `.ico` 图标与 `version_info.txt` 版本资源；macOS 侧写入 `.icns` 图标，并在 `Info.plist` 中写入 `CFBundleShortVersionString = 1.0`。

## GitHub Actions 自动打包

工作流见 `.github/workflows/build.yml`，在以下时机触发：

- 推送到 `main` 分支
- 推送 `v*` 标签（如 `v1.0`）
- 手动 `workflow_dispatch`

构建矩阵：

| 任务 | Runner | 平台 | 产物 |
| --- | --- | --- | --- |
| Windows x64 | `windows-latest` | Windows 10/11 x64 | `BigpicClient-windows-x64.zip` |
| macOS arm64（新，Apple Silicon） | `macos-15` | macOS 11+，M1/M2/M3/M4 | `BigpicClient-macos-arm64.zip` |
| macOS x86_64（旧，Intel） | `macos-15-intel` | macOS 10.15+ Intel / M 系列经 Rosetta 2 | `BigpicClient-macos-x86_64.zip` |

普通构建结束后，产物可在该次运行页面的 **Artifacts** 下载；推送 `v*` 标签时会额外创建一个 GitHub Release 并附上全部产物。

> `macos-14`（2026-11 下线）、`macos-13`（2025-12 下线）已停止提供，因此使用 `macos-15`（arm64）与 `macos-15-intel`（x86_64）。arm64 运行器仅对公开仓库开放，本仓库保持 Public 才能产出 Apple Silicon 原生包。

## 分发注意事项

- **Windows**：整目录分发（`BigpicClient.exe` + `_internal/`），单独拷贝 exe 无法运行。
- **macOS**：未签名 / 未公证的 `.app` 首次打开会被 Gatekeeper 拦截，正式分发建议用 Apple 开发者账号签名并公证：

  ```bash
  codesign --deep --force -s "Developer ID Application: <你的证书名>" dist/BigpicClient.app
  xcrun notarytool submit <zip> --keychain-profile <profile> --wait
  xcrun stapler staple dist/BigpicClient.app
  ```

- 应用图标与版本号：图标文件 `app_icon.ico` / `app_icon.icns`，版本号同时存在于代码常量 `APP_VERSION`（`main.py`）、`version_info.txt`（Windows 版本资源）和 `Info.plist`（macOS），升级版本时三处需同步修改。

## 说明

服务端接口地址、购买链接等常量位于 `main.py` 顶部（`WEB_BASE` / `BUY_URL` / `PRICE`），如切换环境请一并调整。
