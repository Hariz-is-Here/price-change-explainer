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

## Clean the data

The clean step reads every SAP export and company file, checks them and writes clean tables to `out\clean\`: one CSV per table, plus `data_quality.csv` (everything odd it found, with file, sheet and row) and `files_read.csv` (every file and how its lines were counted). The source folders are only read, never changed. `out\` is in `.gitignore` because it holds company data.

```powershell
.\.venv\Scripts\python.exe -m pce clean --exports "..\Capstone1\exports" --company "..\Capstone1\company_files"
```

The folders can also come from the `EXPORTS_DIR` and `COMPANY_FILES_DIR` environment variables.

On the real data the summary should say `214 of 214 match SAP`. That line means every SAP unit cost was worked out again from the files, so the readers understood the files the same way SAP did. If it drops, look at `unit_cost_check.csv` and `data_quality.csv`. The command returns 1 when there are errors, so a script can notice.

## Compare the products

```powershell
.\.venv\Scripts\python.exe -m pce compare --exports "..\Capstone1\exports" --company "..\Capstone1\company_files" --product 200001
```

Leave out `--product` to compare all of them. While building, only look at products that are not in `eval/holdout.txt`.

For each product it prints last year's material cost and this year's, which items went up or down and how much each one adds. For every supplier you get the price list rows with the remark as written, plus the file, sheet and row. Each change is split into supplier prices, exchange rates, quantities, other (new, removed or re-sourced items) and rounding. The item changes always add up exactly to the product change. The last line says so, and the command returns 1 if a product doesn't add up.

It also writes `out\compare\`: one JSON file per product (the AI step reads these), plus `products.csv`, `items.csv` and `evidence.csv`.

## Tests

The tests never call the AI service, so they cost nothing. They also never read the company's files. `tests/make_files.py` builds small made-up files in the same layouts.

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
| Reading the SAP downloads | `src/pce/readers/sap_reports.py` and `se16.py` |
| Reading the Excel files | `src/pce/readers/old_bom.py` and `price_lists.py` (column names they accept are at the top) |
| Dates, prices and SAP numbers | `src/pce/readers/common.py` |
| Matching supplier names to SAP vendors | `src/pce/matching.py` |
| How SAP's unit cost is worked out | `src/pce/costing.py` |
| Checks across files and the clean tables | `src/pce/clean.py` |
| Which files are refused (type, size, macros) | `src/pce/safety.py` |
| Comparing old and new, the split of each change, the evidence | `src/pce/compare.py` |
| The text report and the compare files | `src/pce/report.py` |
| The command line | `src/pce/cli.py` |
| Made-up files for the tests | `tests/make_files.py` |

More rows get added as the AI part is built.
