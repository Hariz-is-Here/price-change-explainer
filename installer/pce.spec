r"""PyInstaller build settings. Bundles Python and every library into dist\PriceChangeExplainer\
so the user never installs Python. Build from the repo folder:

    .venv\Scripts\pyinstaller installer\pce.spec --noconfirm

One folder, not one file: it starts faster and gets fewer antivirus false alarms.
uvicorn loads some of its parts by name at run time, so they are listed as hidden imports.
The pages, the prompts and the sample go in as data. The sample is copied next to the program
(dist\PriceChangeExplainer\sample_data), where settings.sample_dir() looks for it, and only its
two data folders go in, not the script that cut it. No .env, key, test or company file is ever added.
The console window is the app: closing it stops the app.
"""

import os
import shutil

from PyInstaller.utils.hooks import collect_submodules

REPO = os.path.abspath(os.path.join(SPECPATH, ".."))
SRC = os.path.join(REPO, "src")
WEB = os.path.join(SRC, "pce", "web")

a = Analysis(
    [os.path.join(SPECPATH, "entry.py")],
    pathex=[SRC],
    hiddenimports=collect_submodules("uvicorn") + ["tkinter", "tkinter.filedialog"],
    datas=[
        (os.path.join(WEB, "templates"), os.path.join("pce", "web", "templates")),
        (os.path.join(WEB, "static"), os.path.join("pce", "web", "static")),
        (os.path.join(REPO, "prompts"), "prompts"),
    ],
    excludes=["pytest", "_pytest", "numpy", "pandas", "IPython", "matplotlib"],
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

sample_out = os.path.join(DISTPATH, "PriceChangeExplainer", "sample_data")
shutil.rmtree(sample_out, ignore_errors=True)
for folder in ("exports", "company_files"):
    shutil.copytree(os.path.join(REPO, "sample_data", folder), os.path.join(sample_out, folder))
