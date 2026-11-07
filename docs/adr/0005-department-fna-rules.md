# 5. Department FNA rules stricter than ACR TI-RADS

Date: 2026-11-07

## Status

Accepted (provisional). Supersedes one item of ADR 0003 (see Decision).

## Context

ADR 0003 kept ACR TI-RADS 2017 as the rule whenever the physician-reviewed form disagreed, and
explicitly did not adopt "TR5 always FNA" or "TR4 next to the capsule or isthmus always FNA".
On 2026-11-07 the physician of the department the product is built for asked for both rules.
They have not yet been reviewed by other physicians.

## Decision

1. The two rules apply in this department, in `data/ontology/tirads.yaml` under
   `scoring.fna_always`:
   - F01: TR5 always gets FNA, whatever the size (ACR: FNA >= 10 mm, follow-up >= 5 mm).
   - F02: TR4 at the isthmus or against the capsule ("sát bao") always gets FNA (ACR: FNA
     >= 15 mm only). The location comes from the nodule's lobe (`isthmus`) and its "Liên quan"
     text (`subcapsular` when it mentions "bao").
2. The recommendation names the department rule ("quy định khoa: ..."), so a reader can tell it
   from an ACR recommendation.
3. A provisional level is a lower bound, so the rules also apply while features are missing.
4. This replaces the "Not adopted" items for TR5 and TR4 in ADR 0003; everything else there
   stands.

## Consequences

- Recommendations differ from ACR for small TR5 nodules and for TR4 nodules at the isthmus or
  against the capsule; the handoff test cases were updated accordingly.
- The rules are the opinion of one physician. Review them with at least one other physician
  before the product is used by another department, and record the outcome in a new ADR.
- Follow-up (not done here): show the ACR recommendation next to the department one, and make
  the rules switchable per deployment, so the review can compare both.
