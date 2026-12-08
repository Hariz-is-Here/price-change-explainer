"""The app's pages, the Start page and its guards. The AI service and the key test are stand-ins."""

import json
import re
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from make_files import set_cell
from pce import llm, settings
from pce.explain import Reply
from pce.web import app as app_module
from pce.web.app import TOKEN, app
from test_explain import fake_model, good_answer

FAKE_KEY = "fake-key-for-tests-6789"
LOCAL = "http://127.0.0.1:8765"
HEADERS = {"X-PCE-Token": TOKEN}


@pytest.fixture
def client():
    return TestClient(app, base_url=LOCAL, client=("127.0.0.1", 50000), follow_redirects=False)


@pytest.fixture
def key_passes(monkeypatch):
    tested = []

    def check_key(api_key, model):
        tested.append((api_key, model))
        return None

    monkeypatch.setattr(llm, "check_key", check_key)
    return tested


@pytest.fixture
def configured(source_folders):
    exports, company = source_folders
    settings.save({"OPENAI_API_KEY": FAKE_KEY, "LLM_MODEL": "gpt-6-luna",
                   "EXPORTS_DIR": str(exports), "COMPANY_FILES_DIR": str(company)})
    return exports, company


def test_settings_come_from_the_environment_first_then_the_file(monkeypatch):
    assert settings.get("LLM_MODEL") is None and not settings.is_configured()
    settings.save({"LLM_MODEL": "from-file", "EXPORTS_DIR": ""})
    assert settings.get("LLM_MODEL") == "from-file" and "EXPORTS_DIR" not in settings.read_file()
    monkeypatch.setenv("LLM_MODEL", "from-env")
    assert settings.get("LLM_MODEL") == "from-env" and settings.from_environment("LLM_MODEL")
    monkeypatch.setenv("LLM_MODEL", "")
    assert settings.get("LLM_MODEL") == "from-file"


def test_a_broken_settings_file_counts_as_empty():
    settings.settings_file().parent.mkdir(parents=True)
    settings.settings_file().write_text("{not json", encoding="utf-8")
    assert settings.read_file() == {} and not settings.is_configured()


def test_the_key_is_masked_to_its_last_four_characters():
    assert settings.mask(FAKE_KEY) == "****6789"
    assert settings.mask("short-key") == "****" and settings.mask(None) == ""


def test_the_sample_is_used_instead_of_the_folders():
    settings.save({"USE_SAMPLE_DATA": "true", "EXPORTS_DIR": "C:/somewhere/else"})
    exports, company = settings.folders()
    assert exports == settings.sample_dir() / "exports" and company == settings.sample_dir() / "company_files"


def test_first_run_sends_every_page_to_the_start_page(client):
    for path in ("/products", "/product/200001", "/product/200001/excel", "/files", "/data-quality"):
        response = client.get(path)
        assert response.status_code == 303 and response.headers["location"] == "/"
    page = client.get("/").text
    for text in ("Test key", "Use sample data", "Use my own files", "platform.openai.com/api-keys", "Advanced",
                 'type="password"', 'data-mode=""', "Save and start", "Read and compare"):
        assert text in page
    assert 'id="save" class="primary go" disabled' in page
    assert ">Products</a>" not in page


def test_old_setup_and_settings_links_go_to_the_start_page(client):
    assert client.get("/setup").headers["location"] == "/"
    assert client.get("/settings").headers["location"] == "/"
    assert client.get("/settings?key=rejected").headers["location"] == "/?key=rejected"


def test_start_page_shows_what_is_in_use(client, configured):
    page = client.get("/").text
    assert 'data-mode="own"' in page and "your own files (exports and company_files)" in page
    assert "****6789" in page and "Save and read the files" in page and FAKE_KEY not in page
    assert ">Products</a>" in page
    settings.save(settings.read_file() | {"USE_SAMPLE_DATA": "true"})
    assert 'data-mode="sample"' in client.get("/").text


def test_pages_have_security_headers(client):
    headers = client.get("/").headers
    assert "script-src 'self'" in headers["content-security-policy"]
    assert "frame-ancestors 'none'" in headers["content-security-policy"]
    assert headers["x-frame-options"] == "DENY" and headers["x-content-type-options"] == "nosniff"


