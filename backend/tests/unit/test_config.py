from pathlib import Path

from app.core.config import legacy_prefix_values, legacy_slm_keys


def test_old_llm_keys_are_reported_from_env_and_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# SLM\nV2T_LLM_MODEL=qwen3.5:4b\nV2T_SLM_BACKEND=ollama\n", encoding="utf-8"
    )
    found = legacy_slm_keys({"V2R_LLM_BACKEND": "ollama", "PATH": "x"}, env_file)
    assert found == ["V2R_LLM_BACKEND", "V2T_LLM_MODEL"]


def test_no_report_without_old_keys(tmp_path: Path) -> None:
    assert legacy_slm_keys({"V2R_SLM_MODEL": "x"}, tmp_path / "missing.env") == []


def test_old_prefix_values_still_count_unless_the_new_name_is_set(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "V2T_SLM_MODEL=old-file\nV2T_ASR_MODES=cloud\nV2R_ASR_MODES=fast\n# V2T_ENV=prod\n",
        encoding="utf-8",
    )
    values = legacy_prefix_values({"V2T_SLM_MODEL": "old-env", "V2T_LOG_LEVEL": "DEBUG"}, env_file)
    # the environment wins over .env; a V2R_ twin wins over its V2T_ name; comments are ignored
    assert values == {"slm_model": "old-env", "log_level": "DEBUG"}


def test_get_settings_reads_the_old_prefix(monkeypatch, tmp_path: Path) -> None:
    from app.core.config import get_settings

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("V2T_SLM_MODEL", "legacy-model")
    get_settings.cache_clear()
    try:
        assert get_settings().slm_model == "legacy-model"
    finally:
        get_settings.cache_clear()
