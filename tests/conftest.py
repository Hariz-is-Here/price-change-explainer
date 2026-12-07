"""Shared test fixtures."""

import pytest

from make_files import write_company_files, write_exports


@pytest.fixture
def source_folders(tmp_path):
    """The tiny made-up data set from make_files.py, as (exports folder, company files folder)."""
    exports = write_exports(tmp_path / "exports")
    company = write_company_files(tmp_path / "company_files")
    return exports, company