def test_the_browser_always_checks_for_a_newer_stylesheet(client):
    for path in ("/static/style.css", "/static/app.js"):
        assert client.get(path).headers["cache-control"] == "no-cache"
    page = client.get("/").text
    for name in ("style.css", "app.js"):
        address = re.search(rf'"(/static/{re.escape(name)}\?v=[0-9a-f]{{10}})"', page).group(1)
        assert client.get(address).status_code == 200


def test_another_host_name_is_refused():
    response = TestClient(app, base_url="http://attacker.example").get("/")
    assert response.status_code == 400


def test_posts_need_this_computer_and_the_page_token(key_passes):
    body = {"key": FAKE_KEY, "model": "gpt-6-luna"}
    local = TestClient(app, base_url=LOCAL, client=("127.0.0.1", 50000))
    assert local.post("/api/settings/test-key", json=body).status_code == 403
    assert local.post("/api/settings/test-key", json=body, headers={"X-PCE-Token": "guess"}).status_code == 403
    remote = TestClient(app, base_url=LOCAL, client=("192.168.1.20", 50000))
    assert remote.post("/api/settings/test-key", json=body, headers=HEADERS).status_code == 403
    assert key_passes == []
    assert local.post("/api/settings/test-key", json=body, headers=HEADERS).json()["ok"]


def test_test_key_says_why_a_key_failed(client, monkeypatch):
    monkeypatch.setattr(llm, "check_key", lambda key, model: llm.KEY_REJECTED)
    result = client.post("/api/settings/test-key", json={"key": FAKE_KEY}, headers=HEADERS).json()
    assert result == {"ok": False, "message": "The test failed: the API key was not accepted."}


def test_a_strange_model_name_is_refused(client, key_passes):
    response = client.post("/api/settings/test-key", json={"key": FAKE_KEY, "model": "gpt<script>"}, headers=HEADERS)
    assert response.status_code == 422 and key_passes == []


def test_folder_check_says_what_it_found(client, source_folders, tmp_path):
    exports, company = source_folders
    (tmp_path / "empty").mkdir()

    def check(kind, path):
        return client.post("/api/settings/check-folder", json={"kind": kind, "path": str(path)}, headers=HEADERS).json()

    assert check("exports", exports) == {"ok": True, "message": "Found all 6 export files from the legacy system."}
    assert check("company", company) == {"ok": True, "message": "Found 1 old product BOM file and 2 price lists."}
    wrong = check("exports", company)
    assert not wrong["ok"] and "Found 0 of the 6" in wrong["message"] and "company's Excel files" in wrong["message"]
    assert "the export files" in check("company", exports)["message"]
    assert check("company", tmp_path / "empty")["message"] == "This folder is empty."
    assert check("exports", tmp_path / "missing")["message"] == "This folder does not exist."
    assert check("exports", "")["message"] == "Choose a folder."


def test_save_writes_settings_and_never_sends_the_key_back(client, source_folders, key_passes):
    exports, company = source_folders
    form = {"key": FAKE_KEY, "model": "gpt-6-luna", "exports": str(exports), "company": str(company)}
    assert client.post("/api/setup/save", json=form, headers=HEADERS).json()["ok"]
    assert key_passes == [(FAKE_KEY, "gpt-6-luna")]
    saved = json.loads(settings.settings_file().read_text(encoding="utf-8"))
    assert saved == {"OPENAI_API_KEY": FAKE_KEY, "LLM_MODEL": "gpt-6-luna",
                     "EXPORTS_DIR": str(exports), "COMPANY_FILES_DIR": str(company)}

    page = client.get("/").text
    assert "****6789" in page and FAKE_KEY not in page
    assert "200001" in client.get("/products").text


def test_save_keeps_the_saved_key_when_the_field_is_left_empty(client, configured, key_passes):
    exports, company = configured
    form = {"key": "", "model": "gpt-5.6-luna", "exports": str(exports), "company": str(company)}
    assert client.post("/api/settings/save", json=form, headers=HEADERS).json()["ok"]
    assert key_passes == [(FAKE_KEY, "gpt-5.6-luna")]
    assert settings.read_file()["OPENAI_API_KEY"] == FAKE_KEY and settings.get("LLM_MODEL") == "gpt-5.6-luna"


def test_the_first_run_endpoint_closes_once_setup_is_done(client, configured, key_passes):
    exports, company = configured
    form = {"key": "", "exports": str(exports), "company": str(company)}
    response = client.post("/api/setup/save", json=form, headers=HEADERS)
    assert response.status_code == 403 and "Start page" in response.json()["message"]
    assert key_passes == []
    assert 'data-save-url="/api/settings/save"' in client.get("/").text


