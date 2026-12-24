"""Build the SLM extraction benchmark: dictation -> gold TiradsExtraction JSON.

The synthetic generator (gen.py, seed 2026) builds every case from a structured dict and
renders both the dictation and the report from it. This script replays gen.py with the same
random sequence, captures those dicts and maps them to the project's extraction contract
(data/forms/tirads-acr-2017/schemas/tirads_extraction.schema.json), so the gold label is exact
rather than parsed back from report text. Every regenerated report is checked
against synthetic_all.jsonl.

Gold follows the contract rule "null = not dictated": only what the physician says is set.
Dimensions follow the order the physician reads them (transverse x AP x longitudinal).
Every enum is looked up in the ontology by the phrase the generator dictates (Ontology.term),
so gold, prompt, schema and normalizer share one vocabulary; a phrase the ontology does not
list stops the build.

Usage:
  uv run --with openpyxl python eval/slm/build_dataset.py \\
      --src ../dataset/synthetic_tuyen_giap_benchmark
"""

import argparse
import csv
import json
import sys
from pathlib import Path

import jsonschema
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.forms.tirads import get_ontology  # noqa: E402
from app.forms.tirads.artifacts import extraction_schema  # noqa: E402

ONTOLOGY = get_ontology()
SCHEMA = extraction_schema(ONTOLOGY)
OUT = ROOT / "eval/slm/data"
ASR_CSV = ROOT / "eval/results/asr/per_file.csv"
ASR_MODELS = ("phowhisper-large", "zipformer-30m-rnnt")  # two best WER engines

# gen.py field word -> the phrase it dictates
FOCI_PHRASE = {"none": "không vôi hóa", "thô": "vôi hóa thô", "lấm tấm": "nốt tăng âm lấm tấm"}


def term(key: str, phrase: str) -> str:
    """Ontology value for a dictated phrase."""
    return ONTOLOGY.term(key, phrase)


LOBE = {side: term("nodule.lobe", f"thùy {side}") for side in ("phải", "trái")}


def replay_generator(src: Path) -> tuple[list[dict], list[dict]]:
    """Run gen.py's generation part and capture each case's structured dict."""
    code = (src / "gen.py").read_text(encoding="utf-8")
    code = code.split("# Apply reviewed speech")[0]  # stop before any file I/O
    patches = [
        ("from speech_source import ROOT, SOURCE, protect_manual_edits\n", ""),
        ("from openpyxl import Workbook\n", ""),
        ("from openpyxl.styles import Font, PatternFill, Alignment, Border, Side\n", ""),
        # capture without consuming any random numbers
        (
            "    return [w,d,l],v\n",
            "    _CUR['lobes'].append([w,d,l]); _CUR['lobe_volumes'].append(v)\n"
            "    return [w,d,l],v\n",
        ),
        (
            "    return side,rep,sp,concl\n",
            "    _CUR['lymph']=dict(side=side,group=g,count=k,abnormal=bad,sizes=sizes)\n"
            "    return side,rep,sp,concl\n",
        ),
        (
            "    hashi = kind==",
            "    _CUR.clear(); _CUR.update(lobes=[], lobe_volumes=[], lymph=None)\n"
            "    hashi = kind==",
        ),
        (
            "    return sp,rep\n",
            "    _CASES.append(dict(_CUR, nodules=lobes, hashi=hashi, report=rep))\n"
            "    return sp,rep\n",
        ),
    ]
    for old, new in patches:
        if code.count(old) != 1:
            raise SystemExit(f"gen.py changed, patch point not found: {old!r}")
        code = code.replace(old, new)
    ns: dict = {"_CUR": {}, "_CASES": []}
    exec(compile(code, str(src / "gen.py"), "exec"), ns)
    return ns["data"], ns["_CASES"]


