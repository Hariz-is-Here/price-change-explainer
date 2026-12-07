"""Shared test fixtures."""

import pytest

from make_files import write_company_files, write_exports


@pytest.fixture
def source_folders(tmp_path):
    """The tiny made-up data set from make_files.py, as (exports folder, company files folder)."""
    exports = write_exports(tmp_path / "exports")
    company = write_company_files(tmp_path / "company_files")
    return exports, company


@pytest.fixture(autouse=True)
def no_ai_service(monkeypatch):
    """Tests never call the AI service: no key is set, and a call that gets through fails the test."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to call the real AI service")

    monkeypatch.setattr("pce.llm.ask_openai", refuse)
