# Build plan

Written on 7 Dec 2026, before building. Kept here so the plan doesn't get lost in chat. It will drift a little as things get built.

## What the data showed before planning

- The old product BOMs and the SAP export list the same items, quantities and suppliers for all 12 products. So in this data every change comes from a supplier price change or an exchange rate change. The code still handles added or removed items and supplier changes, because the marking data may be different.
- SAP's unit cost is the simple average of every supplier's current price, converted at the latest TCURR rate. The price conditions export rounds prices to 2 decimals, so the exact prices come from the price lists.
- The ringgit got weaker between the two costings (USD 4.20 to 4.28, EUR 4.95 to 5.02, CNY 0.595 to 0.600). Overseas parts cost more in MYR even when the supplier kept its price. No supplier remark explains that, so the code works it out from TCURR.

## Found while building Phase 1

- All 214 SAP unit costs can be worked out again from the files. That's the check that the readers are right.
- SAP and the price lists don't always agree. In 2 places SAP has a price change on the same date as the price list but with another price (looks like swapped digits). In 5 places the price list has a 2026 change that SAP never got, and SAP kept the older price until a later change. Where they disagree, SAP costed the BOM with its own price, so the costing uses SAP's price there and the data quality report lists every case.
- 5 supplier names in the Excel files are not in SAP's vendor list at all. They are reported, never guessed.

## Found while building Phase 2

Counts are for the 8 products we build on, not the holdout ones.

- The item changes add up exactly to the product change for all of them. The rounding part is never more than 0.0007 MYR.
- Most of each increase is supplier prices, but the weaker ringgit adds between 0.35 and 0.70 MYR per product on its own.
- 46 supplier price changes have only blank remarks, and 31 more have a blank on some of their rows. Those have to come out as "no reason recorded", never a guess.
- Some remarks don't fit the number. Item 100009 has "supplier said cost up" on a row where the price went down. Code can't judge text like that, so the AI has to, and its answer gets checked against the rows.
- Labour and overhead in the old BOMs are exactly 8% and 12% of material cost. The report uses the same rates for an estimated product cost this year, and says it's an estimate.

## Found while building Phase 3

- The AI provider is OpenAI, not Claude as first planned, because the key comes from an organisation's OpenAI account. The main model is gpt-6-luna, which is cheap enough to run on every product. Prices were checked on OpenAI's pricing page on 7 Dec 2026.
- The facts for one dev product are 38,000 to 52,000 characters, so roughly 12,000 to 16,000 tokens go in per answer.
- The checker can catch IDs that don't exist or belong to another item, a 2027 quote used as a reason, a blank remark used as a reason, and numbers that aren't in the facts. It can't tell whether the AI's words really match the remark it cites. The evaluation checks that by hand.
- Some dev remarks need reading, not code. A EUR supplier writes "usd stronger, price adjusted", one row says "No change ?", and 100009 has "supplier said cost up" on a price decrease. The prompt asks the AI to flag remarks like these.
- The organisation's key can only use gpt-6-luna, gpt-5.6-luna and gpt-4.1-mini. So gpt-6.2-sol (the first pick to compare against) is out. The evaluation compares gpt-6-luna with gpt-5.6-luna, the generation before it, which costs twice as much per input token and 2.4 times per output token.

First real runs on the 8 dev products, gpt-6-luna, 7 Dec:

