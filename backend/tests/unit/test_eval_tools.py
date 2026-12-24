"""The evaluation tools measure what they claim (eval/asr, eval/slm).

Every report-quality number the owner decides on comes from these scripts, so a script that
silently drops recordings, scores few-shot examples as test cases, or cannot see an invented
value is a wrong number, not a cosmetic bug.
"""

import argparse
import array
import asyncio
import copy
import importlib.util
import json
import random
from pathlib import Path
from types import ModuleType

import pytest

from app.forms.tirads import get_ontology

ROOT = Path(__file__).resolve().parents[3]
CASES = [
    json.loads(x)
    for x in (ROOT / "eval/slm/data/cases.jsonl").read_text("utf-8").splitlines()
    if x.strip()
]
BY_ID = {c["id"]: c for c in CASES}
SR = 16000


def _load(name: str, rel: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def score() -> ModuleType:
    return _load("eval_slm_score", "eval/slm/score.py")


def _gold(min_nodules: int) -> dict:
    case = next(
        c for c in CASES if c["split"] == "test" and len(c["gold"]["nodules"]) >= min_nodules
    )
    return copy.deepcopy(case["gold"])


def _null_field(nodule: dict) -> str:
    """A choice field the physician did not dictate for this nodule."""
    return next(
        f
        for f in ("predominant", "definition", "shape", "margin", "composition")
        if (nodule.get(f) or {}).get("value") is None
    )


def _filled_slots(nodule: dict) -> int:
    """Values a report would show for this nodule (features, size, segment, dictated level)."""
    keys = ("composition", "predominant", "echogenicity", "shape", "margin", "definition")
    n = sum((nodule.get(k) or {}).get("value") is not None for k in keys)
    n += bool((nodule.get("echogenic_foci") or {}).get("value"))
    n += (nodule.get("physician_tirads") or {}).get("value") is not None
    n += (nodule.get("location") or {}).get("segment") is not None
    n += any(
        isinstance((nodule.get("size") or {}).get(k), int | float)
        for k in ("length_mm", "width_mm", "ap_mm")
    )
    return n


# -- invented and missing values ---------------------------------------------------------------


def test_the_gold_answer_has_nothing_unsupported_omitted_or_wrong(score: ModuleType) -> None:
    gold = _gold(2)
    r, crit = score.score_case(gold, json.dumps(gold, ensure_ascii=False))
    assert crit == []
    assert r["unsupported"][0] == 0 and r["omitted"][0] == 0 and r["wrong"][0] == 0
    assert r["slot_precision"][0] == r["slot_precision"][1] > 0
    assert r["slot_recall"][0] == r["slot_recall"][1] > 0
    assert r["phantom_nodules"] == [0, len(gold["nodules"])]
    assert r["dropped_nodules"] == [0, len(gold["nodules"])]


def test_a_value_given_where_nothing_was_dictated_counts_as_unsupported(score: ModuleType) -> None:
    gold = _gold(1)
    pred = copy.deepcopy(gold)
    field = _null_field(gold["nodules"][0])
    value = next(iter(get_ontology().field(f"nodule.{field}").values))
    pred["nodules"][0][field] = {"value": value, "evidence": None}
    r, crit = score.score_case(gold, json.dumps(pred, ensure_ascii=False))
    assert r["unsupported"][0] == 1
    assert r["omitted"][0] == 0
    # the case-level check does not see it, which is why the rate is needed
    assert crit == []


def test_a_dictated_value_left_empty_counts_as_omitted(score: ModuleType) -> None:
    gold = _gold(1)
    pred = copy.deepcopy(gold)
    assert gold["nodules"][0]["composition"]["value"] is not None
    pred["nodules"][0]["composition"]["value"] = None
    r, _ = score.score_case(gold, json.dumps(pred, ensure_ascii=False))
    assert r["omitted"][0] == 1
    assert r["unsupported"][0] == 0


def test_an_extra_nodule_is_a_phantom_and_its_values_are_unsupported(score: ModuleType) -> None:
    gold = _gold(1)
    pred = copy.deepcopy(gold)
    extra = copy.deepcopy(gold["nodules"][0])
    extra["nodule_id"] = len(pred["nodules"]) + 1
    extra["size"] = {"length_mm": 41.0, "width_mm": 37.0, "ap_mm": 33.0, "evidence": None}
    pred["nodules"].append(extra)
    r, _ = score.score_case(gold, json.dumps(pred, ensure_ascii=False))
    assert r["phantom_nodules"] == [1, len(pred["nodules"])]
    assert r["unsupported"][0] == _filled_slots(extra)


def test_a_nodule_placed_in_the_isthmus_is_not_invisible(score: ModuleType) -> None:
    gold = _gold(1)
    assert all(n["location"]["lobe"] in ("right", "left") for n in gold["nodules"])
    pred = copy.deepcopy(gold)
    extra = copy.deepcopy(gold["nodules"][0])
    extra["nodule_id"] = len(pred["nodules"]) + 1
    extra["location"] = {"lobe": "isthmus", "segment": None, "evidence": None}
    pred["nodules"].append(extra)
    r, _ = score.score_case(gold, json.dumps(pred, ensure_ascii=False))
    assert r["phantom_nodules"][0] == 1
    assert r["unsupported"][0] > 0


def test_a_missing_nodule_is_dropped_and_its_values_are_omitted(score: ModuleType) -> None:
    gold = _gold(2)
    pred = copy.deepcopy(gold)
    gone = pred["nodules"].pop()
    r, _ = score.score_case(gold, json.dumps(pred, ensure_ascii=False))
    assert r["dropped_nodules"] == [1, len(gold["nodules"])]
    assert r["omitted"][0] == _filled_slots(gone)


def test_every_filled_value_is_correct_wrong_or_unsupported(score: ModuleType) -> None:
    gold = _gold(2)
    pred = copy.deepcopy(gold)
    field = _null_field(gold["nodules"][0])
    pred["nodules"][0][field] = {
        "value": next(iter(get_ontology().field(f"nodule.{field}").values)),
        "evidence": None,
    }
    pred["nodules"][1]["echogenicity"]["value"] = (
        "anechoic" if gold["nodules"][1]["echogenicity"]["value"] != "anechoic" else "isoechoic"
    )
    assert gold["gland"]["echotexture"] is not None
    pred["gland"]["echotexture"] = None
    r, _ = score.score_case(gold, json.dumps(pred, ensure_ascii=False))
    correct, filled = r["slot_precision"]
    assert r["unsupported"][1] == r["wrong"][1] == filled
    assert correct + r["wrong"][0] + r["unsupported"][0] == filled
    assert r["wrong"][0] == 1 and r["unsupported"][0] == 1
    assert r["omitted"][0] == 1


def test_found_nodules_lists_the_gold_nodules_read_with_their_size(score: ModuleType) -> None:
    gold = _gold(2)
    pred = copy.deepcopy(gold)
    gone = pred["nodules"].pop()
    found = score.found_nodules(gold, json.dumps(pred, ensure_ascii=False))
    assert gone["nodule_id"] not in found
    assert found == {n["nodule_id"] for n in pred["nodules"]}


def _nodule(nid: int, segment: str | None, *size: float) -> dict:
    axes = dict(zip(("length_mm", "width_mm", "ap_mm"), size, strict=False))
    return {"nodule_id": nid, "location": {"lobe": "right", "segment": segment}, "size": axes}


def _paired_ids(pairs: list) -> list[int | None]:
    """For each gold nodule, the id of the answer nodule paired with it."""
    return [None if p is None else p["nodule_id"] for _, p in pairs]


def test_a_misread_size_does_not_swap_two_nodules(score: ModuleType) -> None:
    gold = [_nodule(1, "upper", 3.1, 4.2, 3.1), _nodule(2, "upper", 2.9, 3.0, 2.8)]
    # nodule 1 read as 3.1 x 4.2 x 7.3: by size alone it is closer to gold 2 than to gold 1
    pred = [_nodule(1, "upper", 3.1, 4.2, 7.3), _nodule(2, "upper", 2.9, 3.0, 2.8)]
    assert _paired_ids(score.match(gold, pred)) == [1, 2]
    r, crit = score.score_case(_case(gold), json.dumps(_case(pred)))
    assert r["nodule_size"] == [1, 2]
    assert "kích thước nốt 1" in crit and "kích thước nốt 2" not in crit


def test_a_size_read_with_two_dimensions_pairs_with_its_three_dimension_gold(
    score: ModuleType,
) -> None:
    gold = [_nodule(1, None, 3.6, 5.0, 5.0), _nodule(2, None, 9.3, 7.2, 7.0)]
    pred = [_nodule(1, None, 3.6, 5.0), _nodule(2, None, 9.3, 7.2, 7.0)]
    assert _paired_ids(score.match(gold, pred)) == [1, 2]
    assert score.size_cost((3.6, 5.0), (3.6, 5.0, 5.0)) == score.DIM_COST


def test_a_missed_nodule_leaves_its_own_gold_unpaired(score: ModuleType) -> None:
    gold = [_nodule(1, "upper", 5, 4, 3), _nodule(2, "middle", 12, 10, 8)]
    gold.append(_nodule(3, "lower", 25, 20, 15))
    pred = [_nodule(1, "upper", 5, 4, 3), _nodule(3, "lower", 25, 20, 15)]
    pairs, phantoms = score._match(gold, pred)
    assert _paired_ids(pairs) == [1, None, 3] and phantoms == []


def test_an_extra_nodule_is_left_out_of_the_pairs(score: ModuleType) -> None:
    gold = [_nodule(1, "upper", 5, 4, 3), _nodule(3, "lower", 25, 20, 15)]
    pred = [_nodule(1, "upper", 5, 4, 3), _nodule(2, "middle", 12, 10, 8)]
    pred.append(_nodule(3, "lower", 25, 20, 15))
    pairs, phantoms = score._match(gold, pred)
    assert _paired_ids(pairs) == [1, 3] and [p["nodule_id"] for p in phantoms] == [2]


def test_exact_sizes_outweigh_two_misread_segments_when_a_nodule_is_missed(
    score: ModuleType,
) -> None:
    gold = [_nodule(1, "lower", 19.1, 22.3, 29.4), _nodule(2, "upper", 5.9, 6.6, 7.8)]
    gold += [_nodule(3, "lower", 4.5, 6.7, 7.4), _nodule(4, "upper", 5.3)]
    pred = [_nodule(1, "lower", 19.1, 22.3, 29.4), _nodule(2, "lower", 5.9, 6.6, 7.8)]
    pred.append(_nodule(3, "upper", 4.5, 6.7, 7.4))
    assert _paired_ids(score.match(gold, pred)) == [1, 2, 3, None]


def test_nodules_listed_in_another_order_are_still_paired_by_size_and_segment(
    score: ModuleType,
) -> None:
    gold = [_nodule(1, "upper", 5, 4, 3), _nodule(2, "lower", 25, 20, 15)]
    pred = [gold[1], gold[0]]
    assert _paired_ids(score.match(gold, pred)) == [1, 2]


def _case(nodules: list[dict]) -> dict:
    """A gold or answer extraction holding only these right-lobe nodules."""
    gold = copy.deepcopy(_gold(1))
    gold["nodules"] = copy.deepcopy(nodules)
    for n in gold["nodules"]:
        n["size"] = {"length_mm": None, "width_mm": None, "ap_mm": None, **n["size"]}
    return gold


# -- the app's cut of a recording -------------------------------------------------------------


def _bursts(pattern: list[tuple[str, float]]) -> bytes:
    """PCM16 of silence and loud noise bursts (the energy VAD hears a burst as speech)."""
    rng = random.Random(0)
    samples = array.array("h")
    for kind, seconds in pattern:
        n = int(seconds * SR)
        if kind == "quiet":
            samples.extend([0] * n)
        else:
            samples.extend(
                max(-32768, min(32767, int(rng.gauss(0, 0.1) * 32767))) for _ in range(n)
            )
    return samples.tobytes()


def test_app_cut_keeps_the_utterances_the_app_would_decode() -> None:
    seg = _load("eval_segment_app", "eval/asr/segment_app.py")
    pcm = _bursts([("quiet", 0.5), ("loud", 1.5), ("quiet", 1.5), ("loud", 1.5), ("quiet", 1.2)])
    utts = asyncio.run(seg._utterances(pcm, 800, "energy", False))
    assert len(utts) == 2


def _cut_args(tmp_path: Path, pcm: bytes) -> argparse.Namespace:
    seg = _load("eval_segment_app", "eval/asr/segment_app.py")
    raw = tmp_path / "raw"
    raw.mkdir()
    seg._write(raw / "SYN-T01.wav", pcm)
    manifest = tmp_path / "manifest.jsonl"
    row = {"id": "SYN-T01", "type": "test", "duration": len(pcm) / SR / 2, "reference": "x"}
    manifest.write_text(json.dumps(row) + "\n", encoding="utf-8")
    return argparse.Namespace(
        raw_dir=str(raw),
        manifest=str(manifest),
        out=str(tmp_path / "out"),
        end_silence_ms=800,
        detector="energy",
        gate=False,
        noise="none",
    )


def test_app_cut_writes_the_utterances_of_each_recording(tmp_path: Path) -> None:
    seg = _load("eval_segment_app", "eval/asr/segment_app.py")
    pcm = _bursts([("quiet", 0.5), ("loud", 1.5), ("quiet", 1.5), ("loud", 1.5), ("quiet", 1.2)])
    seg.cut(_cut_args(tmp_path, pcm))
    rows = (tmp_path / "out" / "manifest.jsonl").read_text("utf-8").splitlines()
    assert len(json.loads(rows[0])["segments"]) == 2


def test_app_cut_stops_on_a_recording_without_any_utterance(tmp_path: Path) -> None:
    seg = _load("eval_segment_app", "eval/asr/segment_app.py")
    with pytest.raises(SystemExit, match="SYN-T01"):
        seg.cut(_cut_args(tmp_path, _bursts([("quiet", 3.0)])))


# -- which cases are scored --------------------------------------------------------------------


def test_downstream_scores_test_cases_unless_few_shot_cases_are_asked_for() -> None:
    ds = _load("eval_downstream", "eval/asr/downstream.py")
    few = next(c["id"] for c in CASES if c["split"] == "fewshot" and c.get("asr"))
    test = next(c["id"] for c in CASES if c["split"] == "test" and c.get("asr"))
    kept, left_out = ds.split_ids(BY_ID, [few, test], include_fewshot=False)
    assert kept == [test] and left_out == [few]
    kept, left_out = ds.split_ids(BY_ID, [few, test], include_fewshot=True)
    assert kept == [few, test] and left_out == []
