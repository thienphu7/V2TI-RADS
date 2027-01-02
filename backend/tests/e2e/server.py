"""The real app for the browser tests (ui/e2e), with speech and LLM that need no model.

Speech is a tone per line (tones.py), played by the browser test.

  python backend/tests/e2e/server.py --port 8100 --db e2e.db [--slm-delay 0.3]
"""

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))

import uvicorn  # noqa: E402

from app.adapters.slm.fake import FakeSlmClient  # noqa: E402
from app.adapters.storage import migrations  # noqa: E402
from app.adapters.storage.sql import SqlStore  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.schemas.asr import EngineMode  # noqa: E402
from app.services.asr_engines import AsrEngineManager, EngineSlot  # noqa: E402
from tests.contract.test_rads_contract import SAMPLES  # noqa: E402
from tests.e2e.tones import ToneAsr, ToneCloud  # noqa: E402


def _said(**values: Any) -> dict[str, Any]:
    return {k: {"value": v, "quote": None} for k, v in values.items()}


LUNG_ANSWER = {
    "schema_version": "0.1",
    "fields": _said(**{"exam.comparison": "none", "lungs.nodule_count": "single"}),
    "nodules": [
        {
            "quote": None,
            "fields": _said(
                lobe="right_upper",
                attenuation="solid",
                size={"long_mm": 9, "short_mm": 7},
                evolution="baseline",
            ),
        }
    ],
}


# the systems made from a form pack, by words of their line in SAMPLES; the first found answers
PACKS = {
    "vùng ngoại vi": "pirads-2-1",
    "buồng trứng": "orads-us-2022",
    "hạ phân thùy": "lirads-ctmr-2018",
    "mật độ c": "birads-mg-2025",
    "vú phải": "birads-us-2025",
}


def tirads_answer(text: str) -> dict[str, Any]:
    """What a reader that makes no mistake returns for the thyroid lines of LINES."""
    answer: dict[str, Any] = {"schema_version": "1.3", "nodules": []}
    if "nhân đặc" in text:
        nodule: dict[str, Any] = {
            "nodule_id": 1,
            "location": {"lobe": "right", "segment": "middle"},
            "size": {"length_mm": 12, "width_mm": 11, "ap_mm": 9},
            "composition": {"value": "solid"},
            "echogenicity": {"value": "hypoechoic"},
        }
        for words, key, value in (
            ("trục song song", "shape", "wider_than_tall"),
            ("bờ đều", "margin", "smooth"),
            ("vi vôi hóa", "echogenic_foci", ["punctate_echogenic_foci"]),
        ):
            if words in text:
                nodule[key] = {"value": value}
        answer["nodules"].append(nodule)
    return answer


class ReadingSlm(FakeSlmClient):
    """Answers from the words of the dictation, after ``delay_s``."""

    def __init__(self, delay_s: float) -> None:
        super().__init__(model="e2e-llm")
        self._delay_s = delay_s

    async def complete_json(
        self,
        messages: Sequence[Mapping[str, str]],
        schema: Mapping[str, Any],
        options: Mapping[str, int | float],
    ) -> str:
        await asyncio.sleep(self._delay_s)
        text = messages[-1]["content"].lower()
        for words, form in PACKS.items():
            if words in text:
                return json.dumps(SAMPLES[form].answer)
        return json.dumps(LUNG_ANSWER if "phổi" in text else tirads_answer(text))


def main() -> None:
    """Migrate the database file and serve the built UI and the API."""
    args = argparse.ArgumentParser()
    args.add_argument("--port", type=int, required=True)
    args.add_argument("--db", required=True)
    args.add_argument("--slm-delay", type=float, default=0.2)
    opts = args.parse_args()
    settings = Settings(
        _env_file=None,
        env="dev",
        slm_backend="off",
        slm_debounce_s=0.1,
        forms=",".join(["tirads-acr-2017", "lungrads-2022", *PACKS.values()]),
        forms_dir=str(ROOT / "data" / "forms"),
        ontology_path=str(ROOT / "data/forms/tirads-acr-2017/ontology.yaml"),
        templates_dir=str(ROOT / "data" / "templates"),
        ui_dir=os.environ.get("E2E_UI_DIR") or str(ROOT / "ui" / "dist"),
        auth_scrypt_n=2**4,
        log_level="WARNING",
    )
    store = SqlStore.from_url(f"sqlite:///{Path(opts.db).resolve().as_posix()}")
    migrations.upgrade(store.engine)
    engines = AsrEngineManager(
        [
            EngineSlot(EngineMode.FAST, "Nhanh", "e2e", "CPU", ToneAsr),
            EngineSlot(EngineMode.ACCURATE, "Tối ưu", "e2e", "API", ToneCloud, cloud=True),
        ],
        EngineMode.FAST,
    )
    app = create_app(settings, store, engines, ReadingSlm(opts.slm_delay))
    uvicorn.run(app, host="127.0.0.1", port=opts.port, log_level="warning", ws_max_size=2**24)


if __name__ == "__main__":
    main()
