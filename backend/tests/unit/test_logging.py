import json
import logging
from datetime import UTC, datetime, timedelta

from app.core.logging import _JsonFormatter


def test_log_line_is_json_with_a_utc_timestamp_first() -> None:
    record = logging.LogRecord("app.test", logging.INFO, __file__, 1, "SLM %s", ("ok",), None)
    line = _JsonFormatter().format(record)
    payload = json.loads(line)
    assert next(iter(payload)) == "ts"
    ts = datetime.fromisoformat(payload["ts"])
    assert ts.utcoffset() == timedelta(0)
    assert len(payload["ts"].split(".")[1]) == len("123+00:00")  # milliseconds, not micro
    assert abs(ts.timestamp() - record.created) < 0.001
    assert abs(ts - datetime.now(UTC)) < timedelta(seconds=5)
    assert payload["message"] == "SLM ok" and payload["logger"] == "app.test"
