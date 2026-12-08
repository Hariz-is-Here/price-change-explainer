"""The web app: the Start page (key, model and folders, then read the files), the product list, one page
per product (with a print view and an Excel download), the files page that shows how the files were
cleaned, and the data quality page.

It only runs on this computer (launcher.py listens on 127.0.0.1), and it has three locks on the door:
- Every request must name 127.0.0.1 or localhost as its host. A web page on another site can't
  reach the app by pointing its own domain name at 127.0.0.1 (DNS rebinding).
- Every POST must come from 127.0.0.1 and carry the token the app puts in its own pages when it
  starts. Another site open in the same browser can't read that token, so it can't press the buttons.
- The security headers stop the pages being framed and allow scripts and styles from the app only.

The pages are Jinja2 templates with autoescape on, so supplier remarks always show as text, never as HTML.
The first-run save endpoint closes once setup is complete, and after that the Start page saves through
the settings endpoint.
Both can only write settings.json. The key is never sent back to the browser.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from pce import __version__, llm, settings
from pce.clean import CleanData, load
from pce.compare import ProductComparison, compare_products
from pce.excel_report import product_workbook
from pce.explain import explain, user_message
from pce.report import ALWAYS_SHOWN, PARTS, count_of, explanation_json, signed

HERE = Path(__file__).resolve().parent
TOKEN = secrets.token_urlsafe(32)
LOCAL_HOSTS = ["127.0.0.1", "localhost"]
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                               "frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
MODEL_NAME = r"^[A-Za-z0-9._:-]+$"
NEEDS_A_LOOK = ("unexplained", "no reason recorded", "some reasons missing")
STATUS_ORDER = ("reason given",) + NEEDS_A_LOOK[::-1] + ("added", "dropped")
STATUS_LOOK = {"reason given": "good", "read": "good",
               "some reasons missing": "warn", "no reason recorded": "warn", "warning": "warn",
               "unexplained": "bad", "missing": "bad", "refused": "bad", "failed": "bad", "error": "bad"}
DATA_LINES = {"data", "item", "extra supplier", "price"}
CHART_ITEMS = 8
SORTS = {"product": lambda c: c.product, "change": lambda c: -c.change, "percent": lambda c: -(c.change_pct or 0)}

app = FastAPI(title="Price change explainer", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")



def static_url(name: str) -> str:
    """The address of a file in static/, with a fingerprint of its content. When the file changes, so
    does the address, so a browser can never show a new page with an old stylesheet from its cache."""
    digest = hashlib.sha256((HERE / "static" / name).read_bytes()).hexdigest()[:10]
    return f"/static/{name}?v={digest}"


templates = Jinja2Templates(directory=HERE / "templates")
templates.env.filters["signed"] = signed
templates.env.filters["day"] = lambda day: f"{day:%d.%m.%Y}" if day else ""
templates.env.filters["rate"] = lambda share: f"{share:.0%}" if share is not None else ""
templates.env.filters["count"] = count_of
templates.env.filters["look"] = lambda status: STATUS_LOOK.get(status, "plain")
templates.env.globals.update(token=TOKEN, version=__version__, PARTS=PARTS, ALWAYS_SHOWN=ALWAYS_SHOWN,
                             STATUS_ORDER=STATUS_ORDER, static_url=static_url)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """The security headers on every response. The stylesheet and script are also marked no-cache, so
    the browser checks for a newer copy each time instead of showing a new page with an old stylesheet."""
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    if request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


def local_post(request: Request, x_pce_token: str = Header(default="")) -> None:
    """The guard on every POST: sent from this computer, with the token from the app's own page."""
    client = request.client.host if request.client else ""
    if client != "127.0.0.1" or not secrets.compare_digest(x_pce_token.encode(), TOKEN.encode()):
        raise HTTPException(status_code=403, detail="Not allowed")


@dataclass(frozen=True)
class Loaded:
    folders: tuple
    data: CleanData
    comparisons: dict[str, ProductComparison] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)
    seconds: float = 0.0
    read_at: str = ""


