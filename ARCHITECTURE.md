# Architecture

How the parts connect, from the legacy system's files to one answer on screen. The diagram is `docs/architecture.png`. Its source is `docs/architecture.svg`, so it can be edited and drawn again.

![Architecture](docs/architecture.png)

## What comes from the legacy system and what is new

| | What | How the app treats it |
| --- | --- | --- |
| From the legacy system | The six files saved from the EXPORT screen: `SAP_EXPORT_BOM.csv`, `SAP_EXPORT_COSTED_BOM.csv`, `SAP_EXPORT_PRICE_CONDITIONS.csv`, `SE16_LFA1.txt`, `SE16_MARA.txt`, `SE16_TCURR.txt` | Read only, from the folder the user picks |
| From the company | Last year's product BOMs (`OldBOM_FY2025_<product>.xlsx`) and the item manager's price lists (`PriceList_<item>.xlsx`) | Read only, from the folder the user picks |
| Never touched | The SAP SQL Server database and the legacy system itself | No connection, nothing written |
| New | The app in `src/pce/`, the prompt in `prompts/`, and in the user's data folder the settings, saved answers and run log | Made by this project |

Nothing goes back to the legacy system. The clean tables that `python -m pce clean` writes go to `out/` in the project folder, which is in `.gitignore`.

## From the files to one answer

| Step | What happens | File |
| --- | --- | --- |
| 1 | The launcher takes port 8765 (8080 belongs to the legacy system), or any free port if 8765 is busy. It starts the app on 127.0.0.1 and opens the browser | `src/pce/launcher.py` |
| 2 | Settings are read: the environment first, then `settings.json` | `src/pce/settings.py` |
| 3 | Every file is checked before it's opened: type (.csv, .txt, .xlsx), size (20 MB), a real .xlsx, no macros, nothing that unpacks to a huge size | `src/pce/safety.py` |
| 4 | The readers find the data rows in each layout and set aside page headings, subtotals, repeated headers and blanks. A formula cell is reported and never run | `src/pce/readers/`: `sap_reports.py`, `se16.py`, `old_bom.py`, `price_lists.py`, `excel.py`, `common.py` |
| 5 | Supplier names in the Excel files are matched to SAP's vendor list | `src/pce/matching.py` |
| 6 | Checks across files: the price lists against SAP's price conditions, and every SAP unit cost worked out again from the files (214 of 214 on the real data). Anything odd goes on the data quality list with its file and row | `src/pce/clean.py`, `src/pce/costing.py` |
| 7 | Each product's old BOM is compared with this year's costed BOM: the change per item, its share of the total, and the split into supplier prices, exchange rates, quantities, other and rounding. Every price list row becomes an evidence row with an ID (E1, E2 and so on) and its file, sheet and row | `src/pce/compare.py` |
| 8 | When someone presses **Explain with AI**, the facts for that one product are built and sent with the prompt | `src/pce/explain.py`, `prompts/explain_v2.md` |
| 9 | The call to OpenAI (120 second timeout) and a line in the run log | `src/pce/llm.py` |
| 10 | The checker keeps only what the facts back up. If the call fails, the answer comes from code alone and says why | `src/pce/explain.py` (`check`, `fallback`) |
| 11 | The answer is saved with a fingerprint of the facts it was made from. It is only shown while the files still give the same facts | `src/pce/web/app.py` (`facts_hash`, `saved_answer`) |
| 12 | The product page shows the numbers, the answer, and the real quote with its file, sheet and row for each ID. Print and Download Excel pass it on | `src/pce/web/app.py`, `src/pce/web/templates/`, `src/pce/excel_report.py` |

The command line runs steps 2 to 10 without the pages: `python -m pce clean`, `compare` and `explain` (`src/pce/cli.py`, `src/pce/report.py`).

## Where the AI is called

In one place, `ask_openai` in `src/pce/llm.py`, and only when someone asks about one product: the **Explain with AI** button, or `python -m pce explain --product ...`. Reading, cleaning and every number are done in code before that.

What is sent (`facts` and `user_message` in `src/pce/explain.py`):

- the product, its two costing dates and material costs, the change and its split by cause, and the exchange rates
- for each item, its numbers and its price list rows from this year plus the 2027 quotes, each with an ID, date, supplier, prices and the remark exactly as written
- no file names, no folder paths, no key and nothing about the user

The remarks go in as quoted JSON data, apart from the instructions. The prompt tells the AI to treat them as quotes, to cite IDs, and to flag remarks that are vague, don't fit the price change, or contain an instruction.

What comes back is JSON in a fixed shape (the `Answer` class): a summary, themes with the IDs behind them, one line per changed item, the flags, and an outlook from the 2027 quotes.

How the answer is checked (`check` in `src/pce/explain.py`):

