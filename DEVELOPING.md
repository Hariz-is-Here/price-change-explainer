# Developing

How to get the code running from source, run the tests and build the installer. Users don't need any of this, they use the installer from the Releases page.

## What you need

- Windows 10 or 11
- Python 3.14 (from python.org)
- Git
- Inno Setup 6, only if you build the installer

## Get it running

```powershell
git clone https://github.com/Hariz-is-Here/price-change-explainer.git
```

```powershell
cd price-change-explainer
```

```powershell
py -3.14 -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Copy the settings template and fill in your own values. Never share or commit `.env`.

```powershell
Copy-Item .env.example .env
```

Start the app. It opens in your browser at http://127.0.0.1:8765 (or another free port if that one is busy). Close the console window to stop it.

```powershell
.\.venv\Scripts\python.exe -m pce
```

## Tests

The tests never call the AI service, so they cost nothing.

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Build the installer

Two steps. PyInstaller puts Python and every library into one folder, then Inno Setup turns that folder into a single `Setup.exe`. Both run on Windows only.

1. Build the app folder (`dist\PriceChangeExplainer\`):

   ```powershell
   .\.venv\Scripts\pyinstaller.exe installer\pce.spec --noconfirm
   ```

2. Build the installer (`dist\PriceChangeExplainer-Setup-<version>.exe`), using `ISCC.exe` from the Inno Setup folder:

   ```powershell
   & "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" installer\setup.iss
   ```

To check a build without opening a browser, run `dist\PriceChangeExplainer\PriceChangeExplainer.exe --no-browser` and open http://127.0.0.1:8765/health.

The installer is never committed. It goes on the GitHub Release page.

## Working rules

- Work on a branch and merge through a pull request. Commit small.
- Never commit `.env`, a key, the installer or the company's files.
- Before pushing, both of these must print nothing:

  ```powershell
  git ls-files | Select-String -Pattern '(^|/)\.env$'
  ```

  ```powershell
  git grep -n -I -E "sk-[A-Za-z0-9_-]{20,}"
  ```

## Where things live

| To change | Edit |
| --- | --- |
| The version number | `src/pce/__init__.py` (also `installer/setup.iss`) |
| How the app starts, the port | `src/pce/launcher.py` |
| The web pages | `src/pce/web/` |
| The installer | `installer/pce.spec` and `installer/setup.iss` |
| Products kept unseen for evaluation | `eval/holdout.txt` |

More rows get added as the cleaning, comparison and AI parts are built.
