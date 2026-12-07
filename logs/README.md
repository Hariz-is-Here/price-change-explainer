# Run logs

`python -m pce explain` adds one line per product to `logs/runs.jsonl`. Each line is a small JSON record:

- when it ran, which product, the prompt version
- the model we asked for and the model that answered
- whether the AI answer was used, or why the answer came from code alone (no key, error, refusal, wrong format)
- input and output tokens, the cost in USD and how many seconds it took
- the remarks the AI flagged (by evidence ID) and everything the checker removed or replaced

There is no API key in it and no supplier text, only IDs and numbers. The `.jsonl` files stay on your computer and are never committed (see `.gitignore`), because they come from company data.

The evaluation (`submission/evaluation.md`) and the cost estimate (`submission/cost_estimate.md`) use these logs for the token counts and costs.