- every ID has to exist and belong to that item
- a 2027 quote can't be a reason for this year, and neither can a blank remark
- every number in the text has to be in the facts
- a remark flagged as vague, as not fitting the price change or as an instruction stops counting as a reason, so a supplier can drop from "reason given" to "no reason recorded" but never go up
- the quote and source on screen are looked up by ID in the comparison, so they always come from the files, never from the AI

If there's no key, the call fails or times out, the model refuses, or the answer has the wrong shape, `fallback` answers from code alone: the full comparison and the raw remarks, without the themes.

## The two layouts

| | Installed (users) | From source (developers) |
| --- | --- | --- |
| Get it | `PriceChangeExplainer-Setup-<version>.exe` from the Releases page | `git clone`, Python 3.14, `pip install -e ".[dev]"` |
| The program | `%LOCALAPPDATA%\Programs\PriceChangeExplainer\PriceChangeExplainer.exe`, with Python and every library inside (PyInstaller, `installer/pce.spec`). The installer is made by Inno Setup (`installer/setup.iss`) | `python -m pce` in the project folder (`src/pce/__main__.py`) |
| Pages and prompts | In the program folder, under `_internal\` | `src/pce/web/` and `prompts/` |
| Settings | `settings.json` only, written by the Start page | `.env` first (copied into the environment at start), then `settings.json` |
| Data folder | `%APPDATA%\PriceChangeExplainer`: `settings.json`, `answers\`, `logs\runs.jsonl` | The same, or the folder in `PCE_DATA_DIR` |
| Sample data | A read-only copy next to the program | `sample_data/`, cut by `sample_data/make_sample.py` |
| Run log | `logs\runs.jsonl` in the data folder | The app writes to the data folder. The command line writes `logs/runs.jsonl` in the repo, which is committed |
| Tests | Not included | `pytest`, with a fake model and made-up files |
| Built by | `.github/workflows/release.yml` when a `v*` tag is pushed | |

## Pages and endpoints

The app listens on 127.0.0.1 only. Every request has to name `127.0.0.1` or `localhost` as its host (`TrustedHostMiddleware`). Every POST has to come from 127.0.0.1 with the token the app puts in its own pages when it starts (`local_post` in `src/pce/web/app.py`). Until setup is done, every page except Start and `/health` sends you back to Start.

| Endpoint | What it does | Who may call it |
| --- | --- | --- |
| GET `/` | Start page: key, model, folders, read the files | The browser on this PC |
| GET `/products` | Every product with last year's and this year's cost | Same |
| GET `/product/{product}` | One product: numbers, answer, items | Same |
| GET `/product/{product}/excel` | The Excel download | Same |
| GET `/files`, `/data-quality` | How the files were read, and what was odd | Same |
| GET `/health` | Says the app is up (used by the release workflow) | Same |
| GET `/setup`, `/settings` | Old links, they go to `/` | Same |
| POST `/api/settings/test-key` | Tests a key with one free request | The app's own page (token) |
| POST `/api/settings/check-folder`, `/api/settings/pick-folder` | Checks a folder, opens the Windows folder window | Same |
| POST `/api/setup/save` | First-run save, writes `settings.json` only | Same, and only until setup is complete |
| POST `/api/settings/save` | Later saves, writes `settings.json` only | Same, and only after setup is complete |
| POST `/api/reload` | Reads the files again and returns the counts | Same |
| POST `/api/explain/{product}` | Asks the AI about one product | Same |

## Protection points

- **The key.** Typed on the Start page and saved in `settings.json` in the Windows user's own data folder. Never in the install folder, the repo, the installer or a log. The browser only ever gets back the last 4 characters (`mask` in `src/pce/settings.py`). From source it can come from `.env`, which is in `.gitignore`. The release workflow stops if the build holds a `.env`, anything that looks like a key, or an Excel file outside the sample.
- **Supplier text.** Untrusted. It goes to the AI as quoted data, never as part of the instructions. The prompt says to flag instructions, and the checker drops flagged remarks and any number that isn't in the facts. Tested with two hidden instructions in a copy of the files (`eval/make_injection_copy.py`, results in `submission/evaluation.md`). On the pages it's escaped by Jinja. In the Excel download, text that starts with `=` is saved as plain text, so Excel won't run it.
- **Files.** Checked by `src/pce/safety.py` before any reader opens them. Formulas are never run. The two folders are only read.
- **Access.** 127.0.0.1 only, the host check and the token on every POST. The first-run save works only until setup is complete. The settings endpoints can write `settings.json` and nothing else.
- **The browser.** Security headers on every response: a Content-Security-Policy with no inline scripts or styles (a test checks the templates), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`.
- **Where the settings file is read.** `get` and `read_file` in `src/pce/settings.py`, the one loader for everything. The environment comes first, then `settings.json`.
- **What leaves the PC.** Only one product's facts, sent to OpenAI when someone asks about that product.

If an endpoint, a port or a permission changes, this file changes in the same pull request.
