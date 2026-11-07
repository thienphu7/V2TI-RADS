# 5. Department FNA rules stricter than ACR TI-RADS

Date: 2026-11-07

## Status

Accepted (provisional). Supersedes one item of ADR 0003 (see Decision).

## Context

ADR 0003 kept ACR TI-RADS 2017 as the rule whenever the physician-reviewed form disagreed, and
explicitly did not adopt "TR5 always FNA" or "TR4 next to the capsule or isthmus always FNA".
On 2026-11-07 a diagnostic imaging resident physician (bác sĩ nội trú chuyên khoa Chẩn đoán hình
ảnh) at Vinmec Times City Hospital, the department the product is built for, asked for both
rules. They are the opinion of this physician and have not yet been reviewed by other
physicians.

## Decision

1. The two rules apply in this department, in `data/ontology/tirads.yaml` under
   `scoring.fna_always`:
   - F01: TR5 always gets FNA, whatever the size (ACR: FNA >= 10 mm, follow-up >= 5 mm).
   - F02: TR4 at the isthmus or against the capsule ("sát bao") always gets FNA (ACR: FNA
     >= 15 mm only). The location comes from the nodule's lobe (`isthmus`) and its "Liên quan"
     text (`subcapsular` when it mentions "bao").
2. The rules are switched per deployment with `V2T_DEPARTMENT_RULES` (`on` by default for this
   department; `off` gives pure ACR TI-RADS 2017 without editing the ontology). The rules in
   force are logged at start-up and listed in `GET /api/v1/field-definitions`
   (`department_rules`).
3. The recommendation names the department rule ("quy định khoa: ..."), so a reader can tell it
   from an ACR recommendation.
4. A provisional level is a lower bound, so the rules also apply while features are missing.
5. This replaces the "Not adopted" items for TR5 and TR4 in ADR 0003 when the rules are on;
   everything else there stands.

## Consequences

- With the rules on, recommendations differ from ACR for small TR5 nodules and for TR4 nodules
  at the isthmus or against the capsule; the handoff test cases cover both settings.
- Review the rules with at least one other physician before the product is used by another
  department (deploy that department with `V2T_DEPARTMENT_RULES=off` until then), and record
  the outcome in a new ADR.
- Follow-up (not done here): show the ACR recommendation next to the department one, so the
  review can compare both on real cases.
