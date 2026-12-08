# Run logs

`python -m pce explain` adds one line per product to `logs/runs.jsonl`. This file is committed: it is the evidence behind `submission/cost_estimate.md` and `submission/evaluation.md`. The installed app keeps its own log in `%APPDATA%\PriceChangeExplainer\logs\runs.jsonl` instead.

Each line is one JSON record. The short fields come first:

- when it ran, which product, the prompt version (the file in `prompts/`)
- the model we asked for and the model that answered
- whether the AI answer was used, or why the answer came from code alone (no key, error, refusal, wrong format)
- input and output tokens, the cost in USD and how many seconds it took
- the remarks the AI flagged (by evidence ID) and everything the checker removed or replaced

Then the two long ones:

- `input`: the facts sent to the AI for that product, the numbers and every price list row with its ID and remark
- `output`: the answer exactly as the AI sent it, before the checker

There is never an API key in it. The data is the course's made-up company data, and the facts hold no file names and no personal details, only company names, prices and remarks.

The first 17 lines (7 Dec 2026, dev products only) were written before `input` and `output` were added, so they only have the short fields.

The evaluation has its own two logs in the same format, so `eval/score.py` can score them on their own:

- `eval_runs.jsonl`: both models, twice each, on the four products kept unseen
- `eval_injection.jsonl`: both models, twice each, on product 200012 from the copy with two injected remarks
