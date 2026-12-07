# Developing

How to get the code running from source, run the tests and build the installer. Users don't need any of this, they use the installer from the Releases page.

## What you need

- Windows 10 or 11
- Python 3.14 (from python.org)
- Git
- An OpenAI API key, only for the explain step (from https://platform.openai.com/api-keys)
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

It also writes `out\compare\`: one JSON file per product, plus `products.csv`, `items.csv` and `evidence.csv`.

## Explain with the AI

Put your OpenAI key in `.env` on the `OPENAI_API_KEY=` line. `python -m pce` reads `.env` from the folder you run it in. Keep the key there and nowhere else.

```powershell
.\.venv\Scripts\python.exe -m pce explain --exports "..\Capstone1\exports" --company "..\Capstone1\company_files" --product 200001
```

`--product` has to be given, so you never pay for more products than you meant to. `--model gpt-6.2-sol` uses the stronger and more expensive model we compare against. `--no-ai` skips the AI and answers from code alone, which costs nothing.

What happens for each product:

1. Code builds the facts: every number from the compare step, and every price list row with its ID (E1, E2, ...) and the remark exactly as written. No file names go to the AI.
2. The prompt in `prompts/explain_v2.md` asks the AI to group the remarks into themes, explain each item that changed and flag odd remarks, citing IDs. The answer has to follow a fixed JSON shape, the `Answer` class in `src/pce/explain.py`.
3. The checker keeps only what the facts back up. An ID has to exist and belong to that item, a 2027 quote can't be a reason for this year, a blank remark can't be a reason, and every number the AI writes has to be in the facts. A remark the AI flags as vague or as an instruction stops counting as a reason, so a supplier can drop from "reason given" to "no reason recorded" but never the other way.
4. If there is no key, the service fails, the model refuses or the answer has the wrong shape, the answer comes from code alone and says why.

The quote and the file, sheet and row next to each ID are looked up in the comparison, so they always come from the files and never from the AI. It writes `out\explain\<product>.json` (the checked answer, the raw answer and what the checker removed) and adds a line to `logs\runs.jsonl` with tokens and cost.

About 12,000 to 16,000 tokens go in per product. At the prices on 7 Dec 2026 that's well under 0.01 USD per product on gpt-6-luna (the default) and about 0.08 USD on gpt-6.2-sol. The prices are in `src/pce/llm.py`.

## Tests

The tests never call the AI service, so they cost nothing. `tests/conftest.py` removes `OPENAI_API_KEY` and makes any real call fail the test, and the AI tests use a fake model instead. The tests also never read the company's files. `tests/make_files.py` builds small made-up files in the same layouts.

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
| What the AI gets, the answer shape, the checker, the answer without AI | `src/pce/explain.py` |
| The prompt | `prompts/explain_v2.md` (a new version is a new file, plus `PROMPT_VERSION` in `explain.py`; old versions stay so the run log still makes sense) |
| The call to OpenAI, the models, their prices, the run log | `src/pce/llm.py` |
| Reading `.env` | `src/pce/settings.py` |
| Made-up files for the tests | `tests/make_files.py` |
