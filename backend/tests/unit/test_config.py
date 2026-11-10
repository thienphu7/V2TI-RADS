from pathlib import Path

from app.core.config import legacy_slm_keys


def test_old_llm_keys_are_reported_from_env_and_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# SLM\nV2T_LLM_MODEL=qwen3.5:4b\nV2T_SLM_BACKEND=ollama\n", encoding="utf-8"
    )
    found = legacy_slm_keys({"V2T_LLM_BACKEND": "ollama", "PATH": "x"}, env_file)
    assert found == ["V2T_LLM_BACKEND", "V2T_LLM_MODEL"]


def test_no_report_without_old_keys(tmp_path: Path) -> None:
    assert legacy_slm_keys({"V2T_SLM_MODEL": "x"}, tmp_path / "missing.env") == []
