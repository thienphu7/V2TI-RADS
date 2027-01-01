# Architecture

One FastAPI process serves the API and the built React UI; PostgreSQL keeps the cases. Speech
recognition and the language model are either local or an API, by configuration.

## From speech to report

```mermaid
flowchart LR
    A["Audio"] --> B["ASR"] --> C["Transcript"]
    C --> D["Reading<br/>LLM (TI-RADS: also rules)"]
    D --> E["Suggestions"]
    P["Physician's values"] --> F["Effective values"]
    E --> F
    F --> G["Score<br/>code only"] --> H["Report and checks"]
    T["Template"] --> H
```

1. The browser streams 16 kHz audio over `WS /reports/{id}/dictation` (`api/v1/asr.py`). **Nhanh**
   decodes each utterance on this machine. **Tối ưu** sends the whole pass to a speech API at stop
   and falls back to the local engine if that fails.
2. The text is stored as transcript segments.
3. When dictation ends, one LLM job reads the whole transcript (`services/slm.py`). Its answer must
   fit the form's schema; it is stored with the case, tied to that exact transcript. Several cases are
   read at once (`V2R_SLM_MAX_PARALLEL`), one case never twice at once: a newer transcript waits for the
   run under way, whose answer is then dropped.
4. The system of the case turns the answer into suggestions. TI-RADS also has rules: they pair
   nodules, quote evidence, and fill the draft when the LLM is off or failed. Every other system has
   no values until the LLM answers or the physician types them.
5. The physician's values always win over suggestions, and later dictation never replaces them.
6. The system scores the effective values. **The LLM never computes a point, level, category or
   recommendation.**
7. The report is printed from a template and checked. A red item blocks **Hoàn tất**.

```mermaid
sequenceDiagram
    autonumber
    actor P as Physician
    participant UI as Workspace (browser)
    participant WS as Dictation WebSocket
    participant ASR as Speech recognition
    participant EX as Extraction + scoring
    participant SLM as LLM (API or Ollama)
    participant DB as PostgreSQL

    P->>UI: speaks (mic on, or F9)
    UI->>WS: 100 ms PCM chunks
    Note over WS,ASR: Nhanh: decoded live, a line after each pause.<br/>Tối ưu: the whole pass is sent to the API at stop.
    WS->>ASR: audio
    ASR->>WS: text
    alt Nhanh, and the text starts with the wake word "Trợ lý ơi"
        WS-->>UI: command (next nodule, preview, finish, …) — never stored
    else content
        WS->>DB: store transcript segment
    end
    P->>UI: stops dictation
    UI->>WS: stop (session ends)
    WS->>SLM: one SLM job for this transcript (queued, background)
    SLM-->>EX: answer stored with the case for this transcript
    EX-->>UI: report: findings, level, reminders
    P->>UI: confirms / corrects → overrides stored, never replaced by later dictation
    P->>UI: Hoàn tất → A4 preview → In báo cáo
```

TI-RADS details: department FNA rules stricter than ACR are on by default
([ADR 0005](adr/0005-department-fna-rules.md)), department dictation conventions are in
[ADR 0007](adr/0007-department-dictation-conventions.md), and what is derived from its ontology is in
[ontology.md](ontology.md). A level the physician dictates is compared with the computed one, never used
to score.

## What is stored, what is computed

Stored: transcript, LLM answer, the physician's values, edited sections with their
formatting, confirmed defaults, order.
Everything else is computed on each read, so a fixed rule corrects every open draft.

Signing freezes a copy of the template, the extraction, and the whole view (fields, levels, text,
rules version). A signed report reads the same whatever changes later; reopening drops the copy.
`services/reports/legacy.py` gives reports signed before that existed a copy at start-up.

A stored report is one JSON body per row plus an audit trail. The tables are in
`adapters/storage/tables.py`. Keys inside the body (`lungrads`, `lungrads_extraction`,
`lung_template_snapshot`) are in saved cases: they are never renamed.

## Layers

```
api  →  services  →  domain
            ↓
        adapters        (reached only through services/interfaces.py)
```

| Layer | Holds | Must not |
| --- | --- | --- |
| `api/v1/` | HTTP and WebSocket routes | hold logic |
| `services/` | The case, the LLM queue, dictation sessions, accounts | name a RADS system, outside the registry |
| `services/rads/` | `RadsSystem`, the registry, one module per system | |
| `domain/common/` | What two or more systems use | name a system |
| `domain/<system>/` | Scoring, checks, report text, as pure Python | import another system, or `services`, `adapters`, `api` |
| `forms/` | Reads form packs, builds the LLM request | |
| `adapters/` | Speech, LLM, database, patient directory | be imported by the domain |

`backend/tests/unit/test_boundaries.py` checks these rules in CI. Each exception is listed there by
name with its reason; an exception no longer needed fails too.

## A RADS system

A system is four things with one id, the `form_id` stored in each report:

| Part | TI-RADS | Lung-RADS |
| --- | --- | --- |
| Form pack: fields, wording, thresholds, prompt, templates | `data/forms/tirads-acr-2017/` | `data/forms/lungrads-2022/`, `lungrads-2026/` (provisional) |
| Domain: score, checks, report | `domain/tirads/` | `domain/lungrads/` |
| Implementation of `RadsSystem` | `services/rads/tirads.py` | `services/rads/lungrads.py` |
| UI: texts, levels, findings panel | `ui/src/rads/tirads/` | `ui/src/rads/lungrads/` |

Shared code asks `services/rads/registry.py` for the system of a report and works with the
interface in `services/rads/base.py`. In the UI, `ui/src/rads/index.js` and `panels.jsx` do the same.

What differs between the two today:

| | TI-RADS | Lung-RADS |
| --- | --- | --- |
| Read by | Rules and LLM | LLM only |
| Level | Per nodule, TR1–TR5 | Per exam, 0–4X, plus S |
| Physicians' own templates | Yes | No, the pack's only |
| LLM answer schema | Generated by `make ontology` | Built from the pack at start |

Reasons: [ADR 0011](adr/0011-cloud-asr-and-slm-sole-source.md) (LLM as the source of values),
[ADR 0012](adr/0012-rads-form-packs-llm-only.md) (form packs),
[ADR 0014](adr/0014-rads-systems-behind-one-interface.md) (this structure),
[ADR 0015](adr/0015-two-lung-rads-versions-side-by-side.md) (two versions of one system).

## Kept in memory

Dictation sessions, the LLM queue and sign-in throttling live in the process. Run **one** instance;
a second would split them. After a restart, sign-in stays (sessions are in the database).

- **Two changes of one case** cannot overwrite each other, in one process or several: the database
  refuses a save made on an older version of the case, and the case is saved together with its audit
  events ([API](api.md#two-screens-on-one-case)).
- **A dictation outlives a lost connection and a restart**, because the browser keeps the audio until
  the server says its text is stored ([API](api.md#dictation-websocket)). Closing or reloading the page
  while offline loses what was not delivered; the browser asks first.
