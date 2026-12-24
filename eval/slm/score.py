"""Score SLM predictions against the gold extraction JSON, field by field.

A case fails ("critical error") when any of these is wrong — each changes the clinical
meaning of the report: invalid JSON, lobe size, nodule count per lobe, nodule size,
physician TI-RADS, a lymph node that needs FNA (impression "indeterminate" or "suspicious")
on either side.

Nodules are paired within each lobe by the least-cost assignment over reading order, segment and
a relative size gap (see ``_match``): one misread size does not swap two nodules, and a model that
lists nodules in another order is not penalised when their sizes or segments tell them apart.
Size accuracy stays its own score (nodule_size) on the pairs this makes.

End-to-end TR: predicted features run through the project's own ACR scoring
(app.domain.tirads.scoring.assess) and the level is compared with the gold ACR level.

Everything clinical comes from the ontology (data/ontology/tirads.yaml): the schema, the scored
fields (eval: field), the lymph impressions that call for FNA (fna: true), the rule set, and
the constraints. `constraint_ok` is the share of predicted nodules that break no ACR constraint
the gold nodule does not also break (a model that invents a contradiction loses here).

Invented and missing values. Every value a report would show is a slot: the gland (lobe sizes,
isthmus, echotexture, vascularity), each nodule (the scored fields, size, dictated TI-RADS) and
each side's lymph impression. A slot the physician did not dictate is null in the gold. Nodules
are matched in every lobe the gold or the answer names, the isthmus included:

  unsupported      filled where the gold is null (said by nobody), over all filled slots
  wrong            filled with another value than the gold, over all filled slots
  omitted          left empty where the gold has a value, over all gold values
  slot_precision   right values over filled slots; slot_recall: right values over gold values
  phantom_nodules  answer nodules no gold nodule matches (their values count as unsupported)
  dropped_nodules  gold nodules no answer nodule matches (their values count as omitted)

unsupported, wrong, omitted, phantom and dropped are error rates (lower is better). Free-text
fields and non-mass lesions are not slots.

Usage:
  uv run python eval/slm/score.py            # all files in eval/results/slm/predictions
"""

import csv
import functools
import itertools
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval" / "slm"))
from prompt import expected_cases, is_final  # noqa: E402

from app.domain.tirads.rules import rules_from_ontology  # noqa: E402
from app.domain.tirads.scoring import NoduleFeatures, assess  # noqa: E402
from app.forms.tirads import get_ontology  # noqa: E402
from app.forms.tirads.artifacts import extraction_schema  # noqa: E402

CASES = ROOT / "eval/slm/data/cases.jsonl"
PRED_DIR = ROOT / "eval/results/slm/predictions"
RES_DIR = ROOT / "eval/results/slm"
MODELS = ROOT / "eval/slm/models.json"
ONTOLOGY = get_ontology()
SCHEMA = extraction_schema(ONTOLOGY)
RULES = rules_from_ontology(ONTOLOGY)
# nodule fields scored one by one ("nodule.margin" -> "margin")
FIELDS = tuple(k.split(".", 1)[1] for k in ONTOLOGY.eval_fields("field") if k.startswith("nodule."))
LYMPH_FNA = ONTOLOGY.flagged("lymph.status", "fna")
CONSTRAINT_FIELDS = sorted({f for c in ONTOLOGY.constraints for f in (*c.if_, *c.forbid)})
TOL = 0.051
NODULE_SLOTS = (*FIELDS, "size", "physician_tirads")
GLAND_SLOTS = ("right_lobe", "left_lobe", "isthmus_thickness_mm", "echotexture", "vascularity")
SIZE_SLOTS = frozenset({"size", "right_lobe", "left_lobe"})
# error rates: lower is better (every other score is higher-is-better)
ERROR_RATES = ("unsupported", "wrong", "omitted", "phantom_nodules", "dropped_nodules")
SLOT_SCORES = (*ERROR_RATES, "slot_precision", "slot_recall")
# nodule pairing costs (see _match); a wrong size costs at most 1, the same as one crossing
CROSS_COST = 1.0  # two pairs in the opposite reading order
SIZE_DIFF_COST = 0.3  # least cost of two sizes that differ beyond TOL
SEGMENT_COST = 0.5  # both name a segment and they differ
DIM_COST = 0.25  # per dimension one size has and the other lacks
NO_SIZE_COST = 0.5  # one nodule has a size, the other none
ORDER_TIE_COST = 0.01  # per step of reading-order distance, so equal pairings keep reading order
MAX_EXACT_PAIRING = 12  # answer nodules per lobe the exact search handles


