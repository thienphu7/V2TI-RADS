# RADS expansion: the two gaps left in the code — design and plan

Date: 2027-01-02. Status: written and built on the owner's request of 2027-01-02 ("write the spec and go on with what
is unfinished, test first"). Follows the [expansion design](2027-01-01-rads-expansion-design.md), whose code is done up
to pull request 171.

## What is left

The expansion design was compared with the code of the whole chain.

| # | Left over | Kind | Here |
| --- | --- | --- | --- |
| A | A default normal sentence can stand beside a finding said in another place of the report | Safety, a fault | Part A |
| B | The fast mode ("Nhanh") expects thyroid words in every form | Known problem in [handover.md](../../handover.md) | Part B |
| C | Reading measured on a real model | Waits for a cost decision (D3) | No |
| D | Medical review, golden reports | Waits for physicians (D4) | No |
| E | Offering BI-RADS | Waits for the ACR (D2) | No |

## Part A: no default sentence against what was said elsewhere

An anti-goal of the design is "a normal sentence over an abnormal finding". Today a section looks at its own fields, and
at the lesions that lie in it. These pairs pass:

| Form | The physician said | The report adds by itself |
| --- | --- | --- |
| LI-RADS | Tumour in vein (LR-TIV) | "Tĩnh mạch cửa và các tĩnh mạch gan thông." |
| LI-RADS | Cirrhosis | "Gan kích thước bình thường, bờ đều." |
| PI-RADS | Extraprostatic extension, definite or suspected | "Bó mạch thần kinh hai bên không bị xâm lấn." |

They are marked as not confirmed, but a physician can confirm every default at once.

| Approach | For | Against |
| --- | --- | --- |
| **A section names the values that rule its default out** (chosen) | Data, one line per pair; the same for every pack | The list is written by hand |
| A reminder beside the sentence | Smallest | The wrong sentence is still printed |
| Reword the defaults so that they claim less | No code | The department loses useful sentences; does not help a template of its own |

Design: `no_default` in a section of the `report` block, like `not_examined`:

```yaml
vessels:
  no_default: {nodule.judgement: [tumor_in_vein]}   # of any lesion
liver:
  no_default: {exam.risk: [cirrhosis]}
```

- With such a value and nothing said of the section, the report asks ("[gan?]") where it printed the default. Nothing is
  written for the physician, and no category changes.
- What the physician said of the section is printed as before, "normal" included: a cirrhotic liver can look normal. Where
  the two exclude each other, the pack has a constraint (`TIV_VESSEL_MISMATCH`).
- It also holds for a default the department reworded: what the template says cannot be known.
- A wrong field or value is refused when the pack is loaded.

## Part B: each form's own words in the fast mode

The recognizer of the fast mode gets one list of thyroid words when it is loaded. A lung or liver exam is then pulled
towards "thùy phải" and "nhân đặc". The accurate mode already gets the words of the form.

| Approach | For | Against |
| --- | --- | --- |
| **The words go with each utterance** (chosen) | One model in memory; `sherpa-onnx` has it; two exams at once cannot mix | One more argument on the engine |
| A recognizer per form | No new argument | About 300 MB per form |
| No words for other forms | Smallest | Gives up help that exists already |

Checked first: with the same list, given at loading or with each utterance, the texts of 127 pieces of the thyroid
recordings are all the same, so what was measured for TI-RADS still holds.

- `AsrEngine.transcribe(audio, rate, context="", terms=None)`. `None` means the thyroid words, as in the accurate mode.
- `DictationSession` gets the `keyterms` of its report and passes them with every utterance, also when it stands in for the
  API after a failure.
- `V2R_ASR_BIASING=false` still turns all of it off.
- **Not measured:** how well lung, prostate, liver, adnexal and breast words are heard. There are no recordings. The weight (2.0)
  is the one tuned on thyroid words. TI-RADS is not touched; Lung-RADS is the one form in use that changes.

## Pull requests

| PR | Base | Content |
| --- | --- | --- |
| 1 `feat/fast-mode-form-words` | develop | Part B |
| 2 `fix/no-default-against-findings` | `test/rads-cases` (171) | Part A, this document |

## Plan, test first

Each test is seen failing for the reason it names before any code is written.

- [ ] **B1** `test_the_words_go_with_each_utterance`: a recognizer double gets the words of the form in upper case, joined by "/";
  without words, the thyroid list; with biasing off, none. The recognizer itself is made without a list.
- [ ] **B2** `test_an_utterance_is_decoded_with_the_words_of_its_form` in `test_dictation.py`.
- [ ] **B3** Over the WebSocket: a Lung-RADS report dictated in the fast mode, and the fallback of the accurate mode, give the
  engine the form's words; TI-RADS gives the thyroid list.
- [ ] **B4** The same 127 pieces, before and after: no text differs.
- [ ] **A1** Kit: with the value, the section asks; without it, the default; said by the physician, his sentence; a
  reworded default is held back too.
- [ ] **A2** Loader: an unknown field or value of `no_default` is refused.
- [ ] **A3** The three pairs above on the real packs, through the system class.
- [ ] Every test of the repository, the evaluation cases included; the documents.
