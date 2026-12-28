# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置（Windows / macOS 通用）

- Windows：产出 dist/BigpicClient/BigpicClient.exe（带 .ico 图标与版本资源）
- macOS：产出 dist/BigpicClient.app（带 .icns 图标与 Info.plist 版本号）
依赖 pyvips-binary 提供 libvips 动态库，打包时一并收集。
"""
import glob
import os
import sys
import sysconfig

HERE = os.path.abspath(os.path.dirname(SPEC)) if 'SPEC' in globals() else os.getcwd()
IS_MAC = sys.platform == 'darwin'

ICON = os.path.join(HERE, 'app_icon.icns' if IS_MAC else 'app_icon.ico')
VERSION_FILE = os.path.join(HERE, 'version_info.txt') if IS_MAC is False else None
if VERSION_FILE is not None and not os.path.isfile(VERSION_FILE):
    VERSION_FILE = None

APP_VERSION = '1.0'

# 图标既用于应用包，也作为数据文件供运行时 setWindowIcon 使用
datas = []
for name in ('app_icon.ico', 'app_icon.icns'):
    p = os.path.join(HERE, name)
    if os.path.isfile(p):
        datas.append((p, '.'))

binaries = []
libdir = sysconfig.get_paths()['purelib']
for pat in ('libvips-*', 'libglib-*', 'libgobject-*', 'libintl-*'):
    for p in glob.glob(os.path.join(libdir, pat)):
        if p.lower().endswith(('.dll', '.dylib', '.so')) or '.so.' in os.path.basename(p):
            binaries.append((p, '.'))

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=['_libvips'],
    hookspath=[],
    runtime_hooks=[],
    excludes=['tkinter'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='BigpicClient',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=ICON,
    version=VERSION_FILE,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='BigpicClient',
)

if IS_MAC:
    app = BUNDLE(
        coll,
        name='BigpicClient.app',
        icon=ICON,
        bundle_identifier='cn.sportfilm.bigpic',
        info_plist={
            'CFBundleName': 'BigpicClient',
            'CFBundleDisplayName': '百亿大像素客户端',
            'CFBundleShortVersionString': APP_VERSION,
            'CFBundleVersion': APP_VERSION,
            'NSHighResolutionCapable': True,
            'NSRequiresAquaSystemAppearance': False,
        },
    )
