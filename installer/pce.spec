# PyInstaller build settings: bundles Python and every library into dist\PriceChangeExplainer\
# so the user never installs Python. Build from the repo folder with:
#   .venv\Scripts\pyinstaller installer\pce.spec --noconfirm
import os

from PyInstaller.utils.hooks import collect_submodules

SRC = os.path.join(SPECPATH, "..", "src")

a = Analysis(
    [os.path.join(SPECPATH, "entry.py")],
    pathex=[SRC],
    # uvicorn loads some of its parts by name at run time, so PyInstaller cannot see them.
    hiddenimports=collect_submodules("uvicorn"),
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PriceChangeExplainer",
    console=True,  # the console window is the app: closing it stops the app
    upx=False,
)

# One folder (not one file): starts faster and fewer antivirus false alarms.
coll = COLLECT(exe, a.binaries, a.datas, name="PriceChangeExplainer", upx=False)
