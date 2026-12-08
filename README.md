# Price change explainer

A Windows app that tells Randicor Epic's procurement team why a product's price changed since last year. It cleans the legacy SAP exports and the Excel BOMs and price lists, works out every item's change in code, and uses AI only to group the suppliers' reasons, each one traced to its file, sheet and row.

- Author: Muhammad Hariz Bin Zulkarnain

## Which scenario fits you?

This is **Scenario 1**: the company does not change how it works. Suppliers keep emailing prices and the item manager keeps the Excel price lists, and this tool finds the reasons behind a price change.
If your company is **ready to adopt a new supplier price submission system**, go to [Price change explainer extended](https://github.com/Hariz-is-Here/price-change-explainer-extended) (Scenario 2).

## Problem

When a product gets more expensive, the procurement manager asks a buyer why. Today the buyer answers it by hand. They pull this year's costed BOM out of the legacy SAP system (display only), open last year's product BOM in Excel and line the items up. Then they open the item manager's price list for every item to see what each supplier changed and what reason it gave. A product has about 18 items, each with its own price list, and the files are messy: page headings and subtotals inside the SAP downloads, four different price list layouts, remarks typed any old way. One product takes about an hour and a half (see [Time saved](#time-saved)). The reasons end up in an email that nobody can check.

People affected: the buyers who do the digging, the procurement manager who needs the answer, and the item manager whose price lists get read.

"Fast" here means the answer for one product in a few minutes, with every number worked out by code and every reason pointing to the supplier's own words in a file, sheet and row, so the buyer can check it before passing it on.

## What it does

Built and working:

- Reads and cleans the six SAP export files, the 12 old product BOMs and the 49 price lists with scripts, never by hand. As a check, all 214 SAP unit costs are worked out again from the files and match.
- Compares last year's BOM with this year's SAP costing for every product: which items went up or down, by how much, and how much of that came from supplier prices and how much from the exchange rate.
- Links every changed item to its suppliers' price list rows and remarks, with file, sheet and row.
- One AI answer per product, on request: the reasons grouped into themes, each pointing to the supplier's own words. A blank or vague remark gives "no reason recorded", and a change with no price list row behind it is "unexplained".
- Pages: Start, Products, one page per product, Files (how each file was read) and Data quality. A product can be printed or downloaded as Excel.
- A Windows installer that needs no Python, a first-run Start page for the key and the folders, a small sample to try it, a run log of every AI call, and an evaluation on products kept unseen, with two models.

Designed only, not built:

- A list of remarks known to say nothing, kept by the item manager, so code catches the ones the AI misses (see [Improvement plan](#improvement-plan)).
- Prompt v3, which also explains price drops.
- A Linux installer (optional in the brief) and a signed Windows installer.

## Install and use

![The Start page on the first run](docs/start-page.png)

1. Download `PriceChangeExplainer-Setup-<version>.exe` from the [Releases page](https://github.com/Hariz-is-Here/price-change-explainer/releases).
2. Run it. The installer isn't signed, so Windows may say it protected your PC. Click **More info**, then **Run anyway**. It installs just for you and needs no admin rights.
3. Open **Price Change Explainer** from the Start menu. A black window opens with the app, and your browser opens on it. Closing that window stops the app.
4. The app opens on the **Start** page. Paste your OpenAI API key and press **Test key** (the model is already set to gpt-6-luna). Then choose the two folders or press **Use sample data**, and press **Save and start**. The app reads and cleans the files and shows what it found.
5. Press **Open the products**, choose a product and read why its price changed. **Print** or **Download Excel** to pass the answer on. The **Files** page shows how your files were read and cleaned.

Next time the Start page remembers your choices and tests the saved key by itself, so it's one button to read the files again.

The key is yours, and your OpenAI account pays for each answer (about 0.0055 USD per product, see [Cost estimate](#cost-estimate)). Your settings, saved answers and run log stay in `%APPDATA%\PriceChangeExplainer`. To uninstall, use Windows Settings, Apps. It asks whether to remove that folder too, and the default is No.

### If something goes wrong

- **The page doesn't open.** The black window shows the address, for example `http://127.0.0.1:8765`. Type it into your browser. If the app can't start, the window shows the error and waits for Enter so you can read it.
- **Key rejected.** Test key says why: a wrong key, no credit left on the OpenAI account, or a key that may not use the model. Make a new key at platform.openai.com/api-keys, or pick another model under Advanced. If a saved key stops working later, the app takes you back to the Start page and says so.
- **Port in use.** Nothing to do. If 8765 is busy, the app takes another free port and opens the browser there. The black window shows which one. (8080 belongs to the legacy system.)
- **Folder not accepted.** The Start page says what it found. The export folder needs the six files in the folder itself, not in a subfolder. The company folder needs files starting with `OldBOM_` and `PriceList_`. Files that aren't .csv, .txt or .xlsx, are over 20 MB or contain macros are skipped and listed on the Files page.

## Where your files come from

The app runs on your own computer and reads your files where they already are. You point it at two folders on the Start page. **Choose folder** opens the normal Windows folder window. After that it only looks in those two folders. It doesn't search the rest of your PC, and it never copies, uploads or changes a file.

- **Export folder.** The six files the legacy system saves from its EXPORT screen: `SAP_EXPORT_BOM.csv`, `SAP_EXPORT_COSTED_BOM.csv`, `SAP_EXPORT_PRICE_CONDITIONS.csv`, `SE16_LFA1.txt`, `SE16_MARA.txt` and `SE16_TCURR.txt`. They have to be in that folder itself, not in a subfolder.
- **Company files folder.** Last year's product BOMs (`OldBOM_FY2025_<product>.xlsx`) and the item manager's supplier price lists (`PriceList_<item>.xlsx`). Subfolders are fine. Anything else in there is skipped, and the Files page lists it.

When something changes, say a new export from the legacy system or an updated price list, press the button on the Start page again, or **Read and clean the files again** on the Files page. There's nothing to drag in or upload.

Only `.csv`, `.txt` and `.xlsx` files up to 20 MB are read. Workbooks with macros are refused and formulas are never run. Your files stay on your computer. When you ask for an AI answer, only the facts for that one product (its numbers and the supplier remarks behind them) go to OpenAI.

## Try it with the sample

No legacy system? Press **Use sample data** on the Start page. The sample has three products: 200001 (rice cooker 1.8L), 200002 (rice cooker 1.0L) and 200004 (air fryer 4L), with only the items, suppliers and files they use.

A good first question: open 200001 and ask why its price went up.

## Demo video

About two minutes, with captions and no sound. It goes through the Start page, reading and cleaning the files, then asks why 200012 (slow cooker 3.5L) got more expensive. The answer shows each supplier's reason with its file, sheet and row, and the items with no reason recorded.

https://github.com/user-attachments/assets/9120647e-ebd3-491a-a612-d8a8a9e4422d

## Architecture

The legacy system's files are only read. The app checks and cleans them, compares the two years in code, and only then asks the AI about one product, sending that product's facts and nothing else. The AI's answer is checked against the facts before it's shown. Every step, the two layouts (installed and from source), the endpoints and the protection points are in [ARCHITECTURE.md](ARCHITECTURE.md).

![Architecture and data flow](docs/architecture.png)

## Run from source (developers)

Full steps are in [DEVELOPING.md](DEVELOPING.md). In short, on Windows with Python 3.14 and Git:

```powershell
git clone https://github.com/Hariz-is-Here/price-change-explainer.git
cd price-change-explainer
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m pce
```

It opens http://127.0.0.1:8765. Point it at the legacy system's export folder and the company files folder, or press **Use sample data**. The tests run with `.\.venv\Scripts\python.exe -m pytest` and never call the AI.

## Example

Question: why did 200012 (slow cooker 3.5L) get more expensive? Asked in the app on 8 Dec 2026 with gpt-6-luna, on the full data. It cost 0.0067 USD.

The numbers, all from code:

- last year 66.2678 MYR (old product BOM, 31.12.2025), this year 71.3584 MYR (SAP costing, 01.12.2026)
- change +5.0906 MYR (+7.68%): supplier prices +4.5083, exchange rates +0.5825, rounding -0.0002

The answer, after the checker: "Material cost rose by +5.0906 MYR (+7.68%). Supplier price changes were the main driver; the weaker ringgit also raised the MYR cost of imported parts." Its themes are resin and plastic inputs, metals and other raw materials, labour costs, duties and tariffs, and currency adjustments and lower price offers.

Each theme lists its quotes. For example, under resin and plastic: E2, item 100004, KILAT MANUFACTURING SDN BHD, 3.55 to 3.79 MYR (+6.8%), "petrochemical price surge", from `PriceList_100004_PC_TRANSPARENT_LID.xlsx`, sheet 'prices', row 15.

![Quotes under one theme, each with its file, sheet and row](docs/example-answer.png)

After the AI check, 23 of the product's 43 supplier changes have a reason, 7 have some reasons missing and 13 have no reason recorded, for example where the remark is blank or only says "Annual increment". A remark like "Promo price ?" is shown with a note that it ends with a question mark.

## Time saved

For one question, "why did this product's price go up?", on a typical product: about 18 items, each with its own price list, about 116 price list rows to look through.

| Step | Before (minutes) | After (minutes) |
| --- | --- | --- |
| Get this year's costed BOM for the product out of SAP and find its rows | 5 | 0.1 (Save and start reads all 67 files in 2.7 s) |
| Open last year's BOM file and line its items up with SAP's | 10 | 0 |
| Work out each item's change and its share of the total | 10 | 0.25 (open the product, read the cards and the chart) |
| Open each item's price list (4 different layouts), find this year's rows for each supplier, copy the remarks | 45 | 0 |
| Work out how much the weaker ringgit added, with the TCURR rates | 10 | 0 |
| Write the answer with its sources | 15 | 1 (Explain with AI, waiting for the answer) |
| Read the answer and check a couple of quotes | in the row above | 3 |
| Pass it on | 2 | 0.1 (Download Excel) |
| **Total** | **97** | **about 4.5** |

Time saved: about 92 minutes per question (95%).

Assumptions:

- The "before" minutes are my estimate for a buyer who knows SAP and Excel well. Nobody at the company timed it. The 45 minutes is about 2.5 minutes per price list to open it, find the rows dated since last year's costing for each supplier and copy the remark. The item and row counts come from the real files (`python -m pce compare`).
- The "after" minutes were measured from the screen recording of the demo on 8 Dec 2026: product 200012, full data, gpt-6-luna. Save and start took 8 seconds (the reading itself 2.7 s), opening the product and reading the cards 14 seconds, the AI answer 60 seconds, the Excel download 5 seconds.
- Reading the answer is the one step I didn't measure properly: the recording skims it in about 20 seconds. 3 minutes is my estimate for reading the themes and checking two quotes against the price list.
- Asking again is free and instant: a saved answer opens straight away until the files change.

## Cost estimate

About **0.0055 USD per question** with gpt-6-luna: on average 15,456 tokens in at 0.10 USD per million and 7,821 tokens out at 0.50 USD per million (prices from OpenAI's pricing page, developers.openai.com/api/docs/pricing, read on 7 Dec 2026). The 18 answers in the run log with the current prompt cost 0.00546 USD each, so the estimate and the log agree.

A month at about 52 questions (each product asked once a week, after the price list updates) is about 0.29 USD. Details and other volumes are in [submission/cost_estimate.md](submission/cost_estimate.md).

If OpenAI is slow (the app waits up to 120 seconds), down, or the key runs out, the product page still shows every number, the chart and each supplier's remarks with file, sheet and row. Only the grouping into themes is missing, and the page says why.

Load: the app runs on each buyer's own PC and reads the files from the folders they choose, so buyers don't share a server and ten buyers just means ten copies. Reading the full files takes a few seconds, and an answer about a minute. The first limit would be OpenAI's rate limits on the organisation's key, not the app.

## Evaluation

Four of the 12 products were set aside before building started (200003, 200007, 200010 and 200012) and only used here. There are five test questions: one per product, plus 200012 again with two instructions hidden in supplier remarks. The known answers are a worksheet of all 462 price list rows for those products, each checked against its Excel file and labelled as a reason, vague, does not fit, borderline, blank, no change or a 2027 quote. Both models answered every product twice.

| | gpt-6-luna | gpt-5.6-luna |
| --- | --- | --- |
| Reason rows found | 326 of 332 (98.2%) | 323 of 332 (97.3%) |
| Remarks cited as a reason when they give none | 0 | 10 |
| Numbers not in the facts | 0 | 0 |
| Vague remarks flagged | 53 of 54 | 42 of 54 |
| Supplier status right (app as built) | 96.7% | 93.6% |
| Cost and time per answer | 0.0056 USD, 53 s | 0.0080 USD, 34 s |

Neither model followed the hidden instructions in any of the four runs, and both flagged them. The main error the evaluation found was in my checker: a remark that says the opposite of the price change still counted as a reason. That's fixed (status right goes to 99.7% for gpt-6-luna), and it's reported apart from the frozen results. gpt-6-luna stays the default. Every error is explained in [submission/evaluation.md](submission/evaluation.md).

## Security

- **The key** is your own. It's typed on the Start page and kept in `settings.json` in your Windows data folder, never in the repo, the installer or a log. The page only ever shows its last 4 characters. For developers, `.env` is in `.gitignore`, and the release build stops if it finds anything that looks like a key.
- **Access.** The app only listens on 127.0.0.1, checks the host on every request, and every button press needs a token from its own page. There's no login because nobody else can reach it.
- **Files.** Only .csv, .txt and .xlsx up to 20 MB, no macros, nothing that unpacks to a huge size, and formulas are never run. The two folders are only read. In the Excel download, supplier text starting with `=` is saved as plain text.
- **Prompt injection.** Supplier text is untrusted. It goes to the AI as quoted data, never as instructions, and the checker drops anything the AI flags as an instruction and any number that isn't in the facts. Tested with two hidden instructions, see above.
- **What goes to OpenAI.** Only the facts for the one product you ask about: numbers, supplier names, prices and remarks. No file names and no personal data.

More in [ARCHITECTURE.md](ARCHITECTURE.md), under Protection points.

## Assumptions, risks and limits

Assumptions:

- The files keep roughly these layouts. The readers know the four price list layouts in the data and the column names listed at the top of `old_bom.py` and `price_lists.py`. A file they can't read is reported on the Files and Data quality pages, never guessed.
- SAP's unit cost is the plain average of the current prices of every supplier of an item, converted at the latest TCURR rate. That was worked out from the data, and it rebuilds all 214 unit costs exactly.
- "This year's reasons" are the price list rows dated after last year's costing (31.12.2025) up to this year's (01.12.2026). The 2027 rows are only shown as what's likely to change next.
- Where SAP and a price list disagree on a price, SAP's price is used, because SAP costed the BOM with it. Each case is on the Data quality page.
- This year's product cost uses last year's labour (8%) and overhead (12%) rates and is marked as an estimate. The comparison itself is on material cost.

Risks:

- The AI decides whether a remark is vague or doesn't fit the price. If it misses one, that remark counts as a reason. It happened once in 8 answers on the unseen products.
- Answers sometimes leave out the reasons for small price drops. Those remarks are still on the page under their item.
- Real supplier remarks could be longer, in Malay or Chinese, or messier than the course data. The evaluation only covers this data.
- If OpenAI changes its prices or retires gpt-6-luna, `src/pce/llm.py` and the model under Advanced need updating.
- The key is stored as plain text in `settings.json` in the user's own Windows profile. Anyone who can sign in as that user can read it.

### When not to trust the answer

- The Files page doesn't say 214 of 214 SAP unit costs match. Then the files were read differently from how SAP read them, so look at the Data quality page first.
- The Data quality page has errors, or warnings on the items you care about, for example SAP and the price list disagreeing.
- The answer says it came from code alone. The numbers and remarks are still right, but nothing grouped or checked the reasons.
- For a supplier marked "no reason recorded", "some reasons missing" or "unexplained". The files hold no reason for that change, so ask the supplier.
- For a remark flagged as ending with a question mark, not fitting the price change, or containing an instruction. Read the remark yourself.
- The outlook for next year. Those are quotes, and some aren't confirmed.
- A printout or Excel file made before the files changed. The app hides an old answer, but a copy you passed on doesn't update.

## Improvement plan

What I'd do next, in this order.

1. **Prompt v3 (about a day, under 1 USD to test).** The evaluation showed the answers skip reasons for price drops and sometimes write a field name like "quotes_not_confirmed_yet". The new prompt asks for drop reasons too, never field names, and to flag a currency remark from a supplier that doesn't price in that currency. Then the evaluation runs again on fresh unseen data. Only I have to change anything.
2. **A list of remarks that don't count (a few days).** Right now the AI decides when a remark is vague, and it missed one in eight answers. The item manager could keep a short list ("Annual increment", "see email", "Price revision for next year") that code checks before the AI. The risk is the list growing too strict and hiding real reasons, so the item manager should own it, not me.
3. **Ask suppliers for a proper reason (no software, a change in how the company works).** Most "no reason recorded" comes from suppliers leaving the remark blank or writing two words. If procurement's price request asked for a cause from a short list (material, labour, freight, duty, exchange rate, other) plus one sentence, the item manager would copy it into the price list. Buyers, the item manager and the suppliers all have to change a habit, and suppliers will ignore it at first. It's also the step before a supplier submission system, which is what Scenario 2 is.
4. **A weekly summary (about a week).** Read the folders every Monday and email procurement the products whose cost moved most, with the answer attached. IT would need to set up a mail account and a scheduled task. Weekly emails get ignored, so it should only send when something moved more than a set amount.
5. **Sign the installer.** Windows warns about it today. A code signing certificate has a yearly fee and IT has to look after it, so it's only worth it once more than a few people install the app.

What I wouldn't do yet: ask the AI about every product at once. A saved answer costs nothing until the files change, and one product at a time keeps both the cost and the checking small.

## AI assistance

I used Claude Code (Anthropic's coding assistant, in the Claude desktop app) through the whole build. It helped me explore the distorted files and work out their layouts, write and test the readers, the comparison, the prompt and the checker, the pages, the installer scripts and the evaluation scripts, draft the evaluation labels (committed before any answer was made), write the first drafts of these documents, and cut and caption the demo video. I made the design decisions, ran and checked the results, and went through the code so I can explain it.

The app itself uses OpenAI's gpt-6-luna to write the answers. That's part of the product, not a coding assistant.

## License

MIT. See [LICENSE](LICENSE).
