# Lung-RADS reading benchmark

How well the LLM reads a Vietnamese lung-screening dictation into the `lungrads-2022` form, and whether
the category the engine then computes is the right one. Text only: there are no lung recordings, so the
speech step is not measured here.

## Data: `data/cases.jsonl`

120 synthetic cases, written by `lung_cases.py`: 20 for writing prompts (`LRD-`), 100 for testing
(`LRT-`). The values of a case are chosen first; `lung_text.py` writes the dictation from them, in three
styles (digits, digits with "nhân", numbers spelled out).

| Key | Holds |
| --- | --- |
| `input` | The dictation, one utterance per line |
| `gold` | The values said, by form key; `nodules` in the order dictated |
| `free` | Fields that follow from other values or hold free text; not scored |
| `denied` | Findings the dictation denies: reading one is a negation turned around |
| `expect.v2022`, `expect.v2026` | Category worked out by hand from the ACR tables, with the reason |
| `expect.*.depends_on` | Open question of the physicians (P-1 to P-7) the category waits for |

The expected categories do not come from our engine. A category that waits for a physicians' answer is
scored apart. `expect.v2026` is for the `lungrads-2026` pack; it is `null` where the case cannot settle it.

Rules: write prompts from the 20 `LRD-` cases only. `lung_run.py --errors` refuses the test cases.

## Run

```bash
python eval/lungrads/lung_cases.py            # write the data again (--check: compare only)
python eval/lungrads/lung_run.py --estimate --split test --repeats 3     # no call
python eval/lungrads/lung_run.py --split dev --errors --env-file .env    # calls the API: costs money
python eval/lungrads/lung_run.py --split test --repeats 3 --cached       # score earlier answers
```

The request and the text sent are the app's own. `--version` picks the prompt of the form pack,
`--totals` hides the scores while a prompt is still being written. `--form lungrads-2026` scores the
category only, because the gold does not hold the fields only that form has; `--gold` puts the gold values
through the engine, with no model.

**Money.** `lung_budget.py` applies the 50,000 ₫ limit to all workers, processes and worktrees
of one clone. Every HTTP attempt, including a retry, reserves an upper estimate before sending.
If a process stops before recording the cost, its reservation still counts toward the limit.
The ledger is `lungrads-eval/ledger.sqlite3` in the git folder that the worktrees share; its first use
imports a `ledger.jsonl` beside it. Stop old runners before switching. If the command reports an old
ledger, carry its expenses and outstanding reservations into the shared ledger before running.
With one old ledger and no shared ledger, move the old ledger into the shared folder. If both files
exist or several worktrees report history, reconcile the records before archiving the originals.
A separate clone has its own ledger, so make paid runs from one clone.
Answers are cached by request, text and repeat in `eval/results/lungrads/predictions/`, not in git.

## Measures

| Measure | Means |
| --- | --- |
| Edit rate, filled | Wrong + missed + invented, over the values said or read |
| Edit rate, form | The same, over every field of the form (how TI-RADS is reported) |
| Misplaced | A nodule's value that belongs to another nodule |
| Negation flipped | Normal read as abnormal or the reverse, or a denied finding |
| Silently low | Category below the expected one with no reminder on the screen |

Intervals are 95 %: bootstrap over cases for the edit rates, Wilson for shares of cases. A case counts as
right only when every repeat is right.

## Limits

The cases and the prompts have the same author, the phrases of the two splits come from one phrase bank,
and no physician dictated them. The numbers compare prompts; they do not predict real use.