def nodule_gold(i: int, side: str, n: dict) -> dict:
    """One nodule dict from gen.py -> contract nodule (only dictated fields set)."""
    blank = {"value": None, "evidence": None}
    # "thùy trái 1/3 dưới sát eo có nhân": the relation is dictated with the location
    relation = n.get("extra", "").strip() or None
    loc = {
        "lobe": LOBE[side],
        "segment": term("nodule.segment", n["loc"]),
        "relation": relation,
        "evidence": None,
    }
    if n["comp"] == "nang":  # cyst: only composition, diameter and TR1 are dictated
        return {
            "nodule_id": i,
            "location": loc,
            "size": {"length_mm": n["d"], "width_mm": None, "ap_mm": None, "evidence": None},
            "volume_ml": None,
            "composition": {"value": term("nodule.composition", "nang"), "evidence": None},
            "predominant": dict(blank),
            "echogenicity": dict(blank),
            "shape": dict(blank),
            "margin": dict(blank),
            "definition": dict(blank),
            "echogenic_foci": dict(blank),
            "foci_unspecified": None,
            "physician_tirads": {"value": "TR1", "evidence": None},
            "other_description": None,
        }
    w, ap, length = n["dims"]
    return {
        "nodule_id": i,
        "location": loc,
        "size": {"length_mm": length, "width_mm": w, "ap_mm": ap, "evidence": None},
        # the number read right after the sizes, as the machine computed it
        "volume_ml": n["vol"],
        "composition": {"value": term("nodule.composition", n["comp"]), "evidence": None},
        # mixed nodules are dictated "chủ yếu (tổ chức) đặc <hồi âm>"
        "predominant": {
            "value": term("nodule.predominant", "chủ yếu tổ chức đặc")
            if n["comp"] == "hỗn hợp"
            else None,
            "evidence": None,
        },
        "echogenicity": {"value": term("nodule.echogenicity", n["echo"]), "evidence": None},
        "shape": {
            "value": term(
                "nodule.shape",
                "trục lớn vuông góc bề mặt da" if n["vertical"] else "trục lớn song song bề mặt da",
            ),
            "evidence": None,
        },
        "margin": {
            "value": term("nodule.margin", "bờ không đều" if n["irreg"] else "bờ đều"),
            "evidence": None,
        },
        # always "giới hạn rõ"
        "definition": {"value": term("nodule.definition", "giới hạn rõ"), "evidence": None},
        "echogenic_foci": {
            "value": [term("nodule.echogenic_foci", FOCI_PHRASE[n["foci"]])],
            "evidence": None,
        },
        "foci_unspecified": None,
        "physician_tirads": {"value": f"TR{n['tr']}", "evidence": None},
        "other_description": None,
    }


# "so với lần trước tăng nhẹ" is dictated after the follow-up nodule
COMPARISON = {"up": "so với lần trước tăng nhẹ", "same": "so với lần trước thay đổi không đáng kể"}


