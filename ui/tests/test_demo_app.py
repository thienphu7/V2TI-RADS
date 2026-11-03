"""Interaction checks for default and stepwise one-click presentation modes."""

from streamlit.testing.v1 import AppTest


def test_default_mode_renders_one_click_prototype():
    """The default path exposes the shared simulated recording workflow."""
    app = AppTest.from_file("../app.py", default_timeout=15).run()
    assert not app.exception
    assert app.session_state["listening"].scenario == "A"
    assert not app.session_state["staged_mode"]
    assert "demo" not in app.session_state


def test_stepwise_control_selects_scenario_without_opening_legacy_flow():
    """Changing scenario resets a session but retains the one-click interface."""
    app = AppTest.from_file("../app.py", default_timeout=15).run()
    app.toggle(key="staged_mode").set_value(True).run()
    assert not app.exception
    assert app.selectbox(key="listening_scenario").value == "A"
    assert app.session_state["listening"].scenario == "A"
    app.selectbox(key="listening_scenario").set_value("B").run()
    assert not app.exception
    assert app.session_state["listening"].scenario == "B"
    assert "demo" not in app.session_state


def test_legacy_session_state_recovers_after_scenario_field_is_added():
    """A hot-reloaded app replaces sessions created before the scenario field existed."""
    app = AppTest.from_file("../app.py", default_timeout=15).run()
    del app.session_state["listening"].scenario
    app.run()
    assert not app.exception
    assert app.session_state["listening"].scenario == "A"


def test_rerun_refreshes_stale_renderers_without_losing_report():
    """An update replaces cached old call signatures and preserves physician edits."""
    import ui.benchmark as benchmark
    import ui.prototype as prototype

    app = AppTest.from_file("../app.py", default_timeout=15).run()
    original_id = app.session_state["listening"].report.session_id
    app.session_state["listening"].report.notice = "saved edit marker"
    benchmark.render_case = lambda case: None
    prototype.render = lambda: None
    app.run()
    assert not app.exception
    assert app.session_state["listening"].report.session_id == original_id
    assert app.session_state["listening"].report.notice == "saved edit marker"
    next(t for t in app.toggle if t.label == "Dùng mẫu lời đọc benchmark").set_value(True).run()
    assert not app.exception
    assert app.session_state["listening"].benchmark_id == "SYN-001"
