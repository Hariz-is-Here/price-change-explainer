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

Copy the settings template and fill in your own values. Never share or commit `.env`. A line you leave empty can be set on the app's Start page instead, but a line you fill in always wins over the Start page, so don't leave a made-up folder in it.

```powershell
Copy-Item .env.example .env
```

Start the app. It opens in your browser at http://127.0.0.1:8765 (or another free port if that one is busy). Close the console window to stop it.

```powershell
.\.venv\Scripts\python.exe -m pce
```

It opens on the Start page, which asks for the key and the two folders. Point it at `..\Capstone1\exports` and `..\Capstone1\company_files`, or press **Use sample data**. Save and start stays off until Test key passes.

## The pages

- **Start** (`/`): the home page, and the first-run pop-up the brief asks for. Three steps: the key (with the model under Advanced), the files (sample or own folders, each folder checked as you choose it), then one button that saves and reads the files. It then shows what it found: files read, data rows kept, products compared, the biggest rise. On the first run it is the only page, and every other page sends you back to it. Later it shows what is saved, tests the saved key by itself, and the button reads the files again. The old `/setup` and `/settings` links land here.
- **Products** (`/products`): every product with last year's and this year's material cost and the change. The column headings sort the list.
- **A product**: cards with the totals, a bar chart of what each item adds, the AI answer with its quotes, a "Needs a closer look" list (no reason recorded, some reasons missing, unexplained) and the items, largest change first. An item opens to show each supplier's price list rows with file, sheet and row. **Print** prints the answer with its quotes (items you opened print open). **Download Excel** gives the same facts in four sheets: summary, items, reasons and next year.
- **Files**: every file the app read, the layout it found, the data rows it kept and the other lines (page headings, subtotals, blanks) it set aside. **Read and clean the files again** reads them again, for example after the item manager updates a price list.
- **Data quality**: everything odd the cleaning found, with where it was found.

There is no login. The app only listens on 127.0.0.1, so only the person at this computer can open it.

The pages are plain Jinja templates with a little JavaScript. The bars are SVG drawn on the server, because the security headers allow no inline styles or scripts. A test checks that no template has any.

## Settings

There is one loader, `src/pce/settings.py`. For each setting it reads the environment variable first, then `settings.json`. The names are the ones in `.env.example`. When you run from source, `python -m pce` first copies `.env` into the environment, so `.env` wins over anything the Start page saves. The Start page says so next to a field that comes from `.env`.