def dims(d: dict | None) -> tuple[float, ...]:
    """Non-null dimensions, sorted (axis order is a reading convention, values matter)."""
    if not isinstance(d, dict):
        return ()
    vals = []
    for k in ("length_mm", "width_mm", "ap_mm"):
        v = d.get(k)
        if isinstance(v, int | float):
            vals.append(float(v))
    return tuple(sorted(vals))


def same_dims(a: tuple, b: tuple) -> bool:
    return len(a) == len(b) and all(abs(x - y) <= TOL for x, y in zip(a, b, strict=True))


def val(n: dict, field: str):
    """Comparable value of one nodule field."""
    if field == "segment":
        return (n.get("location") or {}).get("segment")
    v = (n.get(field) or {}).get("value")
    return tuple(sorted(v)) if isinstance(v, list) else v


def size_cost(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    """How unlike two sizes are, from 0 (same) to 1, so no single size can outweigh the rest.

    Sizes that differ at all cost SIZE_DIFF_COST, plus the rest of the way to 1 in proportion to
    the relative gap (sum of |differences| over sum of the larger values), so 3 vs 4 mm costs as
    much as 30 vs 40 mm and two small nodules of near sizes are still told apart. A size read with
    fewer dimensions is compared with the dimensions of the other it fits best, and each missing
    dimension adds DIM_COST.
    """
    if not a or not b:
        return 0.0 if a == b else NO_SIZE_COST
    short, long_ = sorted((a, b), key=len)

    def gap(x: tuple[float, ...], y: tuple[float, ...]) -> float:
        if same_dims(x, y):
            return 0.0
        rel = sum(abs(p - q) for p, q in zip(x, y, strict=True)) / sum(map(max, x, y))
        return SIZE_DIFF_COST + (1 - SIZE_DIFF_COST) * rel

    best = min(gap(short, sub) for sub in itertools.combinations(long_, len(short)))
    return min(1.0, best + DIM_COST * (len(long_) - len(short)))


def pair_cost(g: dict, p: dict) -> float:
    """Cost of calling answer nodule ``p`` the same nodule as gold nodule ``g``."""
    cost = size_cost(dims(g.get("size")), dims(p.get("size")))
    gs, ps = val(g, "segment"), val(p, "segment")
    if gs is not None and ps is not None and gs != ps:
        cost += SEGMENT_COST
    return cost


def match(gold: list[dict], pred: list[dict]) -> list[tuple[dict, dict | None]]:
    """Pair the gold and answer nodules of one lobe (see ``_match``)."""
    return _match(gold, pred)[0]


def _match(gold: list[dict], pred: list[dict]) -> tuple[list[tuple[dict, dict | None]], list[dict]]:
    """Pair the nodules of one lobe, plus the answer nodules left without a gold nodule.

    Both lists are in reading order. As many pairs as possible are made, and among those the
    pairing with the least total cost wins: ``pair_cost`` per pair plus CROSS_COST for every two
    pairs that cross reading order. A wrong size costs at most 1, as much as one crossing, so a
    misread size never swaps two nodules; a model that lists nodules in another order is still
    paired right when their sizes or segments disagree with reading order by more than that.
    """
    n, m = len(gold), len(pred)
    if m > MAX_EXACT_PAIRING:  # too many for the exact search; no real answer gets here
        return [(g, pred[i] if i < m else None) for i, g in enumerate(gold)], pred[n:]
    cost = [
        [pair_cost(g, p) + ORDER_TIE_COST * abs(gi - pi) for pi, p in enumerate(pred)]
        for gi, g in enumerate(gold)
    ]

    @functools.cache
    def best(gi: int, used: int) -> tuple[float, tuple[int | None, ...]]:
        """Least cost of pairing gold[gi:] with the answer nodules not in ``used``."""
        if gi == n:
            return 0.0, ()
        options = []
        if n - gi > m - used.bit_count():  # a gold nodule left unpaired still pairs all answers
            c, rest = best(gi + 1, used)
            options.append((c, (None, *rest)))
        for pi in range(m):
            if not used >> pi & 1:
                crossings = (used >> (pi + 1)).bit_count()
                c, rest = best(gi + 1, used | 1 << pi)
                options.append((cost[gi][pi] + CROSS_COST * crossings + c, (pi, *rest)))
        return min(options, key=lambda o: o[0])

    picks = best(0, 0)[1]
    pairs = [(g, None if pi is None else pred[pi]) for g, pi in zip(gold, picks, strict=True)]
    return pairs, [p for pi, p in enumerate(pred) if pi not in picks]


def _lobe(n: dict) -> object:
    return (n.get("location") or {}).get("lobe")


def _by_lobe(gold: list[dict], pred: list[dict]) -> list[tuple[list[dict], list[dict]]]:
    """Gold and answer nodules of each lobe either names (unknown lobes included)."""
    lobes = sorted({_lobe(n) for n in gold} | {_lobe(n) for n in pred}, key=str)
    return [
        ([n for n in gold if _lobe(n) == lb], [n for n in pred if _lobe(n) == lb]) for lb in lobes
    ]


def _answer_nodules(pred: object) -> list[dict]:
    nodules = pred.get("nodules") if isinstance(pred, dict) else None
    return [n for n in nodules or [] if isinstance(n, dict)]


def found_nodules(gold: dict, raw: str) -> set[int]:
    """Ids of the gold nodules the answer lists in the same lobe with the same size."""
    try:
        pnods = _answer_nodules(json.loads(raw))
    except ValueError:
        return set()
    found = set()
    for g, p in _by_lobe(gold["nodules"], pnods):
        for gn, pn in _match(g, p)[0]:
            if pn is not None and same_dims(dims(gn["size"]), dims(pn.get("size"))):
                found.add(gn["nodule_id"])
    return found


def _filled(v: object) -> object:
    """A slot value, or None when nothing was given (an empty list or size counts as nothing)."""
    return None if v is None or v == () or v == [] else v


def _nodule_slot(n: dict | None, slot: str) -> object:
    if n is None:
        return None
    return _filled(dims(n.get("size")) if slot == "size" else val(n, slot))


def _gland_slot(gland: dict, slot: str) -> object:
    return _filled(dims(gland.get(slot)) if slot in SIZE_SLOTS else gland.get(slot))


def _same_value(slot: str, g: object, p: object) -> bool:
    if slot in SIZE_SLOTS:
        return same_dims(g, p)  # type: ignore[arg-type]
    if isinstance(g, int | float) and isinstance(p, int | float):
        return abs(g - p) <= TOL
    return g == p


def _tally(r: dict[str, list[int]], slot: str, g: object, p: object) -> None:
    """Count one slot: right, wrong, unsupported (filled, gold null) or omitted (empty)."""
    if p is not None:
        for key in ("unsupported", "wrong", "slot_precision"):
            r[key][1] += 1
    if g is not None:
        for key in ("omitted", "slot_recall"):
            r[key][1] += 1
    if g is not None and p is not None:
        if _same_value(slot, g, p):
            r["slot_precision"][0] += 1
            r["slot_recall"][0] += 1
        else:
            r["wrong"][0] += 1
    elif p is not None:
        r["unsupported"][0] += 1
    elif g is not None:
        r["omitted"][0] += 1


def score_slots(gold: dict, pred: dict) -> dict[str, list[int]]:
    """Invented, wrong and missing values of one answer (see the module docstring)."""
    r: dict[str, list[int]] = {k: [0, 0] for k in SLOT_SCORES}
    gland = pred.get("gland") if isinstance(pred.get("gland"), dict) else {}
    for slot in GLAND_SLOTS:
        _tally(r, slot, _gland_slot(gold["gland"], slot), _gland_slot(gland, slot))
    pnods = _answer_nodules(pred)
    r["phantom_nodules"][1] = len(pnods)
    r["dropped_nodules"][1] = len(gold["nodules"])
    for g, p in _by_lobe(gold["nodules"], pnods):
        pairs, phantoms = _match(g, p)
        r["phantom_nodules"][0] += len(phantoms)
        r["dropped_nodules"][0] += sum(pn is None for _, pn in pairs)
        for gn, pn in [*pairs, *((None, x) for x in phantoms)]:
            for slot in NODULE_SLOTS:
                _tally(r, slot, _nodule_slot(gn, slot), _nodule_slot(pn, slot))
    lymph = pred.get("lymph_nodes") if isinstance(pred.get("lymph_nodes"), dict) else {}
    for side in ("right", "left"):
        p_side = lymph.get(side) if isinstance(lymph.get(side), dict) else {}
        _tally(
            r,
            "lymph",
            _filled(gold["lymph_nodes"][side]["impression"]),
            _filled(p_side.get("impression")),
        )
    return r


def e2e_level(n: dict) -> str | None:
    """TR level the project's rule engine gives to the predicted features."""
    foci = val(n, "echogenic_foci")
    f = NoduleFeatures(
        composition=val(n, "composition"),
        echogenicity=val(n, "echogenicity"),
        shape=val(n, "shape"),
        margin=val(n, "margin"),
        echogenic_foci=foci if foci else None,
        dimensions_mm=dims(n.get("size")),
        predominant=val(n, "predominant"),
    )
    return assess(1, f, RULES).tr_level


def broken(n: dict) -> set[str]:
    """Ids of the ontology constraints a nodule breaks."""
    values = {f: val(n, f) for f in CONSTRAINT_FIELDS}
    return {v.constraint.id for v in ONTOLOGY.violations(values)}


def score_case(gold: dict, raw: str) -> tuple[dict, list[str]]:
    """Per-field (correct, total) counts and the list of critical errors."""
    r: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    crit: list[str] = []
    try:
        pred = json.loads(raw)
        jsonschema.validate(pred, SCHEMA)
        r["json_valid"] = [1, 1]
    except (ValueError, jsonschema.ValidationError):
        r["json_valid"] = [0, 1]
        try:
            pred = json.loads(raw)
            if not isinstance(pred, dict):
                pred = {}
        except ValueError:
            pred = {}
        crit.append("JSON không hợp lệ")
    gland = pred.get("gland") if isinstance(pred.get("gland"), dict) else {}
    for lobe in ("right_lobe", "left_lobe"):
        ok = same_dims(dims(gold["gland"][lobe]), dims(gland.get(lobe)))
        r["lobe_size"][0] += ok
        r["lobe_size"][1] += 1
        if not ok:
            crit.append(f"kích thước {lobe}")
    r["echotexture"][1] += 1
    r["echotexture"][0] += gold["gland"]["echotexture"] == gland.get("echotexture")
    pnods = [n for n in pred.get("nodules") or [] if isinstance(n, dict)]
    for side in ("right", "left"):
        g = [n for n in gold["nodules"] if n["location"]["lobe"] == side]
        p = [n for n in pnods if (n.get("location") or {}).get("lobe") == side]
        r["nodule_count"][1] += 1
        if len(g) == len(p):
            r["nodule_count"][0] += 1
        else:
            crit.append(f"số nốt {side}: gold {len(g)} / pred {len(p)}")
        for gn, pn in match(g, p):
            pn = pn or {}
            ok = same_dims(dims(gn["size"]), dims(pn.get("size")))
            r["nodule_size"][0] += ok
            r["nodule_size"][1] += 1
            if not ok:
                crit.append(f"kích thước nốt {gn['nodule_id']}")
            for k in FIELDS:
                if val(gn, k) is None:
                    continue
                r["nodule_" + k][1] += 1
                r["nodule_" + k][0] += val(gn, k) == val(pn, k)
            ok = val(gn, "physician_tirads") == val(pn, "physician_tirads")
            r["physician_tirads"][0] += ok
            r["physician_tirads"][1] += 1
            if not ok:
                crit.append(f"TI-RADS bác sĩ nốt {gn['nodule_id']}")
            r["e2e_tr"][1] += 1
            r["e2e_tr"][0] += bool(pn) and e2e_level(pn) == val(gn, "physician_tirads")
            if pn:
                r["constraint_ok"][1] += 1
                r["constraint_ok"][0] += not (broken(pn) - broken(gn))
    p_lymph = pred.get("lymph_nodes") if isinstance(pred.get("lymph_nodes"), dict) else {}
    for side in ("right", "left"):
        g_imp = gold["lymph_nodes"][side]["impression"]
        p_side = p_lymph.get(side) if isinstance(p_lymph.get(side), dict) else {}
        p_imp = p_side.get("impression")
        if g_imp is not None:
            r["lymph_impression"][1] += 1
            r["lymph_impression"][0] += p_imp == g_imp
        # critical: the report would add or drop a lymph-node FNA recommendation
        r["lymph_fna"][1] += 1
        ok = (g_imp in LYMPH_FNA) == (p_imp in LYMPH_FNA)
        r["lymph_fna"][0] += ok
        if not ok:
            crit.append(f"hạch {side} cần FNA: gold {g_imp} / pred {p_imp}")
    for k, (a, b) in score_slots(gold, pred).items():
        r[k][0] += a
        r[k][1] += b
    return r, crit


def wilson(k: int, n: int, z: float = 1.96) -> str:
    """95% Wilson interval for a proportion."""
    if not n:
        return ""
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return f"{max(0, c - h):.3f}-{min(1, c + h):.3f}"


def pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(q * len(xs)))], 2) if xs else 0.0