def test_settings_cannot_save_before_the_first_run(client, source_folders, key_passes):
    exports, company = source_folders
    form = {"key": FAKE_KEY, "exports": str(exports), "company": str(company)}
    assert client.post("/api/settings/save", json=form, headers=HEADERS).status_code == 403
    assert not settings.settings_file().exists() and key_passes == []
    assert 'data-save-url="/api/setup/save"' in client.get("/").text


def test_folders_are_saved_as_full_paths(client, source_folders, key_passes, monkeypatch):
    exports, company = source_folders
    monkeypatch.chdir(exports.parent)
    form = {"key": FAKE_KEY, "exports": exports.name, "company": company.name}
    assert client.post("/api/setup/save", json=form, headers=HEADERS).json()["ok"]
    assert settings.read_file()["EXPORTS_DIR"] == str(exports.resolve())
    assert settings.read_file()["COMPANY_FILES_DIR"] == str(company.resolve())


def test_save_refuses_a_failed_key_or_a_wrong_folder(client, source_folders, monkeypatch):
    exports, company = source_folders
    form = {"key": FAKE_KEY, "exports": str(exports), "company": str(company)}
    monkeypatch.setattr(llm, "check_key", lambda key, model: llm.KEY_REJECTED)
    response = client.post("/api/setup/save", json=form, headers=HEADERS)
    assert response.status_code == 400 and "did not pass the test" in response.json()["message"]
    monkeypatch.setattr(llm, "check_key", lambda key, model: None)
    response = client.post("/api/setup/save", json=form | {"company": str(exports)}, headers=HEADERS)
    assert response.status_code == 400 and "No old product BOM files" in response.json()["message"]
    assert not settings.settings_file().exists()


def test_use_sample_data_needs_no_folders_and_shows_the_sample(client, key_passes):
    form = {"key": FAKE_KEY, "use_sample": True}
    assert client.post("/api/setup/save", json=form, headers=HEADERS).json()["ok"]
    assert settings.read_file()["USE_SAMPLE_DATA"] == "true" and settings.is_configured()
    page = client.get("/products").text
    assert all(product in page for product in settings.SAMPLE_PRODUCTS)
    assert "why did the price of 200001 go up?" in page


def test_reading_the_files_says_what_was_found(client, configured):
    assert client.post("/api/reload", headers=HEADERS).json()["ok"]
    found = client.post("/api/reload", headers=HEADERS).json()
    assert found["files"] == found["of"] and found["products"] == 1 and found["skipped"] == []
    assert found["rows"] > 0 and found["biggest"]["product"] == "200001"
    assert "Files read at" in client.get("/").text


def test_reading_the_files_needs_the_settings_first(client):
    response = client.post("/api/reload", headers=HEADERS)
    assert response.status_code == 400 and not response.json()["ok"]


def test_product_page_without_an_answer(client, configured):
    page = client.get("/product/200001").text
    assert "Explain with AI" in page and "Resin price up" in page
    assert "PriceList_100005_SEAL_RING.xlsx, sheet &#39;Sheet1&#39;, row 6" in page
    assert client.get("/product/999999").status_code == 404
    assert 'id="print"' in page and 'href="/product/200001/excel"' in page


def test_files_page_shows_how_each_file_was_cleaned(client, configured):
    page = client.get("/files").text
    assert "SAP_EXPORT_BOM.csv" in page and "PriceList_100005_SEAL_RING.xlsx" in page
    assert "simple history" in page and "Data rows" in page and "Read and clean the files again" in page


def test_products_can_be_sorted_by_change(client, key_passes):
    settings.save({"OPENAI_API_KEY": FAKE_KEY, "USE_SAMPLE_DATA": "true"})

    def order(url):
        table = client.get(url).text.split('<table class="products">')[1]
        return sorted(settings.SAMPLE_PRODUCTS, key=lambda product: table.index(f'href="/product/{product}"'))

    assert order("/products?sort=change") == ["200002", "200004", "200001"]
    assert order("/products?sort=nonsense") == ["200001", "200002", "200004"]
    page = client.get("/products").text
    assert "1 note." in page and "1 notes" not in page


