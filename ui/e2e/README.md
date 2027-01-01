# Browser tests

The built UI in a real browser, on the real API and database. Only the speech engine and the LLM are
stand-ins (`backend/tests/e2e/server.py`): the test plays one tone per line of `lines.json`, and the
stand-in engine turns each tone back into its line, so a transcript shows which audio arrived, was
lost, or was heard twice. Everything between the microphone and the engine is the product's own code.

```
npm --prefix ui run build
npm --prefix ui run test:e2e              # all
npm --prefix ui run test:e2e -- workflow  # one file
```

Uses the installed Chrome; `E2E_CHANNEL=chromium` uses the one of `npx playwright install chromium`.
Python comes from `.venv`, or `E2E_PYTHON`.

| File | Checks |
|---|---|
| `workflow` | One case from sign-up to print, TI-RADS and Lung-RADS, both speech modes |
| `two-screens` | The same case changed on another screen while it is read, edited, signed or printed |
| `editor` | The section editor: its tools and keys, lists, paste, Vietnamese typing, nothing saved unasked |
| `formatting` | A section formatted in the editor, then signed, printed, opened again and seen in the history |
| `sections` | Sections rewritten by hand, and back to the generated text |
| `dictation` | Dropped network, restarted server: every line once |
| `templates` | A physician's own template and its formatting, for TI-RADS and Lung-RADS |
| `access` | WCAG A/AA rules (axe), keyboard alone, nothing wider than the window |
| `pictures` | The look of each screen in both themes |

## Pictures

They are not kept in git: letters are drawn differently on every system. Take them from the version to
compare with, on the same machine, then compare:

```
E2E_UI_DIR=<other checkout>/ui/dist npm --prefix ui run test:e2e -- pictures --update-snapshots
npm --prefix ui run test:e2e -- pictures
```

CI does this against the target branch of a pull request. A difference does not fail the job, because
an intended change also differs; look at it in the `browser-reports` artifact.