- Prompt v1: all 8 answered by the AI, 0.041 USD in total, about 40 seconds each. The checker removed or replaced 139 things. No made-up numbers at all. Most of it was the AI writing the item name after the item number, where only the number was asked for (so every item of two products fell back to the code's text), citing rows with a blank remark, and citing remarks it had itself flagged as vague.
- Prompt v2 asks for the bare item number and says not to cite blank or flagged remarks, or anything but 2027 rows in the outlook. The checker now also reads "100010 ALUMINIUM DIECAST BASE" as item 100010. Same 8 products: 0 things removed, 0.043 USD.
- The AI's "vague" flags look right when read through: "price up", "Price revision for next year", "Annual price review", "Cost up across the board", "see email". They lowered 60 of the 374 supplier statuses, for example 35 went from "reason given" to "no reason recorded". That follows the brief, but it rests on the model's judgement, so the evaluation has to check these flags by hand and see if two runs agree.

## Found while building Phase 4

- Reading the full folders takes about 8 seconds, the sample about 2. The app reads them once and keeps them in memory until the folders change or the user presses Read and clean the files again.
- Test key looks up the model with the key (a free request). That checks the key and that it may use the chosen model in one go, without paying for an answer.
- The brief says `.env` (environment variables) comes before `settings.json`. So when run from source, a key saved in the pop-up isn't used if `.env` has one. The pop-up says so next to that field.
- The sample's SAP files lost their Windows line endings in git at first, because of `* text=auto eol=lf`. `.gitattributes` now keeps them byte for byte, so the sample stays a true cut of the SAP output.
- A saved answer is tied to a fingerprint of the facts the AI saw. If the files change, the page hides the old answer and asks again, so an answer is never shown next to numbers it wasn't made from.
- First run in the app on 200001 (sample, gpt-6-luna): 0.0052 USD, about a minute, every quote shown with its file, sheet and row.

Fixed after reading the brief again (7 Dec):

- The brief wants the run log committed with input, output, tokens and time. The log first held only IDs and numbers and stayed out of git. Now each line also has the facts sent and the raw answer, and `logs/runs.jsonl` is committed. The data is the course's made-up data, with no personal details.
- `.env.example` had made-up folder paths. Copied as it was, those paths won over the pop-up and the app never got past setup. Its values are now empty, with examples in comments, which is also what the checklist asks for.
- The brief says the setup endpoint works only until the first run is complete. The first-run save and the Settings save are now two endpoints, each refusing at the wrong time.

## Found while building Phase 5

- The PyInstaller folder is about 50 MB and the installer about 25 MB. PyInstaller 6 puts libraries in `_internal\`, so the pages and prompts go there as data, and the spec copies the sample next to the program, where `settings.sample_dir()` looks.
- The built app was run with Python taken off the PATH and only Windows folders left: the pop-up, a wrong key (rejected by Test key), the right key, the sample and one real answer for 200002 (0.0054 USD) all worked. It only wrote to its data folder.
- A silent install and uninstall on this PC: the program folder, the read-only sample and the Start menu shortcuts were all removed, and the data folder was kept, because the uninstall question defaults to No.
- Inno Setup was already installed per user here, in `%LOCALAPPDATA%\Programs`, not in Program Files. The release workflow installs it on the GitHub runner with Chocolatey.
- Still to do by hand: the clean machine test (a PC or VM with no Python), and seeing the uninstall question once with the normal, non-silent uninstaller.

## UI rework (7 Dec, after running the app)

- Running the app as a user showed the product page was one long report: about 18,000 pixels tall for 200001, with every supplier row open. It's now cards, a bar chart of what each item adds, the answer, a "Needs a closer look" list and folded items. Same page is about 3,400 pixels.
- The demo has to show the cleaning running, and in the app it happened silently. The new Files page shows each file, the layout found, the data rows kept and the lines set aside, and it can read the files again.
- Procurement needs to pass the answer on, so a product can be printed or downloaded as Excel. Supplier text that starts with = would become a formula in Excel, so those cells are saved as plain text, and a test checks it.
- The printout of 200001 with every item open was 32 pages. It now prints the answer and its quotes and leaves items folded unless opened: 11 pages.
- The security headers block inline styles, so the bars are SVG with their sizes as attributes, worked out on the server.
- The prompt, the checker and the numbers did not change, so the evaluation freeze (b73f1a7) still holds for everything the evaluation measures.
- The setup page still looked like a developer form: file paths everywhere, an amber warning about environment variables, and Save stayed off on Settings until you tested a key that was already saved. Now the data is two clear choices (sample or own files), the paths sit under "Where are my settings kept?", the .env notes are small and only show when running from source, and a saved key is tested by itself when the page opens.
- I thought about letting people in without a key, so a teacher without one could still look around. SUBMISSION.md 3.3 says the key is required and Save and start stays off until the test passes, so the key stays required.

## Start page (8 Dec)

- Opening the app on the product list felt like landing in the middle. The first thing you do is give the key and the files, so that is now the home page: three steps (key, files, read and compare), and the product list moved to `/products`.
- The button saves and then reads the files on the spot, with two ticks for the two phases and a card with what it found. Before, saving just sent you to the products and the reading happened out of sight while the page loaded.
- The brief wants the model pre-filled under Advanced, so it stays there, but its name now shows on the Advanced line, so you can see gpt-6-luna without opening it.
- New look: a dark header, a hero with a small drawing, step cards with a line that turns green as each step is done. Still no inline styles or scripts, so the security headers didn't change.
- Checked against the brief: Scenario 1 asks for no number of pages and no login. Only Scenario 2 has sign-in.

## Found while evaluating (8 Dec)

- All 20 answers on the unseen products came back from the AI, none from the fallback. gpt-6-luna cited no blank, vague or contradicting remark as a reason, and wrote no number that isn't in the facts.
- Both models flagged every remark that says the opposite of the price ("increase" on a price that fell), but the app still counted it as a reason, because only vague and injected remarks stopped counting. That was 10 of gpt-6-luna's 11 wrong statuses. Fixed after the evaluation, and reported apart from the frozen results.
- The checker relies on the AI to flag vague remarks. gpt-5.6-luna doesn't flag "Annual increment" or "Price revision for next year", so those went through as reasons. That's the main reason gpt-6-luna stays the default, on top of being cheaper.
- The reasons both models leave out are reasons for price drops. Something for a prompt v3.
- Both injected instructions were flagged in all four runs and nothing followed them.

## Rules for the design

1. Code does every number. The AI only groups the reasons into themes and writes the words.
2. The AI gets each remark with an ID and its file, sheet and row. It answers with IDs, and the code puts the real quote and source on screen. A quote on screen is always the text from the file.
3. A checker drops any ID that doesn't exist or belongs to another item. An item with nothing left says "no reason recorded" (blank remark) or "unexplained" (no 2026 row).
4. Supplier text is untrusted data. It is marked as such in the prompt and tested with an injected remark in a copy of a price list, made by a script.
5. Without the AI (no key, timeout, error) the user still gets the full comparison and the raw remarks.

## Phases

| Phase | Target | What | Done when |
| --- | --- | --- | --- |
| 0 Setup | Mon 7 Dec | Repo, skeleton, tests, test installer, holdout list | Pushed, and a small installer installs and opens a page |
| 1 Cleaning | Tue 8 Dec | Readers for the SAP reports, SE16 tables, old BOMs and the 4 price list layouts, name and date matching, data quality report, file safety | Every source row accounted for, totals match, all 214 SAP unit costs reproduced |
| 2 Compare | Wed 9 Dec | Change per item, share of total, price vs exchange rate split, evidence, conflict checks, command line report | Item changes add up exactly to the product change |
| 3 AI | Thu 10 Dec | Prompt v1, JSON answer, checker, fallback, run log, injection test, fake model for tests | Every dev product answered with each reason traced |
| 4 App | Fri 11 Dec | Pages, first-run pop-up, settings in %APPDATA%, launcher, sample data script | Runs from a fresh clone on the sample and the real folders |
| 5 Installer | Sat 12 Dec | Installer scripts, uninstall data question, release workflow, clean machine test | Installs and answers a question on a PC with no Python |
| 6 Evidence | Sun 13 Dec | Evaluation with two models, cost estimate, time saved, docs, diagram, video | SUBMISSION.md checklist done |

## Evaluation

- The products kept unseen are in `eval/holdout.txt`.
- At least 6 questions with answers checked by hand against the files, including a blank remark, several suppliers, a remark ending in "?", a vague remark, a change caused only by the exchange rate, a pending 2027 quote and the injected remark.
- Score the raw model answer and the checked answer separately. Compare two models.
