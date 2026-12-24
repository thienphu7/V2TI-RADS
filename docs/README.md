# Documentation index

Each fact has one home; other pages link to it. If two pages disagree, the page listed here for
that topic is the one to fix the other from, and the code decides over both.

## By role

| You are | Read, in this order |
| --- | --- |
| A new developer | [onboarding](onboarding.md) → [architecture](architecture.md) → [codebase map](codebase-map.md) → [CONTRIBUTING](../CONTRIBUTING.md) |
| Taking the project over | [handover](handover.md) → [architecture](architecture.md) → [operations](operations.md) → [security and privacy](security-and-privacy.md) |
| Adding a RADS system | [adding a RADS system](adding-a-rads-system.md) → [ADR 0012](adr/0012-rads-form-packs-llm-only.md), [ADR 0014](adr/0014-rads-systems-behind-one-interface.md) |
| Running or deploying the app | [operations](operations.md) → [security and privacy](security-and-privacy.md) |
| A physician or clinical reviewer | [reading workflow](workflow.md) → [glossary](domain-glossary.md) → [test scripts](manual-tests/three-templates.md) |

## By topic

| Topic | Home |
| --- | --- |
| Rules for code, git, tests | [CONVENTIONS.md](CONVENTIONS.md) |
| REST and WebSocket contract | [api.md](api.md) (and `/docs` of a running app) |
| How a case flows through the code | [architecture.md](architecture.md) |
| Which file to edit | [codebase-map.md](codebase-map.md) |
| Settings, database, models, deployment, troubleshooting | [operations.md](operations.md); every variable is commented in [`.env.example`](../.env.example) |
| Tests, golden files, benchmarks | [testing-and-evaluation.md](testing-and-evaluation.md) |
| Benchmark results | [`eval/results/`](../eval/results), one dated file each |
| TI-RADS knowledge | [ontology.md](ontology.md) |
| Lung-RADS report wording | [lungrads-report.md](lungrads-report.md); ontology review in [forms/lungrads/](forms/lungrads/doi-chieu-ontology-pr90.md) |
| Medical and project terms | [domain-glossary.md](domain-glossary.md) |
| Open decisions and known problems | [handover.md](handover.md) |
| Why something was decided | [adr/](adr) |
| Online demo | [deploy/cloudrun](../deploy/cloudrun/README.md) |
| Who built what | [team/contributions.md](team/contributions.md) |
| Landing-page film | [video/README.md](../video/README.md) |

`superpowers/` holds dated design notes and plans of finished work. They are history, not
instructions.