def case_gold(c: dict) -> dict:
    """Structured case -> full contract JSON."""
    (rw, rap, rl), (lw, lap, ll) = c["lobes"]
    nodules, i = [], 0
    for side in ("phải", "trái"):  # dictation order: right lobe first, then left
        for n in c["nodules"][side]:
            i += 1
            nodules.append(nodule_gold(i, side, n))
    lymph = c["lymph"]
    sides: dict[str, dict] = {s: {"impression": None, "description": None} for s in LOBE.values()}
    if lymph:
        # dictated conclusion: "cần phân biệt hạch viêm và hạch bệnh lý" / "nghĩ tới hạch viêm
        # phản ứng"; the other side is not mentioned (template text), so it stays null
        sides[LOBE[lymph["side"]]] = {
            "impression": term(
                "lymph.status",
                "cần phân biệt hạch viêm và hạch bệnh lý"
                if lymph["abnormal"]
                else "nghĩ tới hạch viêm phản ứng",
            ),
            "description": f"nhóm {lymph['group']}, {lymph['count']} hạch, "
            + " và ".join(" x ".join(f"{v:g}" for v in s) for s in lymph["sizes"])
            + " mm",
        }
    rv, lv = c["lobe_volumes"]
    follow_up = [n["fu"] for side in c["nodules"].values() for n in side if n.get("fu")]
    gold = {
        "schema_version": ONTOLOGY.extraction_schema_version,
        "gland": {
            "right_lobe": {"length_mm": rl, "width_mm": rw, "ap_mm": rap},
            "left_lobe": {"length_mm": ll, "width_mm": lw, "ap_mm": lap},
            # "thùy phải 21 12 60 7 chấm 9": the fourth number is the machine's volume
            "right_lobe_volume_ml": rv,
            "left_lobe_volume_ml": lv,
            "isthmus_thickness_mm": None,
            # always dictated "nhu mô (hai thùy) giảm âm không đồng nhất"
            "echotexture": term("gland.echotexture", "nhu mô hai thùy giảm âm không đồng nhất")
            if c["hashi"]
            else None,
            "vascularity": None,
            "moves_on_swallowing": None,  # a template sentence, never dictated
        },
        "nodules": nodules,
        "non_mass_lesions": [],
        "lymph_nodes": {**sides, "unsided_description": None},
        "comparison": COMPARISON[follow_up[0]] if follow_up else None,
        "postop": {"procedure": None, "remnant": None, "bed": None},
        "other_findings": None,
        "physician_impression": None,
    }
    jsonschema.validate(gold, SCHEMA)
    return gold


def read_speech(xlsx: Path) -> dict[str, str]:
    """Columns 'Mã ca' -> 'Lời bác sĩ nói' of the reviewed workbook."""
    wb = load_workbook(xlsx, read_only=True)
    rows = wb["Synthetic"].iter_rows(values_only=True)
    head = list(next(rows))
    i, t = head.index("Mã ca"), head.index("Lời bác sĩ nói")
    out = {r[i]: r[t] for r in rows if r[i]}
    wb.close()
    return out


def read_asr() -> dict[str, dict[str, str]]:
    """ASR transcripts of the recorded cases, per engine."""
    out: dict[str, dict[str, str]] = {}
    if not ASR_CSV.exists():
        return out
    with ASR_CSV.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["model"] in ASR_MODELS:
                out.setdefault(r["id"], {})[r["model"]] = r["hyp_norm"]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, required=True, help="synthetic_tuyen_giap_benchmark dir")
    a = ap.parse_args()
    sys.path.insert(0, str(a.src))
    data, cases = replay_generator(a.src)
    published = {
        d["id"]: d
        for d in map(json.loads, (a.src / "data/synthetic_all.jsonl").open(encoding="utf-8"))
    }
    few = {json.loads(x)["id"] for x in (a.src / "data/fewshot.jsonl").open(encoding="utf-8")}
    speech = read_speech(a.src / "data/synthetic_all.xlsx")
    asr = read_asr()
    if len(data) != len(cases) or len(data) != len(published):
        raise SystemExit(f"case count mismatch: {len(data)} / {len(cases)} / {len(published)}")
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for d, c in zip(data, cases, strict=True):
        cid = d["ma_ca"]
        if c["report"] != published[cid]["output"]:
            raise SystemExit(f"{cid}: replayed report differs from synthetic_all.jsonl")
        rows.append(
            {
                "id": cid,
                "type": d["mau"],
                "split": "fewshot" if cid in few else "test",
                "input": speech[cid],
                "asr": asr.get(cid, {}),
                "gold": case_gold(c),
            }
        )
    with (OUT / "cases.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    n_test = sum(r["split"] == "test" for r in rows)
    n_asr = sum(bool(r["asr"]) and r["split"] == "test" for r in rows)
    print(f"{len(rows)} cases ({n_test} test, {n_asr} test with ASR) -> {OUT / 'cases.jsonl'}")


if __name__ == "__main__":
    main()
