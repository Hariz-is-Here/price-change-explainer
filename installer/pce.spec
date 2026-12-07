r"""PyInstaller build settings. Bundles Python and every library into dist\PriceChangeExplainer\
so the user never installs Python. Build from the repo folder:

    .venv\Scripts\pyinstaller installer\pce.spec --noconfirm

One folder, not one file: it starts faster and gets fewer antivirus false alarms.
uvicorn loads some of its parts by name at run time, so they are listed as hidden imports.
The console window is the app: closing it stops the app.
"""

import os

from PyInstaller.utils.hooks import collect_submodules

SRC = os.path.join(SPECPATH, "..", "src")

a = Analysis(
    [os.path.join(SPECPATH, "entry.py")],
    pathex=[SRC],
    hiddenimports=collect_submodules("uvicorn"),
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PriceChangeExplainer",
    console=True,
    upx=False,
)

coll = COLLECT(exe, a.binaries, a.datas, name="PriceChangeExplainer", upx=False)