def main() -> None:
    gold = {c["id"]: c for c in map(json.loads, CASES.read_text("utf-8").splitlines())}
    meta = {m["tag"]: m for m in json.loads(MODELS.read_text("utf-8"))} if MODELS.exists() else {}
    summary, per_case = [], []
    for path in sorted(PRED_DIR.glob("*.jsonl")):
        records = [json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip()]
        # latest record per case; cases whose latest run failed for infrastructure reasons
        # (Ollama stopped) are not the model's result and are left out until rerun
        latest = {r["id"]: r for r in records}
        preds = [r for r in latest.values() if is_final(r)]
        if not preds:
            continue
        model, layer = preds[0]["model"], preds[0]["layer"]
        prompt = preds[0].get("prompt", "")
        expected = len(expected_cases(layer))
        tot: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        ok_n, lat, tps = 0, [], []
        for p in preds:
            g = gold[p["id"]]
            r, crit = score_case(g["gold"], p.get("output") or "")
            for k, (a, b) in r.items():
                tot[k][0] += a
                tot[k][1] += b
            ok_n += not crit
            lat.append(p["latency_s"])
            if p.get("output_tokens") and p.get("gen_s"):
                tps.append(p["output_tokens"] / p["gen_s"])
            per_case.append(
                {
                    "model": model,
                    "layer": layer,
                    "prompt": prompt,
                    "id": p["id"],
                    "type": g["type"],
                    "ok": not crit,
                    "latency_s": p["latency_s"],
                    "critical_errors": " | ".join(crit) or p.get("error") or "",
                }
            )
        last = preds[-1]
        n = len(preds)
        row = {
            "model": model,
            "family": meta.get(model, {}).get("family", ""),
            "params": last.get("params") or meta.get(model, {}).get("params", ""),
            "quant": last.get("quant", ""),
            "layer": layer,
            "prompt": prompt,
            "digest": (last.get("digest") or "")[:12],
            "n": n,
            "expected": expected,
            "complete": n == expected,
            "case_ok": round(ok_n / n, 4),
            "case_ok_ci": wilson(ok_n, n),
        }
        for k in (
            "json_valid",
            "lobe_size",
            "nodule_count",
            "nodule_size",
            "physician_tirads",
            "e2e_tr",
            "constraint_ok",
            "lymph_fna",
            "lymph_impression",
            "echotexture",
            *("nodule_" + f for f in FIELDS),
            *SLOT_SCORES,
        ):
            a, b = tot.get(k, [0, 0])
            row[k] = round(a / b, 4) if b else ""
        row.update(
            latency_p50_s=pct(lat, 0.5),
            latency_p95_s=pct(lat, 0.95),
            tok_s=round(statistics.median(tps), 1) if tps else "",
            vram_mb=last.get("vram_mb", ""),
            size_mb=last.get("size_mb", ""),
        )
        summary.append(row)
    summary.sort(key=lambda r: (r["prompt"], r["layer"], -r["case_ok"], r["latency_p50_s"]))
    prompts = {r["prompt"] for r in summary}
    if len(prompts) > 1:
        print(f"WARNING: several prompt versions {sorted(prompts)}; compare rows of one only")
    partial = [
        f"{r['model']} {r['layer']} {r['n']}/{r['expected']}" for r in summary if not r["complete"]
    ]
    if partial:
        print("WARNING: incomplete runs, not comparable yet: " + "; ".join(partial))
    RES_DIR.mkdir(parents=True, exist_ok=True)
    for name, rows in (("summary.csv", summary), ("per_case.csv", per_case)):
        if rows:
            with (RES_DIR / name).open("w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
    (RES_DIR / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    cols = (
        "model",
        "layer",
        "prompt",
        "n",
        "case_ok",
        "json_valid",
        "nodule_size",
        "physician_tirads",
        "e2e_tr",
        "constraint_ok",
        "unsupported",
        "omitted",
        "latency_p50_s",
        "vram_mb",
    )
    print("  ".join(f"{c:>14}" for c in cols))
    for r in summary:
        print("  ".join(f"{r[c]!s:>14}" for c in cols))


if __name__ == "__main__":
    main()
