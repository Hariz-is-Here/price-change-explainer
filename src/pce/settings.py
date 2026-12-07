"""Settings: one loader for developers and for the installed app.

get() reads an environment variable first, then settings.json in the user's data folder. The
names are the same as in .env.example. When run from source, load_dotenv() first copies the
.env file into the environment. The installed app has no .env: its first-run pop-up writes
settings.json instead.

The key is never printed or logged, and the browser only ever sees mask(key), the last 4 characters.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from pce.clean import EXPORT_FILES, OLD_BOM_FILE, PRICE_LIST_FILE, find_file

APP_NAME = "PriceChangeExplainer"
NAMES = ("OPENAI_API_KEY", "LLM_MODEL", "EXPORTS_DIR", "COMPANY_FILES_DIR", "USE_SAMPLE_DATA")
SAMPLE_PRODUCTS = ("200001", "200002", "200004")
MAX_FILES_TO_LOOK_AT = 10_000


def load_dotenv(path: Path = Path(".env")) -> None:
    """Copies each KEY=value line of the .env file into this program's environment, unless that
    setting is already there."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


def data_dir() -> Path:
    """Where the app keeps what it makes: settings.json, saved answers and the run log.
    It is %APPDATA%\\PriceChangeExplainer, outside the install folder. PCE_DATA_DIR changes it
    (the tests point it at a temporary folder)."""
    if os.environ.get("PCE_DATA_DIR"):
        return Path(os.environ["PCE_DATA_DIR"])
    return Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME


def settings_file() -> Path:
    return data_dir() / "settings.json"


def read_file() -> dict[str, str]:
    """What settings.json holds. A missing or broken file counts as empty, so the pop-up opens."""
    try:
        data = json.loads(settings_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {name: str(data[name]) for name in NAMES if data.get(name) not in (None, "")}


def save(values: dict[str, str]) -> Path:
    """Writes settings.json with the known names only. It goes to a temporary file first and then
    replaces the old one, so a crash never leaves half a file."""
    path = settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    kept = {name: values[name] for name in NAMES if values.get(name)}
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(kept, indent=2), encoding="utf-8")
    temporary.replace(path)
    return path


def get(name: str) -> str | None:
    """The environment variable first, then settings.json. An empty value counts as not set."""
    return os.environ.get(name) or read_file().get(name) or None


def from_environment(name: str) -> bool:
    """True when an environment variable (for example from .env) sets this name, so the pop-up
    can say that the value it saves will not be used."""
    return bool(os.environ.get(name))


def uses_sample() -> bool:
    return (get("USE_SAMPLE_DATA") or "").lower() in ("1", "true", "yes")


def sample_dir() -> Path:
    """The built-in sample: next to the program when installed, in the repository when run from source."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "sample_data"
    return Path(__file__).resolve().parents[2] / "sample_data"


def folders() -> tuple[Path | None, Path | None]:
    """The export folder and the company files folder the app reads."""
    if uses_sample():
        return sample_dir() / "exports", sample_dir() / "company_files"
    exports, company = get("EXPORTS_DIR"), get("COMPANY_FILES_DIR")
    return (Path(exports) if exports else None), (Path(company) if company else None)


def is_configured() -> bool:
    """A key is set and both folders exist. Until then every page sends the user to the pop-up."""
    exports, company = folders()
    return bool(get("OPENAI_API_KEY")) and bool(exports and exports.is_dir()) and bool(company and company.is_dir())


def mask(key: str | None) -> str:
    """The key as the browser may see it: only the last 4 characters, and nothing of a short key."""
    if not key:
        return ""
    return "****" + key[-4:] if len(key) > 12 else "****"


def check_exports(folder: str | Path | None) -> tuple[bool, str]:
    """Is this the folder with the legacy system's export files? The answer is in plain words."""
    problem = _folder_problem(folder)
    if problem:
        return False, problem
    folder = Path(folder)
    missing = [name for name in EXPORT_FILES.values() if find_file(folder, name) is None]
    if not missing:
        return True, f"Found all {len(EXPORT_FILES)} export files from the legacy system."
    found = len(EXPORT_FILES) - len(missing)
    message = f"Found {found} of the {len(EXPORT_FILES)} export files. Missing: {', '.join(missing)}."
    old_boms, price_lists, _ = _count_company_files(folder)
    if old_boms or price_lists:
        message += " This looks like the folder with the company's Excel files."
    return False, message


def check_company(folder: str | Path | None) -> tuple[bool, str]:
    """Is this the folder with the company's Excel files (old product BOMs and price lists)?"""
    problem = _folder_problem(folder)
    if problem:
        return False, problem
    old_boms, price_lists, too_many = _count_company_files(Path(folder))
    if too_many:
        return False, (f"This folder holds more than {MAX_FILES_TO_LOOK_AT:,} files. "
                       f"Choose the folder with the company's Excel files.")
    boms = f"{old_boms} old product BOM file{'s' if old_boms != 1 else ''}"
    lists = f"{price_lists} price list{'s' if price_lists != 1 else ''}"
    if old_boms and price_lists:
        return True, f"Found {boms} and {lists}."
    if old_boms or price_lists:
        missing = "price lists (PriceList_*.xlsx)" if old_boms else "old product BOM files (OldBOM_*.xlsx)"
        return False, f"Found {boms if old_boms else lists}, but no {missing}."
    message = "No old product BOM files or price lists here."
    if find_file(Path(folder), EXPORT_FILES["SAP BOM"]):
        message += " This looks like the folder with the export files."
    return False, message


def _folder_problem(folder: str | Path | None) -> str | None:
    if not folder or not str(folder).strip():
        return "Choose a folder."
    path = Path(folder)
    if not path.is_dir():
        return "This folder does not exist."
    if not any(path.iterdir()):
        return "This folder is empty."
    return None


def _count_company_files(folder: Path) -> tuple[int, int, bool]:
    old_boms = price_lists = 0
    for looked_at, path in enumerate(folder.rglob("*"), start=1):
        if looked_at > MAX_FILES_TO_LOOK_AT:
            return old_boms, price_lists, True
        old_boms += bool(OLD_BOM_FILE.match(path.name))
        price_lists += bool(PRICE_LIST_FILE.match(path.name))
    return old_boms, price_lists, False
