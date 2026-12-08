# Cost estimate

The AI is called once per product, when someone presses **Explain with AI** (or runs `python -m pce explain`). Everything else (reading the files, cleaning, comparing, the numbers) is code and costs nothing.

## What the run log says

- Model: **gpt-6-luna** (the default), prompt `explain_v2`, effort medium.
- Runs: 7 Dec 2026. The committed logs hold 37 answers in all, and the AI answered every one:

| Log | gpt-6-luna | gpt-5.6-luna |
|---|---|---|
| `logs/runs.jsonl` (building, 8 products) | 16 (8 with prompt v1, 8 with v2) | 1 |
| `logs/eval_runs.jsonl` (evaluation, 4 unseen products, twice) | 8 | 8 |
| `logs/eval_injection.jsonl` (injection test) | 2 | 2 |

The estimate uses the 18 gpt-6-luna answers with the current prompt (v2).

## Prices

From OpenAI's pricing page, developers.openai.com/api/docs/pricing, read on 7 Dec 2026. The same prices are in `src/pce/llm.py`.

| Model | Input, per million tokens | Output, per million tokens |
|---|---|---|
| gpt-6-luna | 0.10 USD | 0.50 USD |
| gpt-5.6-luna | 0.20 USD | 1.20 USD |

## Tokens per question

From the 18 gpt-6-luna v2 answers in the logs:

- Input: 15,456 tokens on average (13,209 to 17,760). It's the prompt plus that one product's facts, so it grows with the number of items and price list rows.
- Output: 7,821 tokens on average (5,917 to 10,210). Most of these are the model's reasoning, which OpenAI counts as output. The JSON answer itself is a small part.

## Cost of one question

15,456 x 0.10 / 1,000,000 = 0.00155 USD in, plus 7,821 x 0.50 / 1,000,000 = 0.00391 USD out, so **about 0.0055 USD per question**. Output is about 70% of it.

Checked against the logs:

- The 18 answers cost 0.0982 USD together, 0.00546 USD each. That's the same as the estimate, since both use the same tokens and prices.
- Before the evaluation, `DEVELOPING.md` estimated "about 0.005 USD per product". The logs came out about 9% higher, inside the 20% the brief allows. Output came out a bit higher than in the first runs.
- gpt-5.6-luna, for comparison: 15,304 in and 4,148 out on average in the evaluation, 0.0080 USD per question. It writes fewer tokens, but they cost more.

## Cost per month

How many questions is a fair guess? The data has 12 products. A saved answer is shown again for free until the files change (see "A saved answer is tied to a fingerprint" in `docs/plan.md`), so a product only costs money the first time it's asked after a change. The files change when SAP costs again (a new export) or the item manager updates a price list.

| Volume | Why | Questions a month | gpt-6-luna | gpt-5.6-luna |
|---|---|---|---|---|
| Normal | Every product asked once a week, after the week's price list updates | about 52 | 0.29 USD | 0.42 USD |
| Busy | The same, plus asking again after mid-week changes and a second model now and then | 100 | 0.55 USD | 0.80 USD |
| Much bigger company | 300 products, every one asked every week | about 1,300 | 7.15 USD | 10.40 USD |

So for Randicor it's well under 1 USD a month, and the model is not the cost to worry about. The bigger cost is the buyer's time, which is what the README's time-saved table is about.

## What could change it

- A product with many more items or price list rows sends more tokens. Input grows roughly in line with the rows.
- Effort medium is set in `src/pce/llm.py`. Low effort would cut the reasoning tokens, and with them most of the cost, but it was not tested, so it stays medium.
- If OpenAI changes its prices, `PRICES_USD_PER_MILLION` in `src/pce/llm.py` has to change too, so the run log's cost stays right.
