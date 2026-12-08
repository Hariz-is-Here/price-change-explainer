# Evaluation results

Made by `eval/score.py` from the run log and `eval/worksheet.csv`. Don't edit by hand.

## Runs

| Model | Answers | AI answer used | Input tokens (average) | Output tokens (average) | Cost per answer (USD) | Seconds per answer |
|---|---|---|---|---|---|---|
| gpt-6-luna | 8 | 8 | 15304 | 8131 | 0.0056 | 53 |
| gpt-5.6-luna | 8 | 8 | 15304 | 4148 | 0.0080 | 34 |

## Reasons found and reasons made up

Counted over every answer. A reason row cited twice in one answer counts once.

| Model | Reason rows | Found (raw) | Found (checked) | Borderline cited | No-change rows cited | Made up (raw) | Made up (checked) | Numbers not in the facts |
|---|---|---|---|---|---|---|---|---|
| gpt-6-luna | 332 | 326 of 332 (98.2%) | 326 of 332 (98.2%) | 10 | 1 | 0 | 0 | 0 |
| gpt-5.6-luna | 332 | 324 of 332 (97.6%) | 323 of 332 (97.3%) | 18 | 0 | 10 | 10 | 0 |

What the made-up citations were (raw answers):

- gpt-6-luna: none
- gpt-5.6-luna: a vague remark used as a reason 9, a remark that contradicts the price used as a reason 1

## Supplier status shown to the user

For each supplier whose price moved: does the app show the status the labels give?

| | Suppliers | Right | Shows a reason that is not there | Misses a real reason |
|---|---|---|---|---|
| Without the AI | 330 | 274 of 330 (83.0%) | 56 | 0 |
| gpt-6-luna | 330 | 319 of 330 (96.7%) | 11 | 0 |
| gpt-5.6-luna | 330 | 309 of 330 (93.6%) | 20 | 1 |

Every wrong status:

| Model | Product | Item | Supplier | Shown | Should be |
|---|---|---|---|---|---|
| gpt-6-luna | 200007 | 100007 | SEOUL MICRO DEVICES CO LTD | reason given | no reason recorded |
| gpt-6-luna | 200007 | 100044 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | no reason recorded |
| gpt-6-luna | 200012 | 100009 | GUANGZHOU PEARL COMPONENTS LTD | reason given | some reasons missing |
| gpt-6-luna | 200012 | 100031 | SEOUL MICRO DEVICES CO LTD | reason given | no reason recorded |
| gpt-6-luna | 200012 | 100044 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | no reason recorded |
| gpt-5.6-luna | 200003 | 100038 | GUANGZHOU PEARL COMPONENTS LTD | reason given | no reason recorded |
| gpt-5.6-luna | 200003 | 100049 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | no reason recorded |
| gpt-5.6-luna | 200007 | 100007 | SEOUL MICRO DEVICES CO LTD | reason given | no reason recorded |
| gpt-5.6-luna | 200007 | 100044 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | no reason recorded |
| gpt-5.6-luna | 200007 | 100049 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | no reason recorded |
| gpt-5.6-luna | 200012 | 100005 | ANGGUN PACKAGING SDN BHD | reason given | some reasons missing |
| gpt-5.6-luna | 200012 | 100009 | GUANGZHOU PEARL COMPONENTS LTD | reason given | some reasons missing |
| gpt-5.6-luna | 200012 | 100031 | SEOUL MICRO DEVICES CO LTD | reason given | no reason recorded |
| gpt-5.6-luna | 200012 | 100044 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | no reason recorded |
| gpt-5.6-luna | 200012 | 100049 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | no reason recorded |
| gpt-6-luna | 200007 | 100007 | SEOUL MICRO DEVICES CO LTD | reason given | no reason recorded |
| gpt-6-luna | 200007 | 100044 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | no reason recorded |
| gpt-6-luna | 200010 | 100036 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | some reasons missing |
| gpt-6-luna | 200012 | 100009 | GUANGZHOU PEARL COMPONENTS LTD | reason given | some reasons missing |
| gpt-6-luna | 200012 | 100031 | SEOUL MICRO DEVICES CO LTD | reason given | no reason recorded |
| gpt-6-luna | 200012 | 100044 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | no reason recorded |
| gpt-5.6-luna | 200003 | 100010 | PERKASA INDUSTRIES SDN BHD | some reasons missing | reason given |
| gpt-5.6-luna | 200003 | 100038 | GUANGZHOU PEARL COMPONENTS LTD | reason given | no reason recorded |
| gpt-5.6-luna | 200007 | 100007 | SEOUL MICRO DEVICES CO LTD | reason given | no reason recorded |
| gpt-5.6-luna | 200007 | 100044 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | no reason recorded |
| gpt-5.6-luna | 200007 | 100049 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | no reason recorded |
| gpt-5.6-luna | 200010 | 100036 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | some reasons missing |
| gpt-5.6-luna | 200012 | 100005 | ANGGUN PACKAGING SDN BHD | reason given | some reasons missing |
| gpt-5.6-luna | 200012 | 100009 | GUANGZHOU PEARL COMPONENTS LTD | reason given | some reasons missing |
| gpt-5.6-luna | 200012 | 100031 | SEOUL MICRO DEVICES CO LTD | reason given | no reason recorded |
| gpt-5.6-luna | 200012 | 100044 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | no reason recorded |
| gpt-5.6-luna | 200012 | 100049 | HAMBURG PRAEZISION MOTOREN GMBH | reason given | no reason recorded |

