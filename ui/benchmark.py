"""Read synthetic benchmark dictation and reference reports without clinical inference."""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class BenchmarkCase:
    """An original synthetic dictation paired with an unreviewed reference report."""

    case_id: str
    category: str
    transcript: str
    reference: str


@lru_cache(maxsize=1)
def load_cases() -> dict[str, BenchmarkCase]:
    """Load the repository dataset, preserving its original Unicode text."""
    path = (
        Path(__file__).resolve().parents[1]
        / "docs-cuong/docs/synthetic_tuyen_giap_benchmark"
        / "synthetic_tuyen_giap_benchmark/data/synthetic_all.jsonl"
    )
    cases = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.strip():
            row = json.loads(line)
            cases[row["id"]] = BenchmarkCase(row["id"], row["type"], row["input"], row["output"])
    return cases


def render_case(case: BenchmarkCase, scenario: str = "A", staged: bool = False) -> None:
    """Use the same recording, revision, editor and export workflow as the prototype."""
    from ui.prototype import render

    render(scenario=scenario, staged=staged, benchmark_id=case.case_id)


def benchmark_segments(case: BenchmarkCase) -> list[tuple[str, dict[str, str]]]:
    """Map explicit synthetic dictation phrases to fields without filling template defaults."""
    import re

    segments: list[tuple[str, dict[str, str]]] = []
    nodule = 0
    conclusion = False
    for line in case.transcript.splitlines():
        if not line.strip():
            continue
        values: dict[str, str] = {}
        text = line.lower()
        if "kết luận" in text:
            conclusion = True
        if conclusion:
            values["conclusion"] = (
                "\n".join([v["conclusion"] for _, v in segments if "conclusion" in v] + [line])
                if not any("conclusion" in v for _, v in segments)
                else (
                    next(v["conclusion"] for _, v in reversed(segments) if "conclusion" in v)
                    + "\n"
                    + line
                )
            )
        elif "có nhân" in text or "có nang" in text:
            nodule += 1
            values[f"N{nodule}.location"] = line.split("có ")[0].strip()
        elif not nodule and "thùy" in text:
            values["right_lobe" if "phải" in text else "left_lobe"] = line
        elif "hạch" in text:
            values["lymph_nodes"] = line
        if nodule and not conclusion:
            prefix = f"N{nodule}."
            for field, phrases in {
                "composition": ["hỗn hợp", "đặc", "nang"],
                "echogenicity": ["rất giảm âm", "giảm âm", "đồng âm", "tăng âm"],
                "margin": ["không đều", "bờ đều"],
                "shape": ["song song", "vuông góc"],
                "echogenic_foci": [
                    "không có vi vôi hóa",
                    "không vôi hóa",
                    "vôi hóa thô",
                    "tăng âm lấm tấm",
                ],
            }.items():
                match = next((phrase for phrase in phrases if phrase in text), None)
                if match:
                    values[prefix + field] = match
            classification = re.findall(r"(?:tirads|ti-rát|t)\s*([1-5])", text)
            if classification:
                values[prefix + "dictated_classification"] = "TR" + classification[-1]
            if "kt " in text or "kích thước" in text or re.match(r"^\d", text):
                measurements = re.split(r"(?:tirads|ti-rát|t)\s*[1-5]", text)[0]
                normalized = re.sub(r"(\d)\s*(?:chấm|phẩy)\s*(\d)", r"\1.\2", measurements)
                numbers = re.findall(r"\d+(?:\.\d+)?", normalized)
                if len(numbers) >= 3:
                    values[prefix + "size_mm"] = " x ".join(numbers[:3])
        segments.append((line, values))
    return segments
