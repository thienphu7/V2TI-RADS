# Reading benchmark of the forms made from a pack

One scorer for every form whose system is a `PackSystem`. What is normal, which axes a size has and which
category is higher come from the pack, so a new form needs cases and no code. TI-RADS keeps `eval/slm`, Lung-RADS
`eval/lungrads`.

Nothing here calls a model or costs money. A paid run is the owner's decision, form by form.

## Cases: `data/<form_id>.jsonl`

Synthetic dictation only, one JSON object per line.

| Key | Holds |
| --- | --- |
| `id`, `split` | `dev` for writing the prompt, `test` for measuring it |
| `exam_date` | ISO date; intervals are counted from it |
| `input` | The dictation, one utterance per line |
| `gold` | `fields` and `nodules`: the values said, lesions in the order dictated |
| `free` | Fields that follow from other values; not scored |
| `denied` | `{path, value}` the dictation denies: reading one is a negation turned around |
| `expect` | `category` of the exam, `lesions` (category of each, optional), `why`, and `depends_on` |

`why` is worked out by hand from the published standard, never copied from the app. A case that waits for a
physician's answer names the question in `depends_on` and is counted apart.

## Run

```bash
python eval/packs/pack_run.py --form <form_id>                       # check the cases
python eval/packs/pack_run.py --form <form_id> --answers out.jsonl   # score {"id", "answer"} per line
```

The check sends the answer of a reader that makes no mistake through the app. Every case must then give its
expected categories and no edit, so a wrong case or a wrong table shows before any paid run. Scoring refuses
to start on cases that fail it.

The scores are those of Lung-RADS: edit rate with a 95 % interval drawn by whole cases, values right, wrong,
missed and invented, values of another lesion, negations turned around, abnormal findings lost, and the computed
category (right, lower, higher, none).