def test_excel_download_keeps_the_sources_and_supplier_text_stays_text(client, configured):
    exports, company = configured
    price_list = company / "price_lists" / "PriceList_100005_SEAL_RING.xlsx"
    wb = load_workbook(price_list)
    wb.worksheets[0]["E6"] = '=HYPERLINK("http://example.com","Resin price up")'
    wb.worksheets[0]["E6"].data_type = "s"
    wb.save(price_list)

    response = client.get("/product/200001/excel")
    assert response.status_code == 200
    assert response.headers["content-disposition"] == 'attachment; filename="price-change-200001.xlsx"'
    workbook = load_workbook(BytesIO(response.content))
    assert workbook.sheetnames == ["Summary", "Items", "Reasons", "Next year"]
    [row] = [row for row in workbook["Reasons"].iter_rows(min_row=2) if row[9].value.startswith("=HYPERLINK")]
    assert row[9].data_type == "s"
    assert [cell.value for cell in row[12:]] == ["PriceList_100005_SEAL_RING.xlsx", "Sheet1", 6]


def test_templates_have_no_inline_styles_or_scripts():
    for template in (Path(app_module.__file__).parent / "templates").glob("*.html"):
        text = template.read_text(encoding="utf-8")
        assert "style=" not in text, template.name
        assert not re.search(r"\son[a-z]+=", text), template.name
        assert not re.search(r"<script(?![^>]*\bsrc=)", text), template.name


def test_supplier_text_is_shown_as_text_not_html(client, configured):
    exports, company = configured
    set_cell(company / "price_lists" / "PriceList_100005_SEAL_RING.xlsx", "E6",
             "<script>alert(1)</script> Resin price up")
    page = client.get("/product/200001").text
    assert "<script>alert(1)</script>" not in page and "&lt;script&gt;alert(1)&lt;/script&gt;" in page


def test_explain_saves_the_checked_answer_and_shows_it(client, configured, monkeypatch):
    flag = {"evidence_id": "E1", "problem": "contains an instruction", "note": "It tells the reader what to say."}
    ask = fake_model(good_answer(remark_flags=[flag]))
    monkeypatch.setattr(llm, "ask_openai", ask)
    assert client.post("/api/explain/200001", headers=HEADERS).json() == {"ok": True}
    assert ask.calls[0]["api_key"] == FAKE_KEY and ask.calls[0]["model"] == "gpt-6-luna"

    answer_file = settings.data_dir() / "answers" / "200001.json"
    log = settings.data_dir() / "logs" / "runs.jsonl"
    for path in (answer_file, log):
        assert FAKE_KEY not in path.read_text(encoding="utf-8")
    assert json.loads(answer_file.read_text(encoding="utf-8"))["cost_usd"] == "0.000270"
    [entry] = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert entry["input"] == ask.calls[0]["input"] and "Resin prices" in entry["output"]

    page = client.get("/product/200001").text
    assert "Resin prices" in page and "Answer by gpt-6-luna" in page and "Ask again" in page
    assert "The AI flagged this remark: contains an instruction" in page
    assert "Answered" in client.get("/products").text


def test_an_answer_is_hidden_once_the_files_change(client, configured, monkeypatch):
    monkeypatch.setattr(llm, "ask_openai", fake_model(good_answer()))
    client.post("/api/explain/200001", headers=HEADERS)
    answer_file = settings.data_dir() / "answers" / "200001.json"
    saved = json.loads(answer_file.read_text(encoding="utf-8"))
    answer_file.write_text(json.dumps(saved | {"facts_hash": "something else"}), encoding="utf-8")
    page = client.get("/product/200001").text
    assert "The files changed since the last answer" in page and "Resin prices" not in page
    assert "Files changed, ask again" in client.get("/products").text


def test_a_rejected_key_sends_the_user_back_to_the_pop_up(client, configured, monkeypatch):
    monkeypatch.setattr(llm, "ask_openai", lambda *args, **kwargs: Reply(None, "gpt-6-luna", error=llm.KEY_REJECTED))
    result = client.post("/api/explain/200001", headers=HEADERS).json()
    assert result["key_rejected"] and not result["ok"]
    assert not (settings.data_dir() / "answers" / "200001.json").exists()
    assert "did not accept the saved key" in client.get("/?key=rejected").text


def test_other_ai_failures_keep_the_page_usable(client, configured, monkeypatch):
    monkeypatch.setattr(llm, "ask_openai", lambda *args, **kwargs: Reply(None, "gpt-6-luna", error="rate limit"))
    result = client.post("/api/explain/200001", headers=HEADERS).json()
    assert not result["ok"] and not result["key_rejected"] and "rate limit" in result["message"]
