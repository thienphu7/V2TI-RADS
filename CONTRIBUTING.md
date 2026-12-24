# Contributing

New here? Start with [docs/onboarding.md](docs/onboarding.md). The rules in full are in
[docs/CONVENTIONS.md](docs/CONVENTIONS.md); this page is the short path of one change.

1. **Branch from `develop`**: `git switch develop && git pull && git switch -c fix/short-description`.
   Branch types are in [CONVENTIONS §3](docs/CONVENTIONS.md#3-git-workflow).
2. **Find the place**: [docs/codebase-map.md](docs/codebase-map.md) lists which file to edit for
   which kind of change. A new RADS system has its own guide:
   [docs/adding-a-rads-system.md](docs/adding-a-rads-system.md).
3. **Write a test that fails**, then the change.
4. **Run the checks**: `make check` for Python and data, `npm --prefix ui test` and
   `npm --prefix ui run build` for the UI. CI runs the same ones.
5. **Commit** as `<type>(<scope>): <summary>` and push.
6. **Open a pull request into `develop`**. Say what changed, how it was checked and how to undo it.
   One approval and a green CI are needed; merge with a merge commit.

## Changes that need more than a review

| Change | Also needed |
| --- | --- |
| A threshold, a rule, clinical wording | A physician's agreement, and the source cited next to the value |
| A prompt, a model, an extraction rule | A before / after evaluation ([docs/testing-and-evaluation.md](docs/testing-and-evaluation.md)) |
| A golden file | A reviewed diff and the reason in the pull request; never regenerate one to get a green test |
| The database schema | A new Alembic revision; a merged one is never edited |
| The `v1` API or a key inside stored reports | Only optional additions; renaming or removing breaks saved cases |
| A decision that binds others | A new ADR in `docs/adr/`; an accepted ADR is not rewritten |

## Never commit

`.env`, API keys, recordings, model weights, or anything about a real patient. The repository is
public. See [docs/security-and-privacy.md](docs/security-and-privacy.md).
