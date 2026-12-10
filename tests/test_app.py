"""Smoke test: the whole page renders from the cached data, with no network or key."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def test_app_renders_without_errors(monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "")
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception
    assert app.title[0].value == "FOMC Redline"
    assert len(app.tabs) == 3


def test_selecting_a_meeting_shows_its_changes(monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "")
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.selectbox[0].select("20240918").run()
    assert not app.exception
    assert not app.warning  # cached scores exist, so no "scores unavailable" warning