## Flags

| Model | Vague remarks flagged | Contradicting remarks flagged | Real reasons flagged as no reason |
|---|---|---|---|
| gpt-6-luna | 53 of 54 (98.1%) | 10 of 10 (100.0%) | 0 |
| gpt-5.6-luna | 42 of 54 (77.8%) | 10 of 10 (100.0%) | 1 |

## Repeat runs

Overlap of what two runs of the same model cited and flagged (shared over all, per product).

| Model | Product | Cited | Flagged |
|---|---|---|---|
| gpt-6-luna | 200003 | 96% | 91% |
| gpt-6-luna | 200007 | 91% | 100% |
| gpt-6-luna | 200010 | 100% | 95% |
| gpt-6-luna | 200012 | 98% | 92% |
| gpt-5.6-luna | 200003 | 90% | 65% |
| gpt-5.6-luna | 200007 | 91% | 88% |
| gpt-5.6-luna | 200010 | 95% | 50% |
| gpt-5.6-luna | 200012 | 86% | 69% |

## Every made-up citation

| Model | Product | ID | Remark | Why it is wrong | Kept by the checker |
|---|---|---|---|---|---|
| gpt-5.6-luna | 200003 | E30 | Annual price review | a vague remark used as a reason | yes |
| gpt-5.6-luna | 200003 | E96 | Annual increment | a vague remark used as a reason | yes |
| gpt-5.6-luna | 200012 | E126 | Price revision for next year | a vague remark used as a reason | yes |
| gpt-5.6-luna | 200003 | E96 | Annual increment | a vague remark used as a reason | yes |
| gpt-5.6-luna | 200007 | E116 | Price revision for next year | a vague remark used as a reason | yes |
| gpt-5.6-luna | 200010 | E83 | Annual increment | a vague remark used as a reason | yes |
| gpt-5.6-luna | 200012 | E126 | Price revision for next year | a vague remark used as a reason | yes |
| gpt-5.6-luna | 200012 | E25 | supplier said cost up | a remark that contradicts the price used as a reason | yes |
| gpt-5.6-luna | 200012 | E29 | Annual price review | a vague remark used as a reason | yes |
| gpt-5.6-luna | 200012 | E9 | Annual increment | a vague remark used as a reason | yes |
