# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the Windows build.

Run from the ``tankdesigner`` directory on Windows:

    pyinstaller packaging\\tankdesigner.spec --noconfirm --clean

The result is ``dist\\tankdesigner.exe`` (console executable) with the
report templates and web front end bundled inside.
"""

import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

# Paths inside a spec are resolved relative to the spec file's folder
# (SPECPATH = .../tankdesigner/packaging), so anchor everything at the
# project root to make the build independent of the working directory.
project_root = os.path.abspath(os.path.join(SPECPATH, os.pardir))
src_dir = os.path.join(project_root, "src")

datas = collect_data_files("tankdesigner")

# uvicorn loads its loop/protocol implementations dynamically; collect the
# submodules that actually exist on the build machine (Windows: h11,
# httptools, websockets, asyncio...).
hiddenimports = collect_submodules("uvicorn") + [
    "tankdesigner.web",
    "jinja2.ext",
]

a = Analysis(
    [os.path.join(src_dir, "tankdesigner", "__main__.py")],
    pathex=[src_dir],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "coverage"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="tankdesigner",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
