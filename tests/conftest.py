"""Shared test fixtures."""

import pytest

from make_files import write_company_files, write_exports
from pce.settings import NAMES


@pytest.fixture
def source_folders(tmp_path):
    """The tiny made-up data set from make_files.py, as (exports folder, company files folder)."""
    exports = write_exports(tmp_path / "exports")
    company = write_company_files(tmp_path / "company_files")
    return exports, company


@pytest.fixture(autouse=True)
def own_settings(monkeypatch, tmp_path):
    """Tests never see the developer's settings: no setting comes from the environment, and the
    data folder (settings.json, answers, run log) is a temporary one instead of %APPDATA%."""
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PCE_DATA_DIR", str(tmp_path / "appdata"))


@pytest.fixture(autouse=True)
def no_ai_service(monkeypatch):
    """Tests never call the AI service: no key is set, and a call that gets through fails the test."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to call the real AI service")

    monkeypatch.setattr("pce.llm.ask_openai", refuse)
    monkeypatch.setattr("pce.llm.check_key", refuse)