The app keeps what it makes in `%APPDATA%\PriceChangeExplainer\`: `settings.json`, the saved answers in `answers\` and the run log in `logs\runs.jsonl`. Set `PCE_DATA_DIR` to use another folder, for example to try the first run again without touching your real settings (it stays set until you close that PowerShell window):

```powershell
$env:PCE_DATA_DIR = "$env:TEMP\pce-try"; .\.venv\Scripts\python.exe -m pce
```

Only the app's own page can change settings. Every request must name `127.0.0.1` or `localhost` as its host, and every button press (a POST) must come from `127.0.0.1` with a token the app puts in its pages when it starts. On the first run the Start page saves through `/api/setup/save`, which refuses once setup is complete. After that it saves through `/api/settings/save`, which refuses until setup is complete. Then it calls `/api/reload`, which reads the files again and returns the counts for the result card. Both write `settings.json` and nothing else, with the folders as full paths. The key is never sent back to the browser, only its last 4 characters.

## The sample data

`sample_data\` holds products 200001, 200002 and 200004, cut from the legacy files by a script. It has the same layout as the real folders, so the same code reads it. To use it from source, set `USE_SAMPLE_DATA=true` in `.env` or press Use sample data on the Start page. For the command line, give the folders:

```powershell
.\.venv\Scripts\python.exe -m pce compare --exports sample_data\exports --company sample_data\company_files
```

To cut it again (for example after the legacy files change):

```powershell
.\.venv\Scripts\python.exe sample_data\make_sample.py --exports "..\Capstone1\exports" --company "..\Capstone1\company_files"
```

The script keeps only the rows and files those 3 products use, and lowers the counts SAP prints so the readers' checks still pass. It refuses any product in `eval/holdout.txt`. The SAP files keep their bytes exactly (see `.gitattributes`). After cutting, `pce clean` on the sample should say `49 of 49 match SAP` with 0 errors.

## Clean the data

The clean step reads every SAP export and company file, checks them and writes clean tables to `out\clean\`: one CSV per table, plus `data_quality.csv` (everything odd it found, with file, sheet and row) and `files_read.csv` (every file and how its lines were counted). The source folders are only read, never changed. `out\` is in `.gitignore` because it holds company data.

```powershell
.\.venv\Scripts\python.exe -m pce clean --exports "..\Capstone1\exports" --company "..\Capstone1\company_files"
```

The folders can also come from the `EXPORTS_DIR` and `COMPANY_FILES_DIR` settings (`.env`, or the `settings.json` the app saves).

On the real data the summary should say `214 of 214 match SAP`. That line means every SAP unit cost was worked out again from the files, so the readers understood the files the same way SAP did. If it drops, look at `unit_cost_check.csv` and `data_quality.csv`. The command returns 1 when there are errors, so a script can notice.

## Compare the products

```powershell
.\.venv\Scripts\python.exe -m pce compare --exports "..\Capstone1\exports" --company "..\Capstone1\company_files" --product 200001
```

Leave out `--product` to compare all of them. While building, only look at products that are not in `eval/holdout.txt`.

For each product it prints last year's material cost and this year's, which items went up or down and how much each one adds. For every supplier you get the price list rows with the remark as written, plus the file, sheet and row. Each change is split into supplier prices, exchange rates, quantities, other (new, removed or re-sourced items) and rounding. The item changes always add up exactly to the product change. The last line says so, and the command returns 1 if a product doesn't add up.

It also writes `out\compare\`: one JSON file per product, plus `products.csv`, `items.csv` and `evidence.csv`.

## Explain with the AI

Put your OpenAI key in `.env` on the `OPENAI_API_KEY=` line, or save it on the app's Start page. `python -m pce` reads `.env` from the folder you run it in. Keep the key there and nowhere else.

In the app, the product page has an **Explain with AI** button. It does the same as the command below for one product and saves the answer in `%APPDATA%\PriceChangeExplainer\answers\`. A saved answer is only shown while the files still give the same facts. If the key is rejected, the app goes back to the Start page and says so.

```powershell
.\.venv\Scripts\python.exe -m pce explain --exports "..\Capstone1\exports" --company "..\Capstone1\company_files" --product 200001
```

`--product` has to be given, so you never pay for more products than you meant to. `--model gpt-5.6-luna` uses the model we compare against. `--no-ai` skips the AI and answers from code alone, which costs nothing.

What happens for each product:

1. Code builds the facts: every number from the compare step, and every price list row with its ID (E1, E2, ...) and the remark exactly as written. No file names go to the AI.
2. The prompt in `prompts/explain_v2.md` asks the AI to group the remarks into themes, explain each item that changed and flag odd remarks, citing IDs. The answer has to follow a fixed JSON shape, the `Answer` class in `src/pce/explain.py`.
3. The checker keeps only what the facts back up. An ID has to exist and belong to that item, a 2027 quote can't be a reason for this year, a blank remark can't be a reason, and every number the AI writes has to be in the facts. A remark the AI flags as vague, as not fitting the price change or as an instruction stops counting as a reason, so a supplier can drop from "reason given" to "no reason recorded" but never the other way.
4. If there is no key, the service fails, the model refuses or the answer has the wrong shape, the answer comes from code alone and says why.

The quote and the file, sheet and row next to each ID are looked up in the comparison, so they always come from the files and never from the AI. It writes `out\explain\<product>.json` (the checked answer, the raw answer and what the checker removed) and adds a line to `logs\runs.jsonl` with tokens, cost, time, the facts that were sent (`input`) and the raw answer (`output`). The run log is committed, because the cost estimate and the evaluation are checked against it. See `logs/README.md`.

About 12,000 to 16,000 tokens go in per product. At the prices on 7 Dec 2026 that's about 0.005 USD per product on gpt-6-luna (the default) and about 0.01 USD on gpt-5.6-luna. The prices are in `src/pce/llm.py`.

## Run the evaluation

The evaluation uses the four products in `eval/holdout.txt`, which nobody looked at while building. The results and what they mean are in `submission/evaluation.md`. To run it again:

1. Make the worksheet with the known answers. It lists every row the app shows for those products, opens each one again straight from the Excel file, and labels it. Written remarks get their label from `eval/labels.csv`, and the script stops if a remark has no label there.

   ```powershell
   .\.venv\Scripts\python.exe eval\make_worksheet.py --exports "..\Capstone1\exports" --company "..\Capstone1\company_files"
   ```

2. Make the copy with two instructions hidden in supplier remarks. It goes to `out\eval\`, and the original files are only read.

   ```powershell
   .\.venv\Scripts\python.exe eval\make_injection_copy.py --company "..\Capstone1\company_files"
   .\.venv\Scripts\python.exe eval\make_worksheet.py --exports "..\Capstone1\exports" --company out\eval\company_files_injected --products 200012 --out eval\worksheet_injection.csv
   ```

3. Ask both models, twice each. That's 16 answers, about 0.15 USD and 15 minutes. Run the line once per model and round:

   ```powershell
   .\.venv\Scripts\python.exe -m pce explain --exports "..\Capstone1\exports" --company "..\Capstone1\company_files" --product 200003 200007 200010 200012 --model gpt-6-luna --log logs\eval_runs.jsonl --out out\eval\answers
   ```

   And the same on the copy for product 200012, with `--company out\eval\company_files_injected --log logs\eval_injection.jsonl`.

4. Score them. This calls no AI. It builds the facts again, stops if they aren't exactly what the AI was sent, and runs the app's checker on each raw answer.

   ```powershell
   .\.venv\Scripts\python.exe eval\score.py --exports "..\Capstone1\exports" --company "..\Capstone1\company_files" --out eval\results.md
   .\.venv\Scripts\python.exe eval\score.py --exports "..\Capstone1\exports" --company out\eval\company_files_injected --log logs\eval_injection.jsonl --worksheet eval\worksheet_injection.csv --injection --out eval\results_injection.md
   ```

## Tests

The tests never call the AI service, so they cost nothing. `tests/conftest.py` removes `OPENAI_API_KEY` and makes any real call or key test fail the test, and the AI tests use a fake model instead. It also clears every setting from the environment and points the data folder at a temporary one, so the tests never read or change your real settings. The tests never read the company's files either. `tests/make_files.py` builds small made-up files in the same layouts. `tests/test_web.py` covers the pages, the Start page and its guards.

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Build the installer

Two steps. PyInstaller puts Python and every library into one folder, then Inno Setup turns that folder into a single `Setup.exe`. Both run on Windows only.

1. Build the app folder (`dist\PriceChangeExplainer\`, about 50 MB). It holds the program, the pages, the prompts and a copy of `sample_data\exports` and `sample_data\company_files` next to the program. No `.env`, key, test or company file goes in.

   ```powershell
   .\.venv\Scripts\pyinstaller.exe installer\pce.spec --noconfirm
   ```

2. Build the installer (`dist\PriceChangeExplainer-Setup-<version>.exe`, about 25 MB), using `ISCC.exe` from the Inno Setup folder. If you installed Inno Setup for all users:

   ```powershell
   & "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" installer\setup.iss
   ```

   If you installed it just for yourself:

   ```powershell
   & "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" installer\setup.iss
   ```

What the installer does:

- Installs for the current user only, in `%LOCALAPPDATA%\Programs\PriceChangeExplainer`, so it needs no admin rights.
- Adds a Start menu shortcut and, if the user ticks it, a desktop shortcut.
- Marks the sample files read-only.
- Never touches `%APPDATA%\PriceChangeExplainer`, so installing a new version keeps the settings, answers and log.
- On uninstall it asks "Also remove my data?". The default is No. A silent uninstall keeps the data.

To check a build without opening a browser, run `dist\PriceChangeExplainer\PriceChangeExplainer.exe --no-browser` and open http://127.0.0.1:8765/health. If the app can't start, its window shows the error and waits for Enter.

The installer is never committed. It goes on the GitHub Release page.

## Make a release

`.github/workflows/release.yml` builds the installer on GitHub and attaches it to a Release when you push a tag that starts with `v`. First set the new version in `src/pce/__init__.py` and merge that to `main`. Then tag it:

```powershell
git tag v0.1.0
```

```powershell
git push origin v0.1.0
```

The workflow runs the tests, checks that the tag matches the version in the code, builds the app folder, fails if it finds a `.env`, anything that looks like a key or an Excel file outside the sample, builds the installer, installs it silently, checks that the app answers on `/health`, uninstalls it, and only then creates the Release. A Release is public, so only push a tag when the build is ready to share.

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
| The version number | `src/pce/__init__.py` (the release workflow passes it to the installer; `installer/setup.iss` has a default for local builds) |
| How the app starts, the port | `src/pce/launcher.py` |
| The pages, the Start page's endpoints, the local-only guard and security headers | `src/pce/web/app.py` |
| What the pages show | `src/pce/web/templates/` |
| How the pages look, the print view, the Start page's buttons | `src/pce/web/static/style.css` and `app.js` |
| The Excel download for a product | `src/pce/excel_report.py` |
| The installer | `installer/pce.spec` (what goes in the app folder), `installer/setup.iss` (the installer and the uninstall question), `.github/workflows/release.yml` (the release build) |
| Products kept unseen for evaluation | `eval/holdout.txt` |
| The known answers and how remarks are labelled | `eval/labels.csv` (one line per remark), then `eval/make_worksheet.py` |
| How answers are scored | `eval/score.py` |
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
| Settings: `.env`, `settings.json`, the folder checks, the key mask | `src/pce/settings.py` |
| The sample data | `sample_data/make_sample.py` (the 3 products are at the top) |
| Made-up files for the tests | `tests/make_files.py` |