class Workspace:
    """The data the pages show. Reading the folders takes a few seconds, so it is done once and
    kept in memory until the folders change or the user presses Read the files again."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.loaded: Loaded | None = None

    def current(self, reload: bool = False) -> Loaded:
        folders = settings.folders()
        with self.lock:
            if reload or self.loaded is None or self.loaded.folders != folders:
                started = time.perf_counter()
                data = load(*folders)
                comparisons, skipped = compare_products(data)
                self.loaded = Loaded(folders, data, {c.product: c for c in comparisons}, skipped,
                                     round(time.perf_counter() - started, 1), datetime.now().strftime("%d.%m.%Y %H:%M"))
            return self.loaded


workspace = Workspace()
asking: set[str] = set()
asking_lock = threading.Lock()
picker_lock = threading.Lock()


def answers_dir() -> Path:
    return settings.data_dir() / "answers"


def log_file() -> Path:
    return settings.data_dir() / "logs" / "runs.jsonl"


def facts_hash(c: ProductComparison) -> str:
    """A fingerprint of what the AI was shown. A saved answer is only shown while it still matches,
    so an answer is never shown next to numbers it wasn't made from."""
    return hashlib.sha256(user_message(c).encode("utf-8")).hexdigest()[:16]


def saved_answer(product: str) -> dict | None:
    try:
        return json.loads((answers_dir() / f"{product}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def answer_state(c: ProductComparison) -> str:
    saved = saved_answer(c.product)
    if saved is None:
        return "Not asked yet"
    if saved.get("facts_hash") != facts_hash(c):
        return "Files changed, ask again"
    return f"Answered {saved.get('asked_at', '')}"


def page(request: Request, name: str, status_code: int = 200, **context):
    return templates.TemplateResponse(request, name, context, status_code=status_code)


def not_found(request: Request, text: str):
    return page(request, "message.html", 404, heading="Not found", text=text)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


def bar_geometry(values: list[Decimal]) -> tuple[float, list[tuple[float, float]]]:
    """Where the zero line sits and where each bar starts and how wide it is, in percent of the chart
    width. Rises go right of the zero line and falls go left, on one scale for both sides."""
    rise = max((v for v in values if v > 0), default=Decimal(0))
    fall = max((-v for v in values if v < 0), default=Decimal(0))
    span = rise + fall
    if not span:
        return 0.0, [(0.0, 0.0) for _ in values]
    zero = float(fall / span * 100)
    bars = []
    for v in values:
        width = float(abs(v) / span * 100)
        bars.append((zero if v >= 0 else zero - width, width))
    return zero, bars


@app.get("/products")
def products(request: Request, sort: str = "product"):
    if not settings.is_configured():
        return RedirectResponse("/", status_code=303)
    loaded = workspace.current()
    exports, company = loaded.folders
    sort = sort if sort in SORTS else "product"
    comparisons = sorted(loaded.comparisons.values(), key=SORTS[sort])
    states = [answer_state(c) for c in comparisons]
    zero, bars = bar_geometry([c.change_pct or Decimal(0) for c in comparisons])
    biggest = max(comparisons, key=lambda c: c.change_pct or 0, default=None)
    return page(request, "products.html", active="products", sort=sort, zero=zero,
                rows=list(zip(comparisons, states, bars)), biggest=biggest,
                answered=sum(state.startswith("Answered") for state in states),
                skipped=loaded.skipped, counts=Counter(i.severity for i in loaded.data.issues),
                sample=settings.uses_sample(), sample_products=settings.SAMPLE_PRODUCTS,
                exports=exports, company=company)


@app.get("/product/{product}")
def product_page(request: Request, product: str):
    if not settings.is_configured():
        return RedirectResponse("/", status_code=303)
    c = workspace.current().comparisons.get(product)
    if c is None:
        return not_found(request, f"There is no product {product} in the files.")
    saved = fresh_answer(c)
    stale = saved_answer(product) if saved is None else None
    return page(request, "product.html", active="products", c=c, saved=saved, stale=stale,
                **product_view(c, saved))


def fresh_answer(c: ProductComparison) -> dict | None:
    """The saved answer, but only while the facts it was made from are still the same."""
    saved = saved_answer(c.product)
    return saved if saved and saved.get("facts_hash") == facts_hash(c) else None


def product_view(c: ProductComparison, saved: dict | None) -> dict:
    """What the product page needs beside the comparison. Quotes, sources and numbers always come
    from the comparison, looked up by evidence ID; the saved answer only adds the AI's words.
    A supplier's status is the AI-checked one when there is an answer, otherwise the code's own."""
    rows = {e.id: e for item in c.items for s in item.suppliers for e in s.evidence + s.upcoming}
    changed = sorted((item for item in c.items if item.status != "same"), key=lambda item: abs(item.change),
                     reverse=True)
    upcoming = [e for item in c.items for s in item.suppliers for e in s.upcoming]
    answer = saved["answer"] if saved else None
    flags = {f["evidence_id"]: f for f in answer["remark_flags"]} if answer else {}
    reasons = {(r["material"], r["vendor"]): r for r in saved["reasons"]} if saved else {}
    shown = {e.id for item in changed for s in item.suppliers for e in s.evidence} | {e.id for e in upcoming}

    statuses, supplier_status, attention = {}, {}, []
    for item in changed:
        statuses[item.material] = Counter()
        look = {}
        for s in item.suppliers:
            r = reasons.get((item.material, s.vendor))
            status = r["status"] if r else s.reason_status
            supplier_status[(item.material, s.vendor)] = status
            if status == "no change":
                continue
            statuses[item.material][status] += 1
            if status in NEEDS_A_LOOK:
                look.setdefault(status, []).append(s.vendor_name)
        if look:
            attention.append((item, [(status, look[status]) for status in NEEDS_A_LOOK if status in look]))

    top = changed[:CHART_ITEMS]
    zero, bars = bar_geometry([item.change for item in top])
    return {
        "answer": answer,
        "rows": rows,
        "flags": flags,
        "words": {i["item"]: i["explanation"] for i in answer["items"]} if answer else {},
        "reasons": reasons,
        "changed": changed,
        "same": [item for item in c.items if item.status == "same"],
        "upcoming": upcoming,
        "other_flags": [rows[i] for i in flags if i not in shown and i in rows],
        "statuses": statuses,
        "supplier_status": supplier_status,
        "status_counts": sum(statuses.values(), Counter()),
        "attention": attention,
        "chart": list(zip(top, bars)),
        "chart_zero": zero,
        "chart_rest": len(changed) - len(top),
    }


@app.get("/product/{product}/excel")
def product_excel(product: str):
    if not settings.is_configured():
        return RedirectResponse("/", status_code=303)
    c = workspace.current().comparisons.get(product)
    if c is None:
        return JSONResponse({"message": f"There is no product {product} in the files."}, 404)
    saved = fresh_answer(c)
    content = product_workbook(c, saved, product_view(c, saved))
    name = re.sub(r"[^A-Za-z0-9_-]", "", c.product)
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="price-change-{name}.xlsx"'})


@app.get("/files")
def files_page(request: Request):
    """How the files were read and cleaned: every file, the layout found, the data rows kept and the
    other lines (headings, subtotals, blanks) that were set aside or only used as checks."""
    if not settings.is_configured():
        return RedirectResponse("/", status_code=303)
    loaded = workspace.current()
    data = loaded.data
    groups = {"SAP exports": [], "Old product BOMs": [], "Price lists": [], "Other files": []}
    for f in data.files:
        group = ("SAP exports" if f.kind.startswith("SAP") else "Old product BOMs" if f.kind == "old BOM"
                 else "Price lists" if f.kind == "price list" else "Other files")
        kept = sum(n for line, n in f.line_counts.items() if line in DATA_LINES)
        other = ", ".join(f"{line} {n}" for line, n in f.line_counts.items() if line not in DATA_LINES)
        groups[group].append((f, kept, other))
    exports, company = loaded.folders
    return page(request, "files.html", active="files", loaded=loaded, data=data, groups=groups,
                kept=sum(kept for rows in groups.values() for _, kept, _ in rows),
                read=sum(f.status == "read" for f in data.files),
                layouts=Counter(f.detail for f in data.files if f.kind == "price list" and f.status == "read"),
                matched=sum(check.matches for check in data.unit_cost_checks),
                counts=Counter(i.severity for i in data.issues), exports=exports, company=company)


@app.get("/data-quality")
def data_quality(request: Request):
    if not settings.is_configured():
        return RedirectResponse("/", status_code=303)
    data = workspace.current().data
    return page(request, "data_quality.html", active="quality", data=data,
                counts=Counter(i.severity for i in data.issues))


@app.get("/")
def start(request: Request, key: str = ""):
    """The Start page is the home page and also the settings: the key, the model and the two folders,
    then one button that saves and reads the files. On the first run it is the only page there is.
    The data choice starts on what is saved: the sample, the user's own folders, or nothing yet."""
    first_run = not settings.is_configured()
    exports, company = settings.get("EXPORTS_DIR") or "", settings.get("COMPANY_FILES_DIR") or ""
    mode = "sample" if settings.uses_sample() else "own" if exports or company else ""
    data_label = {"sample": "built-in sample (products " + ", ".join(settings.SAMPLE_PRODUCTS) + ")",
                  "own": f"your own files ({Path(exports).name or '?'} and {Path(company).name or '?'})",
                  "": "not chosen yet"}[mode]
    last = workspace.loaded
    return page(request, "start.html", active="start", first_run=first_run, key_rejected=key == "rejected",
                masked_key=settings.mask(settings.get("OPENAI_API_KEY")),
                model=settings.get("LLM_MODEL") or llm.DEFAULT_MODEL,
                models=[llm.DEFAULT_MODEL, llm.COMPARISON_MODEL],
                exports=exports, company=company, mode=mode, data_label=data_label,
                from_env={name: settings.from_environment(name) for name in settings.NAMES},
                settings_file=settings.settings_file(),
                last=last if not first_run and last and last.folders == settings.folders() else None)


@app.get("/setup")
@app.get("/settings")
def old_settings_links(key: str = ""):
    """The pop-up and the Settings page used to live here. Both are the Start page now."""
    return RedirectResponse("/?key=rejected" if key == "rejected" else "/", status_code=303)


class KeyTest(BaseModel):
    key: str = Field(default="", max_length=500)
    model: str = Field(default=llm.DEFAULT_MODEL, max_length=100, pattern=MODEL_NAME)


class FolderCheck(BaseModel):
    kind: Literal["exports", "company"]
    path: str = Field(default="", max_length=1000)


class SettingsForm(KeyTest):
    exports: str = Field(default="", max_length=1000)
    company: str = Field(default="", max_length=1000)
    use_sample: bool = False


def key_to_test(typed: str) -> str:
    """The key the user just typed, or the saved one when the field was left empty."""
    return typed.strip() or settings.get("OPENAI_API_KEY") or ""


@app.post("/api/settings/test-key", dependencies=[Depends(local_post)])
def test_key(form: KeyTest) -> dict:
    key = key_to_test(form.key)
    if not key:
        return {"ok": False, "message": "Paste your API key first."}
    problem = llm.check_key(key, form.model)
    if problem:
        return {"ok": False, "message": f"The test failed: {problem}."}
    return {"ok": True, "message": f"The key works and may use {form.model}."}


@app.post("/api/settings/check-folder", dependencies=[Depends(local_post)])
def check_folder(form: FolderCheck) -> dict:
    check = settings.check_exports if form.kind == "exports" else settings.check_company
    ok, message = check(form.path.strip())
    return {"ok": ok, "message": message}


@app.post("/api/settings/pick-folder", dependencies=[Depends(local_post)])
def pick_folder(form: FolderCheck) -> dict:
    return {"path": choose_folder(form.path.strip(), form.kind)}


def choose_folder(start: str, kind: str) -> str:
    """Opens Windows' own folder picker on top of the browser. The app runs on the user's computer,
    so the picker shows there. One at a time."""
    import tkinter
    from tkinter import filedialog

    title = "Folder with the legacy system's export files" if kind == "exports" else \
        "Folder with the company's Excel files"
    with picker_lock:
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            chosen = filedialog.askdirectory(parent=root, title=title, mustexist=True,
                                             initialdir=start if start and Path(start).is_dir() else None)
        finally:
            root.destroy()
    return str(Path(chosen)) if chosen else ""


@app.post("/api/setup/save", dependencies=[Depends(local_post)])
def save_first_run(form: SettingsForm):
    """The first-run pop-up. It closes once setup is complete; after that, changes go through Settings."""
    if settings.is_configured():
        return JSONResponse({"ok": False, "message": "Setup is already done. Save from the Start page."}, 403)
    return write_settings(form)


@app.post("/api/settings/save", dependencies=[Depends(local_post)])
def save_from_settings(form: SettingsForm):
    """The Start page, once setup is complete. Before that, only the first-run save works."""
    if not settings.is_configured():
        return JSONResponse({"ok": False, "message": "Finish the first-run setup first."}, 403)
    return write_settings(form)


def write_settings(form: SettingsForm):
    """Checks everything again on the server, then writes settings.json and nothing else. Folders are
    saved as full paths, so they still work when the app is started from another folder."""
    problem = llm.check_key(key_to_test(form.key), form.model)
    if problem:
        return JSONResponse({"ok": False, "message": f"The key did not pass the test: {problem}."}, 400)
    if not form.use_sample:
        for check, folder in ((settings.check_exports, form.exports), (settings.check_company, form.company)):
            ok, message = check(folder.strip())
            if not ok:
                return JSONResponse({"ok": False, "message": message}, 400)
    values = settings.read_file()
    values.update(LLM_MODEL=form.model, EXPORTS_DIR=full_path(form.exports), COMPANY_FILES_DIR=full_path(form.company),
                  USE_SAMPLE_DATA="true" if form.use_sample else "")
    if form.key.strip():
        values["OPENAI_API_KEY"] = form.key.strip()
    settings.save(values)
    return {"ok": True, "message": "Saved."}


def full_path(folder: str) -> str:
    return str(Path(folder.strip()).resolve()) if folder.strip() else ""


@app.post("/api/reload", dependencies=[Depends(local_post)])
def reload_files():
    """Reads and cleans the files again and says what it found, for the Start page's result card."""
    if not settings.is_configured():
        return JSONResponse({"ok": False, "message": "Finish the settings first."}, 400)
    return {"ok": True} | read_summary(workspace.current(reload=True))


def read_summary(loaded: Loaded) -> dict:
    data = loaded.data
    counts = Counter(i.severity for i in data.issues)
    biggest = max(loaded.comparisons.values(), key=lambda c: c.change_pct or 0, default=None)
    return {
        "files": sum(f.status == "read" for f in data.files),
        "of": len(data.files),
        "rows": sum(n for f in data.files for line, n in f.line_counts.items() if line in DATA_LINES),
        "products": len(loaded.comparisons),
        "seconds": loaded.seconds,
        "quality": f"{count_of(counts['error'], 'error', 'errors')}, "
                   f"{count_of(counts['warning'], 'warning', 'warnings')}",
        "skipped": loaded.skipped,
        "biggest": {"product": biggest.product, "name": f"{biggest.product} {biggest.description}",
                    "change": signed(biggest.change_pct, "%")} if biggest else None,
    }


@app.post("/api/explain/{product}", dependencies=[Depends(local_post)])
def explain_product(product: str):
    """Asks the AI about one product, saves the checked answer in the user's data folder and adds a
    line to the run log. When the key is rejected, the page sends the user back to the pop-up."""
    if not settings.is_configured():
        return JSONResponse({"ok": False, "message": "Finish the settings first."}, 400)
    c = workspace.current().comparisons.get(product)
    if c is None:
        return JSONResponse({"ok": False, "message": f"There is no product {product} in the files."}, 404)
    with asking_lock:
        if product in asking:
            return {"ok": False, "message": "Already asking about this product."}
        asking.add(product)
    try:
        model = settings.get("LLM_MODEL") or llm.DEFAULT_MODEL
        result = explain(c, model, partial(llm.ask_openai, api_key=settings.get("OPENAI_API_KEY")))
        entry = llm.log_run(log_file(), result, model)
    finally:
        with asking_lock:
            asking.discard(product)
    if not result.ai_used:
        return {"ok": False, "key_rejected": result.fallback_reason == llm.KEY_REJECTED,
                "message": f"The AI could not answer: {result.fallback_reason}. Nothing was saved. "
                           f"The numbers and remarks on this page are complete without it."}
    saved = explanation_json(result, c)
    saved.update(asked_at=datetime.now().strftime("%d.%m.%Y %H:%M"), cost_usd=entry["cost_usd"],
                 facts_hash=facts_hash(c))
    answers_dir().mkdir(parents=True, exist_ok=True)
    (answers_dir() / f"{product}.json").write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True}
