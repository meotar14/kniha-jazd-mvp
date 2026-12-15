import csv
import json
import logging
import threading
import time
from datetime import date, datetime, timedelta
from io import BytesIO, StringIO
from itertools import islice
from pathlib import Path
from typing import Literal

import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.orm import Session, joinedload

from . import fuel, generator, models, receipts, schemas, sessions
from .auth import BasicAuthMiddleware, NoStoreMiddleware
from .auth import require_admin
from .auth_routes import router as auth_router
from .users import router as users_router, warn_emergency_name_collision
from .config import log_startup_warnings
from .db import Base, SessionLocal, engine, get_db
from .backup import (
    BACKUP_SECTIONS,
    FULL_RESTORE_OPTIONAL_SECTIONS,
    _build_backup_payload,
    BackupNumberError,
    check_backup_meta_sections,
    check_backup_structure,
    find_non_finite_in_export,
    normalize_backup_numbers,
    _full_restore_backup,
    _merge_backup_sections,
    _normalize_backup_sections,
    ensure_settings_row,
    serialize_settings,
)
from .exports import (
    MONTH_NAMES_SK,
    _fill_template_month_sheet,
    format_refuels_sheet,
    stamp_unfilled_month_headers,
    _load_template_workbook,
    neutralize_workbook_properties,
    _resolve_template_sheet,
    build_export_rows_for_mixed_trips,
    build_export_rows_for_month_plan,
    format_date_sk,
    render_trip_export_csv,
    render_trip_export_xlsx,
)
from .version import APP_CONTACTS, APP_VERSION

app = FastAPI(title="Kniha jázd API", version=APP_VERSION)
app.add_middleware(BasicAuthMiddleware)  # login for the whole app (see app/auth.py)
app.add_middleware(NoStoreMiddleware)  # outermost: also the 401/403/503 answers of the login carry no-store
app.include_router(auth_router)
app.include_router(users_router)
STATIC_INDEX = Path(__file__).parent / "static" / "index.html"


def _plural_sk(n: int, one: str, few: str, many: str) -> str:
    """Slovak plural form of a counted noun: only 1 and 2 to 4 themselves are special (1 znak, 3 znaky);
    0, 5 and more, 11 to 14 and compound numerals (21, 22, 32, 101 ...) take the genitive plural (22 znakov)."""
    n = abs(int(n))
    if n == 1:
        return one
    if 2 <= n <= 4:
        return few
    return many


def _limit_sk(value) -> str:
    """A limit from the error context for a Slovak sentence: decimal comma, no trailing zeros (0,5 / 12)."""
    number = f"{round(float(value), 2):.2f}".rstrip("0").rstrip(".")
    return number.replace(".", ",")


_INVALID_VALUE_SK = "Neplatná hodnota."


def _translate_validation_error(error: dict) -> str:
    """Slovak text for one Pydantic error (only `msg` is replaced; type, loc and the rest stay as they are).
    Mapped are the types the app's schemas and Query/Path/Form parameters can produce; anything else, and any
    error whose own data cannot be formatted, gets a generic Slovak text (a 422 must never become a 500)."""
    try:
        return _translate_known_validation_error(error)
    except Exception:
        return _INVALID_VALUE_SK


def _translate_known_validation_error(error: dict) -> str:
    kind = error.get("type", "")
    ctx = error.get("ctx") or {}
    if kind == "missing":
        return "Hodnota je povinná."
    if kind == "string_too_short":
        n = int(ctx["min_length"])
        return f"Hodnota musí mať aspoň {n} {_plural_sk(n, 'znak', 'znaky', 'znakov')}."
    if kind == "string_too_long":
        n = int(ctx["max_length"])
        return f"Hodnota môže mať najviac {n} {_plural_sk(n, 'znak', 'znaky', 'znakov')}."
    if kind == "too_short":
        n = int(ctx["min_length"])
        return f"Zoznam musí mať aspoň {n} {_plural_sk(n, 'položku', 'položky', 'položiek')}."
    if kind == "greater_than":
        return f"Hodnota musí byť väčšia ako {_limit_sk(ctx['gt'])}."
    if kind == "greater_than_equal":
        return f"Hodnota musí byť aspoň {_limit_sk(ctx['ge'])}."
    if kind == "less_than_equal":
        return f"Hodnota môže byť najviac {_limit_sk(ctx['le'])}."
    if kind in ("int_parsing", "int_type", "int_from_float"):
        return "Zadaj celé číslo."
    if kind in ("float_parsing", "float_type"):
        return "Zadaj číslo."
    if kind == "finite_number":
        return "Zadaj konečné číslo."
    if kind in ("bool_parsing", "bool_type"):
        return "Zadaj áno alebo nie."
    if kind in ("date_parsing", "date_type", "date_from_datetime_parsing"):
        return "Zadaj platný dátum."
    if kind == "string_type":
        return "Zadaj text."
    if kind == "list_type":
        return "Zadaj zoznam."
    if kind == "literal_error":
        return f"Povolené hodnoty: {str(ctx['expected']).replace(chr(39), '').replace(' or ', ' alebo ')}."
    if kind == "json_invalid":
        return "Údaje nie sú platný JSON."
    if kind == "model_attributes_type":
        return "Zadané údaje majú neplatný tvar."
    return _INVALID_VALUE_SK


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc: RequestValidationError) -> JSONResponse:
    """The FastAPI default response ({"detail": [ {type, loc, msg, input, ctx}, ... ]}, status 422) with `msg` in Slovak."""
    # Only type, loc and msg: `input` and `ctx` would echo what was submitted (a rejected password, for example).
    # The page reads loc and msg only.
    errors = [{"type": error["type"], "loc": error["loc"], "msg": _translate_validation_error(error)} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


def run_lightweight_migrations() -> None:
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE vehicles ADD COLUMN IF NOT EXISTS tank_capacity_l FLOAT DEFAULT 50"))
        conn.execute(text("UPDATE vehicles SET tank_capacity_l = 50 WHERE tank_capacity_l IS NULL"))
        conn.execute(text("ALTER TABLE vehicles ALTER COLUMN tank_capacity_l SET NOT NULL"))
        conn.execute(text("ALTER TABLE refuels ADD COLUMN IF NOT EXISTS total_price_eur FLOAT"))
        conn.execute(text("ALTER TABLE refuels ADD COLUMN IF NOT EXISTS location_city VARCHAR(128)"))
        conn.execute(text("ALTER TABLE refuels ADD COLUMN IF NOT EXISTS is_foreign BOOLEAN DEFAULT FALSE"))
        conn.execute(text("UPDATE refuels SET is_foreign = FALSE WHERE is_foreign IS NULL"))
        conn.execute(text("ALTER TABLE refuels ALTER COLUMN is_foreign SET NOT NULL"))
        conn.execute(text("ALTER TABLE trips ADD COLUMN IF NOT EXISTS trip_end_date DATE"))
        conn.execute(text("ALTER TABLE customers ADD COLUMN IF NOT EXISTS active_for_generation BOOLEAN DEFAULT TRUE"))
        conn.execute(text("UPDATE customers SET active_for_generation = TRUE WHERE active_for_generation IS NULL"))
        conn.execute(text("ALTER TABLE customers ALTER COLUMN active_for_generation SET NOT NULL"))
        conn.execute(text("ALTER TABLE month_plans ADD COLUMN IF NOT EXISTS private_km_enabled BOOLEAN DEFAULT FALSE"))
        conn.execute(text("UPDATE month_plans SET private_km_enabled = FALSE WHERE private_km_enabled IS NULL"))
        conn.execute(text("ALTER TABLE month_plans ALTER COLUMN private_km_enabled SET NOT NULL"))
        conn.execute(text("ALTER TABLE month_plans ADD COLUMN IF NOT EXISTS private_km_ratio_percent FLOAT DEFAULT 10"))
        conn.execute(text("UPDATE month_plans SET private_km_ratio_percent = 10 WHERE private_km_ratio_percent IS NULL"))
        conn.execute(text("ALTER TABLE month_plans ALTER COLUMN private_km_ratio_percent SET NOT NULL"))
        conn.execute(text("ALTER TABLE vehicles ADD COLUMN IF NOT EXISTS default_driver_id INTEGER"))
        conn.execute(text("ALTER TABLE vehicles ADD COLUMN IF NOT EXISTS use_custom_customer_catalog BOOLEAN DEFAULT FALSE"))
        conn.execute(text("UPDATE vehicles SET use_custom_customer_catalog = FALSE WHERE use_custom_customer_catalog IS NULL"))
        conn.execute(text("ALTER TABLE vehicles ALTER COLUMN use_custom_customer_catalog SET NOT NULL"))
        conn.execute(text("ALTER TABLE trips ADD COLUMN IF NOT EXISTS is_private BOOLEAN DEFAULT FALSE"))
        conn.execute(text("UPDATE trips SET is_private = FALSE WHERE is_private IS NULL"))
        conn.execute(text("ALTER TABLE trips ALTER COLUMN is_private SET NOT NULL"))
        conn.execute(text("ALTER TABLE customers ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP"))
        conn.execute(text("UPDATE customers SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL"))
        conn.execute(text("ALTER TABLE customers ALTER COLUMN created_at SET NOT NULL"))
        conn.execute(text("ALTER TABLE customers ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP"))
        conn.execute(text("UPDATE customers SET updated_at = CURRENT_TIMESTAMP WHERE updated_at IS NULL"))
        conn.execute(text("ALTER TABLE customers ALTER COLUMN updated_at SET NOT NULL"))
        conn.execute(text("ALTER TABLE customers ADD COLUMN IF NOT EXISTS vehicle_id INTEGER"))
        conn.execute(text("ALTER TABLE customers ADD COLUMN IF NOT EXISTS source_customer_id INTEGER"))


@app.on_event("startup")
def on_startup() -> None:
    Base.metadata.create_all(bind=engine)
    run_lightweight_migrations()
    app.state.session_factory = SessionLocal  # set at start, never at import: a missing factory must fail loudly
    sessions.startup_cleanup(SessionLocal)
    log_startup_warnings()
    warn_emergency_name_collision(SessionLocal)


@app.head("/health", include_in_schema=False)
@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.head("/meta", include_in_schema=False)
@app.get("/meta")
def meta() -> dict:
    return {"version": APP_VERSION, "contacts": APP_CONTACTS}


@app.api_route("/ui", methods=["GET", "HEAD"], include_in_schema=False)
@app.api_route("/ui/", methods=["GET", "HEAD"], include_in_schema=False)
def ui() -> FileResponse:
    return FileResponse(STATIC_INDEX, headers={"Cache-Control": "no-cache"})


@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/ui", status_code=302)


@app.get("/settings")
def get_settings(db: Session = Depends(get_db)) -> dict:
    return serialize_settings(ensure_settings_row(db))


@app.put("/settings", dependencies=[Depends(require_admin)])
def update_settings(payload: schemas.AppSettingsUpdate, db: Session = Depends(get_db)) -> dict:
    row = ensure_settings_row(db)
    row.company_name = payload.company_name.strip()
    row.company_ico = payload.company_ico.strip()
    row.company_logo_url = payload.company_logo_url.strip() if payload.company_logo_url else None
    row.company_base_address = payload.company_base_address.strip() if payload.company_base_address else None
    db.commit()
    db.refresh(row)
    return serialize_settings(row)


HOLIDAY_YEAR_MIN = 1970
HOLIDAY_YEAR_MAX = 2100


@app.get("/holidays")
def list_holidays(year: int | None = Query(default=None, ge=HOLIDAY_YEAR_MIN, le=HOLIDAY_YEAR_MAX), db: Session = Depends(get_db)) -> list[dict]:
    target_year = year or datetime.utcnow().year
    ensure_holidays_for_year(db, target_year)
    query = db.query(models.Holiday)
    if year is not None:
        query = query.filter(
            models.Holiday.holiday_date >= date(year, 1, 1),
            models.Holiday.holiday_date <= date(year, 12, 31),
        )
    rows = query.order_by(models.Holiday.holiday_date.asc(), models.Holiday.id.asc()).all()
    return [serialize_holiday(row) for row in rows]


@app.post("/holidays", dependencies=[Depends(require_admin)])
def create_holiday(payload: schemas.HolidayCreate, db: Session = Depends(get_db)) -> dict:
    existing = db.query(models.Holiday).filter(models.Holiday.holiday_date == payload.holiday_date).first()
    if existing:
        existing.name = payload.name
        db.commit()
        db.refresh(existing)
        return serialize_holiday(existing)
    row = models.Holiday(holiday_date=payload.holiday_date, name=payload.name)
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_holiday(row)


@app.delete("/holidays/{holiday_id}", dependencies=[Depends(require_admin)])
def delete_holiday(holiday_id: int, db: Session = Depends(get_db)) -> dict:
    row = db.get(models.Holiday, holiday_id)
    if not row:
        raise HTTPException(status_code=404, detail="Sviatok sa nenašiel")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": holiday_id}


LOGO_MAX_BYTES = 2 * 1024 * 1024
STATIC_ROOT = Path(__file__).parent / "static"
UPLOADS_DIR = STATIC_ROOT / "uploads"
BRANDING_DIR = STATIC_ROOT / "branding"
_SVG_ASSET_CSP = "sandbox; default-src 'none'; style-src 'unsafe-inline'"


@app.post("/settings/logo", dependencies=[Depends(require_admin)])
def upload_logo(file: UploadFile = File(...), db: Session = Depends(get_db)) -> dict:
    allowed = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in allowed:
        raise HTTPException(status_code=400, detail="Nepodporovaný formát loga. Povolené sú PNG, JPG, JPEG, WEBP a SVG.")

    content = file.file.read(LOGO_MAX_BYTES + 1)  # never more than the limit (plus one byte to see that it is over)
    if len(content) > LOGO_MAX_BYTES:
        raise HTTPException(status_code=413, detail="Logo je príliš veľké (najviac 2 MB).")
    if not content:
        raise HTTPException(status_code=400, detail="Súbor s logom je prázdny")

    uploads_dir = UPLOADS_DIR
    uploads_dir.mkdir(parents=True, exist_ok=True)
    logo_path = uploads_dir / f"company_logo{suffix}"
    logo_path.write_bytes(content)

    row = ensure_settings_row(db)
    row.company_logo_url = f"/assets/company_logo{suffix}"
    db.commit()
    db.refresh(row)
    # the new logo is stored and saved: the older company_logo.* with another extension is no longer needed
    for old in uploads_dir.glob("company_logo.*"):
        try:
            if old.name != logo_path.name and old.is_file():
                old.unlink(missing_ok=True)
        except OSError as exc:  # the new logo is saved: a leftover old file must never turn that into an error
            logging.getLogger("kniha_jazd.logo").warning("could not remove the old logo file %s: %s", old.name, exc)
    return serialize_settings(row)


@app.get("/assets/{filename}", include_in_schema=False)
def assets(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    for directory in (UPLOADS_DIR, BRANDING_DIR):
        asset_path = directory / safe_name
        # only a regular file that really lives inside the directory ("..", ".", a folder, a symlink out, a name too
        # long for the file system, a NUL byte: 404, never 500)
        try:
            if safe_name in ("", ".", "..") or not asset_path.is_file():
                continue
            asset_path.resolve().relative_to(directory.resolve())
        except (OSError, ValueError):
            continue
        # nosniff for everything; an SVG opened directly in the browser may carry a script, "sandbox" gives it no origin
        # (no session, no cookies); inside an <img> a script never runs anyway
        headers = {"X-Content-Type-Options": "nosniff"}
        if asset_path.suffix.lower() == ".svg":
            headers["Content-Security-Policy"] = _SVG_ASSET_CSP
        if asset_path.name.startswith("company_logo."):
            headers["Cache-Control"] = "no-cache"  # a replaced logo (same extension) must show up at once: revalidate (ETag)
        return FileResponse(asset_path, headers=headers)
    raise HTTPException(status_code=404, detail="Súbor sa nenašiel")


def _easter_sunday(year: int) -> date:
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def get_slovak_public_holidays(year: int) -> list[tuple[date, str]]:
    easter = _easter_sunday(year)
    return [
        (date(year, 1, 1), "Deň vzniku Slovenskej republiky"),
        (date(year, 1, 6), "Zjavenie Pána"),
        (easter - timedelta(days=2), "Veľký piatok"),
        (easter + timedelta(days=1), "Veľkonočný pondelok"),
        (date(year, 5, 1), "Sviatok práce"),
        (date(year, 5, 8), "Deň víťazstva nad fašizmom"),
        (date(year, 7, 5), "Sviatok svätého Cyrila a Metoda"),
        (date(year, 8, 29), "Výročie SNP"),
        (date(year, 9, 1), "Deň Ústavy Slovenskej republiky"),
        (date(year, 9, 15), "Sedembolestná Panna Mária"),
        (date(year, 11, 1), "Sviatok všetkých svätých"),
        (date(year, 11, 17), "Deň boja za slobodu a demokraciu"),
        (date(year, 12, 24), "Štedrý deň"),
        (date(year, 12, 25), "Prvý sviatok vianočný"),
        (date(year, 12, 26), "Druhý sviatok vianočný"),
    ]


def ensure_holidays_for_year(db: Session, year: int) -> None:
    if not HOLIDAY_YEAR_MIN <= year <= HOLIDAY_YEAR_MAX:
        return  # a silly year (0, 1, 99999) must never reach date() or write rows
    existing_dates = {
        row.holiday_date
        for row in db.query(models.Holiday).filter(
            models.Holiday.holiday_date >= date(year, 1, 1),
            models.Holiday.holiday_date <= date(year, 12, 31),
        )
    }
    inserted = False
    for holiday_date, name in get_slovak_public_holidays(year):
        if holiday_date in existing_dates:
            continue
        db.add(models.Holiday(holiday_date=holiday_date, name=name))
        inserted = True
    if inserted:
        db.commit()


@app.get("/backup/export", dependencies=[Depends(require_admin)])
def export_backup_json(sections: list[str] = Query(default=[]), db: Session = Depends(get_db)) -> Response:
    payload = _build_backup_payload(db, _normalize_backup_sections(sections))
    backup_name = f"kniha_jazd_backup_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
    try:
        # allow_nan=False: NaN / Infinity are not JSON, a backup that carries them could not be read back by any other tool
        content = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
    except ValueError as exc:
        raise HTTPException(
            status_code=409,
            detail="Zálohu sa nepodarilo vytvoriť: záznam obsahuje neplatné číslo (NaN alebo nekonečno): "
            + (find_non_finite_in_export(payload) or "neznámy záznam")
            + ". Oprav ho a skús znova.",
        ) from exc
    return Response(
        content=content,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{backup_name}"'},
    )


# The handler stays async; item 4 (blocking handlers) did not change that.
@app.post("/backup/import", dependencies=[Depends(require_admin)])
async def import_backup_json(
    file: UploadFile = File(...),
    replace_existing: bool = Form(True),
    sections: list[str] = Form(default=[]),
    db: Session = Depends(get_db),
) -> dict:
    if not file.filename.lower().endswith(".json"):
        raise HTTPException(status_code=400, detail="Podporované sú iba súbory zálohy vo formáte .json")
    def _reject_non_finite(token: str):
        raise ValueError(token)

    def _finite_float(token: str) -> float:
        value = float(token)
        if value != value or value in (float("inf"), float("-inf")):  # 1e999 is written like a number but is Infinity
            raise ValueError("Infinity")
        return value

    try:
        raw_backup = (await file.read()).decode("utf-8")
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Súbor zálohy nie je platný súbor JSON") from exc
    try:
        # parse_constant: Python's json would quietly accept NaN, Infinity and -Infinity, which are not JSON
        payload = json.loads(raw_backup, parse_constant=_reject_non_finite, parse_float=_finite_float)
    except ValueError as exc:
        if exc.args and exc.args[0] in ("NaN", "Infinity", "-Infinity"):
            raise HTTPException(status_code=400, detail="Súbor zálohy obsahuje neplatné číslo (NaN alebo nekonečno). Nič sa nezmenilo.") from exc
        raise HTTPException(status_code=400, detail="Súbor zálohy nie je platný súbor JSON") from exc
    except RecursionError as exc:
        raise HTTPException(status_code=400, detail="Súbor zálohy nie je platný súbor JSON") from exc

    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Neplatný súbor zálohy: na najvyššej úrovni musí byť objekt JSON")

    try:
        check_backup_meta_sections(payload)
    except BackupNumberError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    meta = payload.get("meta")
    payload_sections = meta.get("sections") if isinstance(meta, dict) else None
    selected_sections = _normalize_backup_sections(sections or payload_sections)
    if not any(section in payload for section in selected_sections):
        raise HTTPException(status_code=400, detail="Súbor zálohy neobsahuje žiadnu z vybraných sekcií")

    is_full_restore = replace_existing and set(selected_sections) == set(BACKUP_SECTIONS)
    if is_full_restore:
        missing = [section for section in BACKUP_SECTIONS if section not in FULL_RESTORE_OPTIONAL_SECTIONS and section not in payload]
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"Úplné obnovenie vyžaduje kompletnú zálohu. Chýbajúce sekcie: {', '.join(missing)}. Nič sa nezmenilo.",
            )

    try:  # structure first: a "" or {} section must never read as "no rows" and wipe a table
        check_backup_structure(payload, selected_sections)
    except BackupNumberError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:  # numbers are checked and converted BEFORE anything is written (all or nothing)
        normalize_backup_numbers(payload, selected_sections)
    except BackupNumberError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        result = _full_restore_backup(db, payload) if is_full_restore else _merge_backup_sections(db, payload, selected_sections, replace_existing)
        db.commit()
    except Exception as exc:
        try:
            db.rollback()
        except Exception:  # a dead connection cannot even roll back; nothing was committed
            pass
        # only the type and the first line of the message reach the log: SQLAlchemy errors carry [parameters: ...] with row values (personal data)
        backup_log = logging.getLogger("kniha_jazd.backup")
        first_line = (str(exc).splitlines() or [""])[0][:300]
        backup_log.warning("backup import failed: %s: %s", type(exc).__name__, first_line, exc_info=backup_log.isEnabledFor(logging.DEBUG))
        if isinstance(exc, (OperationalError, InterfaceError, PoolTimeoutError, TimeoutError)):
            # the database did not answer: a server problem, not a bad file
            raise HTTPException(status_code=503, detail="Databáza neodpovedá, skús to znova. Nič sa nezmenilo.") from exc
        raise HTTPException(status_code=400, detail="Import zálohy zlyhal: súbor zálohy má neplatný obsah. Nič sa nezmenilo.") from exc

    return {
        "imported": True,
        **result,
    }


GEOCODE_CACHE_MAX_ENTRIES = 256
GEOCODE_PAUSE_SECONDS = 1.0  # the public geocoding service allows about one request per second
_GEOCODE_CACHE: dict[str, tuple[float, float]] = {}
_GEOCODE_LOCK = threading.Lock()


def _geocode_pause() -> None:
    """Pause between two geocode calls. Module-level so tests replace it. It sleeps a worker thread only:
    distance_estimate is a plain def and runs in the threadpool, never on the event loop."""
    time.sleep(GEOCODE_PAUSE_SECONDS)


def _geocode_key(address: str) -> str:
    return " ".join((address or "").split()).casefold()


def _http_get_json(url: str, params: dict, what: str):
    """GET JSON from an external service; failures become an HTTP status with a Slovak message."""
    try:
        with httpx.Client(timeout=15) as client:
            response = client.get(url, params=params, headers={"User-Agent": "kniha-jazd-mvp/0.2.0"})
            response.raise_for_status()
            return response.json()
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail=f"Služba na vyhľadanie {what} neodpovedala včas, skús to neskôr") from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"Služba na vyhľadanie {what} vrátila chybu {exc.response.status_code}") from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail=f"Služba na vyhľadanie {what} nie je dostupná") from exc
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=f"Služba na vyhľadanie {what} vrátila neplatnú odpoveď") from exc


def geocode_address(address: str) -> tuple[float, float]:
    key = _geocode_key(address)
    with _GEOCODE_LOCK:
        cached = _GEOCODE_CACHE.get(key)
    if cached is not None:
        return cached
    data = _http_get_json("https://nominatim.openstreetmap.org/search", {"q": address, "format": "json", "limit": 1}, "adresy")
    if not data:
        raise HTTPException(status_code=404, detail=f"Adresa sa nenašla: {address}")
    try:
        result = (float(data[0]["lat"]), float(data[0]["lon"]))
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="Služba na vyhľadanie adresy vrátila neplatnú odpoveď") from exc
    with _GEOCODE_LOCK:
        while len(_GEOCODE_CACHE) >= GEOCODE_CACHE_MAX_ENTRIES:
            _GEOCODE_CACHE.pop(next(iter(_GEOCODE_CACHE)))  # oldest first
        _GEOCODE_CACHE[key] = result
    return result


@app.get("/distance-estimate")
def distance_estimate(base_address: str, destination_address: str) -> dict:
    needs_pause = _geocode_key(base_address) not in _GEOCODE_CACHE and _geocode_key(destination_address) not in _GEOCODE_CACHE
    start_lat, start_lon = geocode_address(base_address)
    if needs_pause:
        _geocode_pause()
    end_lat, end_lon = geocode_address(destination_address)
    route_data = _http_get_json(
        f"https://router.project-osrm.org/route/v1/driving/{start_lon},{start_lat};{end_lon},{end_lat}",
        {"overview": "false"},
        "trasy",
    )
    routes = route_data.get("routes") if isinstance(route_data, dict) else None
    if not routes:
        raise HTTPException(status_code=404, detail="Trasa sa nenašla")
    try:
        one_way_km = routes[0]["distance"] / 1000.0
    except (KeyError, IndexError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="Služba na vyhľadanie trasy vrátila neplatnú odpoveď") from exc
    return {
        "one_way_km": round(one_way_km, 1),
        "roundtrip_km": round(one_way_km * 2, 1),
    }


def serialize_vehicle(vehicle: models.Vehicle) -> dict:
    return {
        "id": vehicle.id,
        "plate_number": vehicle.plate_number,
        "model": vehicle.model,
        "expected_consumption_l_per_100km": vehicle.expected_consumption_l_per_100km,
        "tank_capacity_l": vehicle.tank_capacity_l,
        "default_driver_id": vehicle.default_driver_id,
        "default_driver_name": vehicle.default_driver.full_name if vehicle.default_driver else None,
        "use_custom_customer_catalog": vehicle.use_custom_customer_catalog,
    }


def serialize_driver(driver: models.Driver) -> dict:
    return {
        "id": driver.id,
        "full_name": driver.full_name,
        "license_number": driver.license_number,
    }


def serialize_customer(customer: models.Customer) -> dict:
    catalog_name = "Globálny"
    if customer.vehicle_id and customer.vehicle:
        catalog_name = f"{customer.vehicle.plate_number} | vlastný"
    return {
        "id": customer.id,
        "name": customer.name,
        "address": customer.address,
        "distance_from_base_km": customer.distance_from_base_km,
        "active_for_generation": customer.active_for_generation,
        "vehicle_id": customer.vehicle_id,
        "source_customer_id": customer.source_customer_id,
        "catalog_name": catalog_name,
        "created_at": customer.created_at.isoformat() if customer.created_at else None,
        "updated_at": customer.updated_at.isoformat() if customer.updated_at else None,
    }


def serialize_holiday(row: models.Holiday) -> dict:
    return {
        "id": row.id,
        "holiday_date": row.holiday_date.isoformat(),
        "name": row.name,
    }


def ensure_vehicle_customer_catalog(db: Session, vehicle: models.Vehicle) -> None:
    if not vehicle.use_custom_customer_catalog:
        return
    existing = db.query(models.Customer).filter(models.Customer.vehicle_id == vehicle.id).first()
    if existing:
        return
    base_customers = db.query(models.Customer).filter(models.Customer.vehicle_id.is_(None)).order_by(models.Customer.id.asc()).all()
    for customer in base_customers:
        db.add(
            models.Customer(
                name=customer.name,
                address=customer.address,
                distance_from_base_km=customer.distance_from_base_km,
                active_for_generation=customer.active_for_generation,
                vehicle_id=vehicle.id,
                source_customer_id=customer.id,
                created_at=customer.created_at,
                updated_at=customer.updated_at,
            )
        )
    db.flush()


def serialize_month_plan(month_plan: models.MonthPlan) -> dict:
    month_km = round(sum(t.distance_km for t in month_plan.trips), 1)
    private_km = round(sum(t.distance_km for t in month_plan.trips if t.is_private), 1)
    service_target_km = generator.plan_service_target_km(month_plan)
    return {
        "id": month_plan.id,
        "vehicle_id": month_plan.vehicle_id,
        "vehicle_plate_number": month_plan.vehicle.plate_number,
        "vehicle_model": month_plan.vehicle.model,
        "driver_id": month_plan.driver_id,
        "driver_name": month_plan.driver.full_name,
        "year": month_plan.year,
        "month": month_plan.month,
        "month_name": MONTH_NAMES_SK.get(month_plan.month, str(month_plan.month)),
        "month_km": month_km,
        "base_address": month_plan.base_address,
        "start_odometer_km": month_plan.start_odometer_km,
        "end_odometer_km": month_plan.end_odometer_km,
        "private_km_enabled": month_plan.private_km_enabled,
        "private_km_ratio_percent": month_plan.private_km_ratio_percent,
        "hidden_private_km": private_km,
        "service_target_km": service_target_km,
    }


def serialize_refuel(refuel: models.Refuel) -> dict:
    return {
        "id": refuel.id,
        "month_plan_id": refuel.month_plan_id,
        "refuel_date": refuel.refuel_date.isoformat(),
        "liters": refuel.liters,
        "odometer_km": refuel.odometer_km,
        "total_price_eur": refuel.total_price_eur,
        "location_city": refuel.location_city,
        "is_foreign": refuel.is_foreign,
    }


def serialize_trip(trip: models.Trip) -> dict:
    month_name = None
    if trip.month_plan:
        month_name = MONTH_NAMES_SK.get(trip.month_plan.month, str(trip.month_plan.month))
    start_address = "" if trip.is_private else trip.start_address
    end_address = "" if trip.is_private else trip.end_address
    return {
        "id": trip.id,
        "month_plan_id": trip.month_plan_id,
        "month_name": month_name,
        "trip_date": trip.trip_date.isoformat(),
        "trip_end_date": trip.trip_end_date.isoformat() if trip.trip_end_date else None,
        "customer_id": trip.customer_id,
        "customer_name": trip.customer.name if trip.customer else None,
        "start_address": start_address,
        "end_address": end_address,
        "distance_km": trip.distance_km,
        "generated": trip.generated,
        "is_private": trip.is_private,
        "note": trip.note,
    }


def validate_trip_range(month_plan: models.MonthPlan, trip_date, trip_end_date) -> None:
    end_date = trip_end_date or trip_date
    if end_date < trip_date:
        raise HTTPException(status_code=400, detail="Dátum do nesmie byť skôr ako dátum jazdy")
    if trip_date.year != month_plan.year or trip_date.month != month_plan.month:
        raise HTTPException(status_code=400, detail="Dátum jazdy musí byť v mesiaci vybraného plánu")
    if end_date.year != month_plan.year or end_date.month != month_plan.month:
        raise HTTPException(status_code=400, detail="Dátum do musí byť v mesiaci vybraného plánu")


@app.get("/vehicles")
def list_vehicles(db: Session = Depends(get_db)) -> list[dict]:
    rows = db.query(models.Vehicle).options(joinedload(models.Vehicle.default_driver)).order_by(models.Vehicle.id.asc()).all()
    return [serialize_vehicle(r) for r in rows]


@app.get("/vehicles/consumption-summary")
def vehicle_consumption_summary(db: Session = Depends(get_db)) -> list[dict]:
    vehicles = (
        db.query(models.Vehicle)
        .options(
            joinedload(models.Vehicle.month_plans).joinedload(models.MonthPlan.trips),
            joinedload(models.Vehicle.month_plans).joinedload(models.MonthPlan.refuels),
        )
        .order_by(models.Vehicle.id.asc())
        .all()
    )
    rows: list[dict] = []
    for vehicle in vehicles:
        total_km = round(sum(t.distance_km for p in vehicle.month_plans for t in p.trips), 1)
        total_refueled_l = round(sum(r.liters for p in vehicle.month_plans for r in p.refuels), 1)
        avg = round((total_refueled_l / total_km) * 100.0, 2) if total_km > 0 else None
        rows.append(
            {
                "vehicle_id": vehicle.id,
                "plate_number": vehicle.plate_number,
                "model": vehicle.model,
                "plans_count": len(vehicle.month_plans),
                "total_km": total_km,
                "total_refueled_l": total_refueled_l,
                "average_consumption_l_per_100km": avg,
            }
        )
    return rows


def _same_identifier(a: str | None, b: str | None) -> bool:
    """Plates and licence numbers are the same when they differ only in case or surrounding spaces."""
    return (a or "").strip().casefold() == (b or "").strip().casefold()


def _plate_taken(db: Session, plate_number: str, exclude_id: int | None = None) -> bool:
    # compared in Python (the fleet is small): SQL lower() is ASCII-only on SQLite and locale-bound on PostgreSQL
    return any(
        _same_identifier(plate, plate_number)
        for vehicle_id, plate in db.query(models.Vehicle.id, models.Vehicle.plate_number).all()
        if vehicle_id != exclude_id
    )


def _licence_taken(db: Session, license_number: str, exclude_id: int | None = None) -> bool:
    return any(
        _same_identifier(licence, license_number)
        for driver_id, licence in db.query(models.Driver.id, models.Driver.license_number).all()
        if driver_id != exclude_id
    )


def _period_taken(db: Session, vehicle_id: int, year: int, month: int) -> bool:
    return (
        db.query(models.MonthPlan.id)
        .filter(models.MonthPlan.vehicle_id == vehicle_id, models.MonthPlan.year == year, models.MonthPlan.month == month)
        .first()
        is not None
    )


@app.post("/vehicles", dependencies=[Depends(require_admin)])
def create_vehicle(payload: schemas.VehicleCreate, db: Session = Depends(get_db)) -> dict:
    if payload.default_driver_id and not db.get(models.Driver, payload.default_driver_id):
        raise HTTPException(status_code=404, detail="Hlavný vodič sa nenašiel")
    duplicate = HTTPException(status_code=409, detail=f"Vozidlo so ŠPZ {payload.plate_number} už existuje")
    if _plate_taken(db, payload.plate_number):
        raise duplicate
    vehicle = models.Vehicle(**payload.model_dump())
    db.add(vehicle)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise duplicate from exc
    try:
        ensure_vehicle_customer_catalog(db, vehicle)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Vozidlo sa nepodarilo uložiť, koliduje s existujúcimi údajmi") from exc
    db.refresh(vehicle)
    return {"id": vehicle.id, "plate_number": vehicle.plate_number}


@app.put("/vehicles/{vehicle_id}", dependencies=[Depends(require_admin)])
def update_vehicle(vehicle_id: int, payload: schemas.VehicleUpdate, db: Session = Depends(get_db)) -> dict:
    vehicle = db.get(models.Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vozidlo sa nenašlo")
    if payload.default_driver_id and not db.get(models.Driver, payload.default_driver_id):
        raise HTTPException(status_code=404, detail="Hlavný vodič sa nenašiel")
    duplicate = HTTPException(status_code=409, detail=f"Vozidlo so ŠPZ {payload.plate_number} už existuje")
    # only a changed plate is checked: legacy pairs that differ in case/spaces may exist and must stay editable
    if not _same_identifier(vehicle.plate_number, payload.plate_number) and _plate_taken(db, payload.plate_number, exclude_id=vehicle_id):
        raise duplicate
    for key, value in payload.model_dump().items():
        setattr(vehicle, key, value)
    try:
        db.flush()
        ensure_vehicle_customer_catalog(db, vehicle)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _plate_taken(db, payload.plate_number, exclude_id=vehicle_id):
            raise duplicate from exc
        raise HTTPException(status_code=409, detail="Vozidlo sa nepodarilo upraviť, koliduje s existujúcimi údajmi") from exc
    db.refresh(vehicle)
    return serialize_vehicle(vehicle)


def _num_sk(value: float) -> str:
    """Number for a Slovak sentence: decimal comma, no trailing zeros (612,4 / 700)."""
    text = f"{round(float(value), 2):.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


BLOCKER_VEHICLE_IN_MONTH_PLANS = "používa sa v mesačných plánoch"


def _vehicle_delete_blocker(db: Session, vehicle_id: int) -> str | None:
    """Why a vehicle cannot be deleted, or None. The schema refers to a vehicle from month_plans.vehicle_id and
    customers.vehicle_id (its own catalog, deleted with it); those catalog customers may in turn be used by trips."""
    if db.query(models.MonthPlan).filter(models.MonthPlan.vehicle_id == vehicle_id).first():
        return BLOCKER_VEHICLE_IN_MONTH_PLANS
    catalog_ids = db.query(models.Customer.id).filter(models.Customer.vehicle_id == vehicle_id)
    if db.query(models.Trip).filter(models.Trip.customer_id.in_(catalog_ids)).first():
        return "zákazníci z vlastného číselníka sa používajú v jazdách"
    return None


def _delete_vehicle_rows(db: Session, vehicle: models.Vehicle) -> None:
    catalog_ids = [row[0] for row in db.query(models.Customer.id).filter(models.Customer.vehicle_id == vehicle.id).all()]
    if catalog_ids:
        _detach_customer_copies(db, catalog_ids)
        db.query(models.Customer).filter(models.Customer.id.in_(catalog_ids)).delete(synchronize_session=False)
    db.delete(vehicle)


@app.delete("/vehicles/{vehicle_id}", dependencies=[Depends(require_admin)])
def delete_vehicle(vehicle_id: int, db: Session = Depends(get_db)) -> dict:
    vehicle = db.get(models.Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vozidlo sa nenašlo")
    blocker = _vehicle_delete_blocker(db, vehicle_id)
    if blocker == BLOCKER_VEHICLE_IN_MONTH_PLANS:
        raise HTTPException(status_code=409, detail="Vozidlo sa nedá zmazať, používa sa v mesačných plánoch")
    if blocker:
        raise HTTPException(status_code=409, detail="Vozidlo sa nedá zmazať, zákazníci z jeho vlastného číselníka sa používajú v jazdách")
    _delete_vehicle_rows(db, vehicle)
    db.commit()
    return {"deleted": True, "id": vehicle_id}


@app.post("/drivers", dependencies=[Depends(require_admin)])
def create_driver(payload: schemas.DriverCreate, db: Session = Depends(get_db)) -> dict:
    duplicate = HTTPException(status_code=409, detail=f"Vodič s číslom preukazu {payload.license_number} už existuje")
    if _licence_taken(db, payload.license_number):
        raise duplicate
    driver = models.Driver(**payload.model_dump())
    db.add(driver)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise duplicate from exc
    db.refresh(driver)
    return {"id": driver.id, "full_name": driver.full_name}


@app.get("/drivers")
def list_drivers(db: Session = Depends(get_db)) -> list[dict]:
    rows = db.query(models.Driver).order_by(models.Driver.id.asc()).all()
    return [serialize_driver(r) for r in rows]


@app.put("/drivers/{driver_id}", dependencies=[Depends(require_admin)])
def update_driver(driver_id: int, payload: schemas.DriverUpdate, db: Session = Depends(get_db)) -> dict:
    driver = db.get(models.Driver, driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Vodič sa nenašiel")
    duplicate = HTTPException(status_code=409, detail=f"Vodič s číslom preukazu {payload.license_number} už existuje")
    if not _same_identifier(driver.license_number, payload.license_number) and _licence_taken(db, payload.license_number, exclude_id=driver_id):
        raise duplicate
    for key, value in payload.model_dump().items():
        setattr(driver, key, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _licence_taken(db, payload.license_number, exclude_id=driver_id):
            raise duplicate from exc
        raise HTTPException(status_code=409, detail="Vodiča sa nepodarilo upraviť, koliduje s existujúcimi údajmi") from exc
    db.refresh(driver)
    return serialize_driver(driver)


@app.delete("/drivers/{driver_id}", dependencies=[Depends(require_admin)])
def delete_driver(driver_id: int, db: Session = Depends(get_db)) -> dict:
    driver = db.get(models.Driver, driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Vodič sa nenašiel")
    if db.query(models.MonthPlan).filter(models.MonthPlan.driver_id == driver_id).first():
        raise HTTPException(status_code=409, detail="Vodič sa nedá zmazať, používa sa v mesačných plánoch")
    if db.query(models.Vehicle).filter(models.Vehicle.default_driver_id == driver_id).first():
        raise HTTPException(status_code=409, detail="Vodič sa nedá zmazať, je nastavený ako hlavný vodič vozidla")
    db.delete(driver)
    db.commit()
    return {"deleted": True, "id": driver_id}


@app.post("/customers")
def create_customer(payload: schemas.CustomerCreate, db: Session = Depends(get_db)) -> dict:
    if payload.vehicle_id and not db.get(models.Vehicle, payload.vehicle_id):
        raise HTTPException(status_code=404, detail="Vozidlo sa nenašlo")
    customer = models.Customer(**payload.model_dump())
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return {"id": customer.id, "name": customer.name}


@app.get("/customers")
def list_customers(
    sort_by: Literal["name", "distance", "created_at", "updated_at"] = "name",
    sort_dir: Literal["asc", "desc"] = "asc",
    vehicle_id: int | None = None,
    all_catalogs: bool = False,
    db: Session = Depends(get_db),
) -> list[dict]:
    sort_column = {
        "name": models.Customer.name,
        "distance": models.Customer.distance_from_base_km,
        "created_at": models.Customer.created_at,
        "updated_at": models.Customer.updated_at,
    }[sort_by]
    order_expr = sort_column.asc() if sort_dir == "asc" else sort_column.desc()
    query = db.query(models.Customer).options(joinedload(models.Customer.vehicle))
    if not all_catalogs:
        if vehicle_id is None:
            query = query.filter(models.Customer.vehicle_id.is_(None))
        else:
            query = query.filter(models.Customer.vehicle_id == vehicle_id)
    rows = query.order_by(order_expr, models.Customer.id.asc()).all()
    return [serialize_customer(r) for r in rows]


@app.put("/customers/{customer_id}")
def update_customer(customer_id: int, payload: schemas.CustomerUpdate, db: Session = Depends(get_db)) -> dict:
    customer = db.get(models.Customer, customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Zákazník sa nenašiel")
    if payload.vehicle_id and not db.get(models.Vehicle, payload.vehicle_id):
        raise HTTPException(status_code=404, detail="Vozidlo sa nenašlo")
    for key, value in payload.model_dump().items():
        setattr(customer, key, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Zákazníka sa nepodarilo upraviť, koliduje s existujúcimi údajmi") from exc
    db.refresh(customer)
    return serialize_customer(customer)


@app.post("/customers/bulk-generation")
def bulk_update_customer_generation(payload: schemas.BulkCustomerGenerationUpdate, db: Session = Depends(get_db)) -> dict:
    rows = db.query(models.Customer).filter(models.Customer.id.in_(payload.ids)).all()
    if not rows:
        raise HTTPException(status_code=404, detail="Nenašli sa žiadni zákazníci")
    for row in rows:
        row.active_for_generation = payload.active_for_generation
    db.commit()
    return {
        "updated": len(rows),
        "active_for_generation": payload.active_for_generation,
    }


def _detach_customer_copies(db: Session, customer_ids: list[int]) -> None:
    """Null source_customer_id on copies of the given customers. updated_at is set to itself so that
    the column's onupdate does not stamp the copies as edited."""
    db.query(models.Customer).filter(models.Customer.source_customer_id.in_(customer_ids)).update(
        {"source_customer_id": None, "updated_at": models.Customer.updated_at},
        synchronize_session=False,
    )


@app.delete("/customers/{customer_id}")
def delete_customer(customer_id: int, db: Session = Depends(get_db)) -> dict:
    customer = db.get(models.Customer, customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Zákazník sa nenašiel")
    if db.query(models.Trip).filter(models.Trip.customer_id == customer_id).first():
        raise HTTPException(status_code=409, detail="Zákazník sa nedá zmazať, používa sa v jazdách")
    _detach_customer_copies(db, [customer_id])
    db.delete(customer)
    db.commit()
    return {"deleted": True, "id": customer_id}


CSV_IMPORT_MAX_BYTES = 2 * 1024 * 1024
CSV_IMPORT_MAX_ROWS = 1000


@app.post("/customers/import-csv")
def import_customers_csv(
    file: UploadFile = File(...),
    name_column: str | None = Form(default=None),
    address_column: str | None = Form(default=None),
    distance_column: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> dict:
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Podporované sú iba súbory .csv")

    raw = file.file.read(CSV_IMPORT_MAX_BYTES + 1)
    if len(raw) > CSV_IMPORT_MAX_BYTES:
        raise HTTPException(status_code=413, detail=f"Súbor CSV je príliš veľký, najviac je {CSV_IMPORT_MAX_BYTES // (1024 * 1024)} MB")
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="Súbor CSV nie je v kódovaní UTF-8. V Exceli ho ulož ako „CSV UTF-8“.")
    preview_line = content.splitlines()[0] if content.splitlines() else ""
    # the delimiter that splits the header into more fields (csv itself decides what is quoted); a tie goes to ","
    comma_fields = len(next(csv.reader([preview_line], delimiter=","), []))
    semicolon_fields = len(next(csv.reader([preview_line], delimiter=";"), []))
    delimiter = ";" if semicolon_fields > comma_fields else ","
    reader = csv.DictReader(StringIO(content), delimiter=delimiter)
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="Súbor CSV nemá hlavičku")

    normalized_fields = {f.lower().strip(): f for f in reader.fieldnames}
    name_key = name_column if name_column in reader.fieldnames else normalized_fields.get("name") or normalized_fields.get("nazov")
    addr_key = address_column if address_column in reader.fieldnames else normalized_fields.get("address") or normalized_fields.get("adresa")
    if distance_column and distance_column in reader.fieldnames:
        dist_key = distance_column
    else:
        dist_key = (
            normalized_fields.get("distance_from_base_km")
            or normalized_fields.get("distance_km")
            or normalized_fields.get("vzdialenost_km")
        )
    if not name_key or not addr_key:
        raise HTTPException(status_code=400, detail="Súbor CSV musí obsahovať stĺpce name/nazov a address/adresa")

    data_rows = list(islice(reader, CSV_IMPORT_MAX_ROWS + 1))  # stops reading at the first row over the limit
    if len(data_rows) > CSV_IMPORT_MAX_ROWS:
        raise HTTPException(
            status_code=422,
            detail=f"Súbor CSV má príliš veľa riadkov (viac ako {CSV_IMPORT_MAX_ROWS}), najviac je {CSV_IMPORT_MAX_ROWS} dátových riadkov",
        )

    settings_row = ensure_settings_row(db)
    created = 0
    updated = 0
    failed = 0
    errors: list[dict] = []

    seen_keys: set[tuple[str, str]] = set()
    name_limit = models.Customer.__table__.c.name.type.length
    address_limit = models.Customer.__table__.c.address.type.length

    for row_idx, row in enumerate(data_rows, start=2):
        name = (row.get(name_key) or "").strip()
        address = (row.get(addr_key) or "").strip()
        if not name or not address:
            failed += 1
            errors.append({"row": row_idx, "reason": "chýba názov alebo adresa"})
            continue
        if len(name) > name_limit:
            failed += 1
            errors.append({"row": row_idx, "reason": f"názov je dlhší ako {name_limit} znakov"})
            continue
        if len(address) > address_limit:
            failed += 1
            errors.append({"row": row_idx, "reason": f"adresa je dlhšia ako {address_limit} znakov"})
            continue
        # The session does not autoflush, so a row added earlier in this file is invisible to the query below: remember it.
        key = (name, address)
        if key in seen_keys:
            failed += 1
            errors.append({"row": row_idx, "reason": "duplicita v súbore"})
            continue
        distance_value = (row.get(dist_key) or "").strip() if dist_key else ""
        distance_km: float | None = None
        if distance_value:
            try:
                distance_km = float(distance_value.replace(",", "."))
            except ValueError:
                # a supplied but unreadable distance is a failed row like the other bad numbers: never replaced by an estimate
                failed += 1
                errors.append({"row": row_idx, "reason": f"neplatná vzdialenosť: {distance_value}"})
                continue
            if distance_km is not None:
                # the SAME rule as POST /customers (CustomerCreate.distance_from_base_km): a number that is not valid
                # is a failed row, never silently replaced by an estimate and never stored
                try:
                    schemas.DISTANCE_KM_ADAPTER.validate_python(distance_km)
                except ValidationError as exc:
                    failed += 1
                    errors.append({"row": row_idx, "reason": f"neplatná vzdialenosť: {distance_value}. {_translate_validation_error(exc.errors()[0])}"})
                    continue
        if distance_km is None and settings_row.company_base_address:
            try:
                estimate = distance_estimate(settings_row.company_base_address, address)
                distance_km = estimate["one_way_km"]
            except Exception:
                distance_km = None
        if distance_km is None:
            failed += 1
            errors.append({"row": row_idx, "reason": "vzdialenosť chýba a automatický odhad zlyhal"})
            continue

        seen_keys.add(key)
        existing = db.query(models.Customer).filter(models.Customer.name == name, models.Customer.address == address).first()
        if existing:
            existing.distance_from_base_km = distance_km
            updated += 1
        else:
            db.add(models.Customer(name=name, address=address, distance_from_base_km=distance_km))
            created += 1

    db.commit()
    return {
        "created": created,
        "updated": updated,
        "failed": failed,
        "errors": errors[:100],
        # the true totals: `errors` lists only the first 100 entries, and one row can give two entries
        "errors_total": len(errors),
        "problem_rows": len({entry["row"] for entry in errors}),
        "detected_columns": reader.fieldnames,
        "used_mapping": {"name": name_key, "address": addr_key, "distance": dist_key},
    }


@app.post("/month-plans")
def create_month_plan(payload: schemas.MonthPlanCreate, db: Session = Depends(get_db)) -> dict:
    vehicle = db.get(models.Vehicle, payload.vehicle_id)
    driver = db.get(models.Driver, payload.driver_id)
    if not vehicle or not driver:
        raise HTTPException(status_code=404, detail="Vozidlo alebo vodič sa nenašli")

    start_odometer_km = resolve_month_plan_start_odometer(
        db,
        payload.vehicle_id,
        payload.year,
        payload.month,
        payload.start_odometer_km,
    )
    end_odometer_km = resolve_month_plan_end_odometer(payload.end_odometer_km, start_odometer_km)
    if end_odometer_km < start_odometer_km:
        raise HTTPException(status_code=400, detail="Konečný stav tachometra nesmie byť nižší ako začiatočný stav")

    duplicate = HTTPException(status_code=409, detail=f"Plán pre vozidlo na {payload.month}/{payload.year} už existuje")
    if _period_taken(db, payload.vehicle_id, payload.year, payload.month):
        raise duplicate
    month_plan = models.MonthPlan(**(payload.model_dump() | {"start_odometer_km": start_odometer_km, "end_odometer_km": end_odometer_km}))
    db.add(month_plan)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise duplicate from exc
    db.refresh(month_plan)
    return {"id": month_plan.id, "year": month_plan.year, "month": month_plan.month}


def find_previous_month_plan(db: Session, vehicle_id: int, year: int, month: int) -> models.MonthPlan | None:
    previous_year = year - 1 if month == 1 else year
    previous_month = 12 if month == 1 else month - 1
    return (
        db.query(models.MonthPlan)
        .filter(
            models.MonthPlan.vehicle_id == vehicle_id,
            models.MonthPlan.year == previous_year,
            models.MonthPlan.month == previous_month,
        )
        .first()
    )


def resolve_month_plan_start_odometer(
    db: Session,
    vehicle_id: int,
    year: int,
    month: int,
    start_odometer_km: int | None,
) -> int:
    if start_odometer_km is not None:
        return start_odometer_km
    previous_plan = find_previous_month_plan(db, vehicle_id, year, month)
    if not previous_plan or previous_plan.end_odometer_km is None:
        raise HTTPException(
            status_code=400,
            detail="Začiatočný stav tachometra je povinný, ak pre vozidlo neexistuje plán na predchádzajúci mesiac",
        )
    return previous_plan.end_odometer_km


def resolve_month_plan_end_odometer(end_odometer_km: int | None, start_odometer_km: int) -> int:
    return start_odometer_km if end_odometer_km is None else end_odometer_km


@app.get("/month-plans")
def list_month_plans(
    year: int | None = Query(default=None, ge=HOLIDAY_YEAR_MIN, le=HOLIDAY_YEAR_MAX),
    month: int | None = None,
    vehicle_id: int | None = None,
    driver_id: int | None = None,
    db: Session = Depends(get_db),
) -> list[dict]:
    query = db.query(models.MonthPlan).options(
        joinedload(models.MonthPlan.vehicle),
        joinedload(models.MonthPlan.driver),
        joinedload(models.MonthPlan.trips),
    )
    if year is not None:
        query = query.filter(models.MonthPlan.year == year)
    if month is not None:
        query = query.filter(models.MonthPlan.month == month)
    if vehicle_id is not None:
        query = query.filter(models.MonthPlan.vehicle_id == vehicle_id)
    if driver_id is not None:
        query = query.filter(models.MonthPlan.driver_id == driver_id)
    rows = query.order_by(models.MonthPlan.id.desc()).all()
    return [serialize_month_plan(r) for r in rows]


@app.put("/month-plans/{month_plan_id}")
def update_month_plan(month_plan_id: int, payload: schemas.MonthPlanUpdate, db: Session = Depends(get_db)) -> dict:
    month_plan = db.get(models.MonthPlan, month_plan_id)
    if not month_plan:
        raise HTTPException(status_code=404, detail="Mesačný plán sa nenašiel")
    if not db.get(models.Vehicle, payload.vehicle_id):
        raise HTTPException(status_code=404, detail="Vozidlo sa nenašlo")
    if not db.get(models.Driver, payload.driver_id):
        raise HTTPException(status_code=404, detail="Vodič sa nenašiel")

    start_odometer_km = resolve_month_plan_start_odometer(
        db,
        payload.vehicle_id,
        payload.year,
        payload.month,
        payload.start_odometer_km,
    )
    end_odometer_km = resolve_month_plan_end_odometer(payload.end_odometer_km, start_odometer_km)
    if end_odometer_km < start_odometer_km:
        raise HTTPException(status_code=400, detail="Konečný stav tachometra nesmie byť nižší ako začiatočný stav")

    for key, value in (payload.model_dump() | {"start_odometer_km": start_odometer_km, "end_odometer_km": end_odometer_km}).items():
        setattr(month_plan, key, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Plán pre vozidlo na toto obdobie už existuje") from exc
    db.refresh(month_plan)
    return serialize_month_plan(month_plan)


@app.delete("/month-plans/{month_plan_id}")
def delete_month_plan(month_plan_id: int, db: Session = Depends(get_db)) -> dict:
    month_plan = db.get(models.MonthPlan, month_plan_id)
    if not month_plan:
        raise HTTPException(status_code=404, detail="Mesačný plán sa nenašiel")
    db.delete(month_plan)
    db.commit()
    return {"deleted": True, "id": month_plan_id}


def resolve_month_plan_for_refuel(payload: schemas.RefuelCreate, db: Session) -> models.MonthPlan:
    if payload.month_plan_id:
        month_plan = (
            db.query(models.MonthPlan)
            .options(joinedload(models.MonthPlan.vehicle))
            .filter(models.MonthPlan.id == payload.month_plan_id)
            .first()
        )
        if not month_plan:
            raise HTTPException(status_code=404, detail="Mesačný plán sa nenašiel")
        return month_plan

    if not payload.vehicle_id:
        raise HTTPException(status_code=400, detail="Zadaj mesačný plán alebo vozidlo")

    month_plan = (
        db.query(models.MonthPlan)
        .options(joinedload(models.MonthPlan.vehicle))
        .filter(
            models.MonthPlan.vehicle_id == payload.vehicle_id,
            models.MonthPlan.year == payload.refuel_date.year,
            models.MonthPlan.month == payload.refuel_date.month,
        )
        .first()
    )
    if not month_plan:
        raise HTTPException(
            status_code=404,
            detail="Pre vybrané vozidlo a dátum tankovania sa nenašiel mesačný plán",
        )
    return month_plan


@app.post("/refuels/scan")
async def scan_refuel(request: Request):
    """Receipt scan: raw body, nothing is stored (all logic in app/receipts.py)."""
    return await receipts.handle_scan(request)


@app.post("/refuels")
def create_refuel(payload: schemas.RefuelCreate, db: Session = Depends(get_db)) -> dict:
    month_plan = resolve_month_plan_for_refuel(payload, db)
    if payload.liters > month_plan.vehicle.tank_capacity_l:
        raise HTTPException(
            status_code=400,
            detail=f"Natankované litre presahujú kapacitu nádrže ({_num_sk(month_plan.vehicle.tank_capacity_l)}\u00a0l)",
        )

    refuel_data = payload.model_dump(exclude={"vehicle_id"})
    refuel_data["month_plan_id"] = month_plan.id
    refuel = models.Refuel(**refuel_data)
    db.add(refuel)
    db.commit()
    db.refresh(refuel)
    return {"id": refuel.id, "liters": refuel.liters, "month_plan_id": refuel.month_plan_id}


@app.get("/month-plans/{month_plan_id}/refuels")
def list_refuels(month_plan_id: int, db: Session = Depends(get_db)) -> list[dict]:
    if not db.get(models.MonthPlan, month_plan_id):
        raise HTTPException(status_code=404, detail="Mesačný plán sa nenašiel")

    rows = (
        db.query(models.Refuel)
        .filter(models.Refuel.month_plan_id == month_plan_id)
        .order_by(models.Refuel.refuel_date.asc(), models.Refuel.id.asc())
        .all()
    )
    return [serialize_refuel(r) for r in rows]


@app.put("/refuels/{refuel_id}")
def update_refuel(refuel_id: int, payload: schemas.RefuelUpdate, db: Session = Depends(get_db)) -> dict:
    refuel = db.get(models.Refuel, refuel_id)
    if not refuel:
        raise HTTPException(status_code=404, detail="Tankovanie sa nenašlo")
    month_plan = resolve_month_plan_for_refuel(payload, db)
    if payload.liters > month_plan.vehicle.tank_capacity_l:
        raise HTTPException(
            status_code=400,
            detail=f"Natankované litre presahujú kapacitu nádrže ({_num_sk(month_plan.vehicle.tank_capacity_l)}\u00a0l)",
        )

    update_data = payload.model_dump(exclude={"vehicle_id"})
    update_data["month_plan_id"] = month_plan.id
    for key, value in update_data.items():
        setattr(refuel, key, value)
    db.commit()
    db.refresh(refuel)
    return serialize_refuel(refuel)


@app.delete("/refuels/{refuel_id}")
def delete_refuel(refuel_id: int, db: Session = Depends(get_db)) -> dict:
    refuel = db.get(models.Refuel, refuel_id)
    if not refuel:
        raise HTTPException(status_code=404, detail="Tankovanie sa nenašlo")
    db.delete(refuel)
    db.commit()
    return {"deleted": True, "id": refuel_id}


@app.post("/trips")
def create_trip(payload: schemas.TripCreate, db: Session = Depends(get_db)) -> dict:
    month_plan = db.get(models.MonthPlan, payload.month_plan_id)
    if not month_plan:
        raise HTTPException(status_code=404, detail="Mesačný plán sa nenašiel")
    if payload.customer_id and not db.get(models.Customer, payload.customer_id):
        raise HTTPException(status_code=404, detail="Zákazník sa nenašiel")
    validate_trip_range(month_plan, payload.trip_date, payload.trip_end_date)

    trip = models.Trip(**payload.model_dump(), generated=False)
    db.add(trip)
    db.commit()
    db.refresh(trip)
    return {"id": trip.id, "distance_km": trip.distance_km}


@app.get("/month-plans/{month_plan_id}/trips")
def list_trips(month_plan_id: int, db: Session = Depends(get_db)) -> list[dict]:
    if not db.get(models.MonthPlan, month_plan_id):
        raise HTTPException(status_code=404, detail="Mesačný plán sa nenašiel")

    rows = (
        db.query(models.Trip)
        .options(joinedload(models.Trip.customer))
        .filter(models.Trip.month_plan_id == month_plan_id)
        .order_by(models.Trip.trip_date.asc(), models.Trip.id.asc())
        .all()
    )
    return [serialize_trip(r) for r in rows]


def _fuel_estimates(db: Session, trips: list[models.Trip]) -> dict[int, dict]:
    """Informational fuel estimate per MANUAL, NON-PRIVATE trip (see app/fuel.py). Read-only: nothing is stored.
    One query for the vehicles and one for their refuels (refuels hang off month plans, so a refuel of an earlier
    month plan of the same vehicle can price a later trip)."""
    manual = [t for t in trips if not t.generated and not t.is_private]
    vehicle_ids = {t.month_plan.vehicle_id for t in manual}
    consumption: dict[int, float] = {}
    refuels_by_vehicle: dict[int, list[models.Refuel]] = {}
    if vehicle_ids:
        for vehicle in db.query(models.Vehicle).filter(models.Vehicle.id.in_(vehicle_ids)).all():
            consumption[vehicle.id] = vehicle.expected_consumption_l_per_100km
        rows = (
            db.query(models.Refuel, models.MonthPlan.vehicle_id)
            .join(models.MonthPlan, models.MonthPlan.id == models.Refuel.month_plan_id)
            .filter(models.MonthPlan.vehicle_id.in_(vehicle_ids))
            .all()
        )
        for refuel, vehicle_id in rows:
            refuels_by_vehicle.setdefault(vehicle_id, []).append(refuel)
    estimates: dict[int, dict] = {}
    for trip in manual:
        vid = trip.month_plan.vehicle_id
        estimates[trip.id] = fuel.estimate_trip_fuel(trip.distance_km, consumption.get(vid), refuels_by_vehicle.get(vid, []), trip.trip_date)
    return estimates


@app.get("/trips")
def list_all_trips(
    month_plan_id: int | None = None,
    year: int | None = Query(default=None, ge=HOLIDAY_YEAR_MIN, le=HOLIDAY_YEAR_MAX),
    month: int | None = None,
    vehicle_id: int | None = None,
    driver_id: int | None = None,
    mode: Literal["all", "manual", "generated", "private"] = "all",
    fuel_estimate: bool = False,
    db: Session = Depends(get_db),
) -> list[dict]:
    query = (
        db.query(models.Trip)
        .join(models.MonthPlan, models.MonthPlan.id == models.Trip.month_plan_id)
        .options(joinedload(models.Trip.customer), joinedload(models.Trip.month_plan))
    )
    if month_plan_id is not None:
        query = query.filter(models.Trip.month_plan_id == month_plan_id)
    if year is not None:
        query = query.filter(models.MonthPlan.year == year)
    if month is not None:
        query = query.filter(models.MonthPlan.month == month)
    if vehicle_id is not None:
        query = query.filter(models.MonthPlan.vehicle_id == vehicle_id)
    if driver_id is not None:
        query = query.filter(models.MonthPlan.driver_id == driver_id)
    if mode == "manual":
        query = query.filter(models.Trip.generated.is_(False), models.Trip.is_private.is_(False))
    elif mode == "generated":
        query = query.filter(models.Trip.generated.is_(True), models.Trip.is_private.is_(False))
    elif mode == "private":
        query = query.filter(models.Trip.is_private.is_(True))

    rows = query.order_by(models.Trip.trip_date.asc(), models.Trip.id.asc()).all()
    if not fuel_estimate:
        return [serialize_trip(r) for r in rows]
    # Opt-in: the same list, each row with one extra key "fuel_estimate" (object for manual non-private rows, else null)
    estimates = _fuel_estimates(db, rows)
    return [{**serialize_trip(r), "fuel_estimate": estimates.get(r.id)} for r in rows]


@app.put("/trips/{trip_id}")
def update_trip(trip_id: int, payload: schemas.TripUpdate, db: Session = Depends(get_db)) -> dict:
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(status_code=404, detail="Jazda sa nenašla")
    month_plan = db.get(models.MonthPlan, payload.month_plan_id)
    if not month_plan:
        raise HTTPException(status_code=404, detail="Mesačný plán sa nenašiel")
    if payload.customer_id and not db.get(models.Customer, payload.customer_id):
        raise HTTPException(status_code=404, detail="Zákazník sa nenašiel")
    validate_trip_range(month_plan, payload.trip_date, payload.trip_end_date)

    generated_flag = trip.generated
    for key, value in payload.model_dump().items():
        setattr(trip, key, value)
    trip.generated = generated_flag
    db.commit()
    db.refresh(trip)
    return serialize_trip(trip)


@app.delete("/trips/{trip_id}")
def delete_trip(trip_id: int, db: Session = Depends(get_db)) -> dict:
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(status_code=404, detail="Jazda sa nenašla")
    db.delete(trip)
    db.commit()
    return {"deleted": True, "id": trip_id}


@app.post("/vehicles/bulk-delete", dependencies=[Depends(require_admin)])
def bulk_delete_vehicles(payload: schemas.BulkDeleteRequest, db: Session = Depends(get_db)) -> dict:
    deleted = 0
    skipped: list[dict] = []
    for entity_id in payload.ids:
        vehicle = db.get(models.Vehicle, entity_id)
        if not vehicle:
            continue
        blocker = _vehicle_delete_blocker(db, entity_id)
        if blocker:
            skipped.append({"id": entity_id, "reason": blocker})
            continue
        _delete_vehicle_rows(db, vehicle)
        db.flush()
        deleted += 1
    db.commit()
    return {"deleted": deleted, "skipped": skipped}


@app.post("/drivers/bulk-delete", dependencies=[Depends(require_admin)])
def bulk_delete_drivers(payload: schemas.BulkDeleteRequest, db: Session = Depends(get_db)) -> dict:
    deleted = 0
    skipped: list[dict] = []
    for entity_id in payload.ids:
        driver = db.get(models.Driver, entity_id)
        if not driver:
            continue
        if db.query(models.MonthPlan).filter(models.MonthPlan.driver_id == entity_id).first():
            skipped.append({"id": entity_id, "reason": "používa sa v mesačných plánoch"})
            continue
        if db.query(models.Vehicle).filter(models.Vehicle.default_driver_id == entity_id).first():
            skipped.append({"id": entity_id, "reason": "je hlavným vodičom vozidla"})
            continue
        db.delete(driver)
        deleted += 1
    db.commit()
    return {"deleted": deleted, "skipped": skipped}


@app.post("/customers/bulk-delete")
def bulk_delete_customers(payload: schemas.BulkDeleteRequest, db: Session = Depends(get_db)) -> dict:
    deleted = 0
    skipped: list[dict] = []
    for entity_id in payload.ids:
        customer = db.get(models.Customer, entity_id)
        if not customer:
            continue
        if db.query(models.Trip).filter(models.Trip.customer_id == entity_id).first():
            skipped.append({"id": entity_id, "reason": "používa sa v jazdách"})
            continue
        _detach_customer_copies(db, [entity_id])
        db.delete(customer)
        deleted += 1
    db.commit()
    return {"deleted": deleted, "skipped": skipped}


@app.post("/month-plans/bulk-delete")
def bulk_delete_month_plans(payload: schemas.BulkDeleteRequest, db: Session = Depends(get_db)) -> dict:
    deleted = 0
    for entity_id in payload.ids:
        row = db.get(models.MonthPlan, entity_id)
        if not row:
            continue
        db.delete(row)
        deleted += 1
    db.commit()
    return {"deleted": deleted}


@app.post("/refuels/bulk-delete")
def bulk_delete_refuels(payload: schemas.BulkDeleteRequest, db: Session = Depends(get_db)) -> dict:
    deleted = 0
    for entity_id in payload.ids:
        row = db.get(models.Refuel, entity_id)
        if not row:
            continue
        db.delete(row)
        deleted += 1
    db.commit()
    return {"deleted": deleted}


@app.post("/trips/bulk-delete")
def bulk_delete_trips(payload: schemas.BulkDeleteRequest, db: Session = Depends(get_db)) -> dict:
    deleted = 0
    for entity_id in payload.ids:
        row = db.get(models.Trip, entity_id)
        if not row:
            continue
        db.delete(row)
        deleted += 1
    db.commit()
    return {"deleted": deleted}


@app.post("/month-plans/{month_plan_id}/generate", response_model=schemas.GenerateResponse)
def generate_month_trips(
    month_plan_id: int,
    payload: schemas.GenerateOptions | None = None,
    db: Session = Depends(get_db),
) -> schemas.GenerateResponse:
    month_plan = db.get(models.MonthPlan, month_plan_id)
    if not month_plan:
        raise HTTPException(status_code=404, detail="Mesačný plán sa nenašiel")
    ensure_holidays_for_year(db, month_plan.year)
    if payload is not None:
        month_plan.private_km_enabled = payload.private_km_enabled
        month_plan.private_km_ratio_percent = payload.private_km_ratio_percent
        db.commit()
        db.refresh(month_plan)

    generated_trips, generated_km = generator.generate_missing_trips(db, month_plan)

    all_trips = db.query(models.Trip).filter(models.Trip.month_plan_id == month_plan_id).all()
    target_km = month_plan.end_odometer_km - month_plan.start_odometer_km
    hidden_private_km = round(sum(t.distance_km for t in all_trips if t.is_private), 1)
    service_target_km = generator.plan_service_target_km(month_plan)
    recorded_service_km = round(sum(t.distance_km for t in all_trips if not t.is_private), 1)
    total_km = round(recorded_service_km + hidden_private_km, 1)
    total_refueled = round(sum(r.liters for r in month_plan.refuels), 1)
    estimated_fuel = round((target_km * month_plan.vehicle.expected_consumption_l_per_100km) / 100.0, 1)

    warning = None
    delta = round(total_refueled - estimated_fuel, 1)
    if abs(delta) > 10:
        warning = (
            "Rozdiel medzi odhadovanou spotrebou a tankovaním je väčší ako 10\u00a0l. "
            "Skontroluj ručné jazdy alebo spotrebu vozidla."
        )

    km_difference = round(total_km - target_km, 1)
    if abs(km_difference) >= 1.0:  # the generator itself tolerates 0.2 km
        direction = "viac" if km_difference > 0 else "menej"
        km_warning = (
            f"Spolu km za mesiac: {_num_sk(total_km)}, plán na mesiac: {_num_sk(target_km)}\u00a0km "
            f"({direction} o {_num_sk(abs(km_difference))}\u00a0km)."
        )
        warning = f"{warning} {km_warning}" if warning else km_warning

    return schemas.GenerateResponse(
        generated_trips=generated_trips,
        generated_km=generated_km,
        target_km=target_km,
        service_target_km=service_target_km,
        hidden_private_km=hidden_private_km,
        recorded_service_km=recorded_service_km,
        total_km_including_private=total_km,
        total_trips_after_generation=len(all_trips),
        estimated_fuel_l=estimated_fuel,
        refueled_l=total_refueled,
        warning=warning,
    )


@app.get("/month-plans/{month_plan_id}/report", response_model=schemas.MonthReport)
def get_month_report(month_plan_id: int, db: Session = Depends(get_db)) -> schemas.MonthReport:
    month_plan = db.get(models.MonthPlan, month_plan_id)
    if not month_plan:
        raise HTTPException(status_code=404, detail="Mesačný plán sa nenašiel")

    all_trips = db.query(models.Trip).filter(models.Trip.month_plan_id == month_plan_id).all()
    recorded_service_km = round(sum(t.distance_km for t in all_trips if not t.is_private), 1)
    target_km = month_plan.end_odometer_km - month_plan.start_odometer_km
    hidden_private_km = round(sum(t.distance_km for t in all_trips if t.is_private), 1)
    service_target_km = generator.plan_service_target_km(month_plan)
    total_km = round(recorded_service_km + hidden_private_km, 1)
    refueled_l = round(sum(r.liters for r in month_plan.refuels), 1)
    estimated_fuel_l = round((target_km * month_plan.vehicle.expected_consumption_l_per_100km) / 100.0, 1)
    avg_consumption = round((refueled_l / total_km) * 100.0, 2) if total_km > 0 else None

    return schemas.MonthReport(
        month_plan_id=month_plan.id,
        target_km=target_km,
        total_km=total_km,
        recorded_service_km=recorded_service_km,
        hidden_private_km=hidden_private_km,
        service_target_km=service_target_km,
        refueled_l=refueled_l,
        estimated_fuel_l=estimated_fuel_l,
        fuel_difference_l=round(refueled_l - estimated_fuel_l, 1),
        average_consumption_l_per_100km=avg_consumption,
        trips_count=len(all_trips),
    )


@app.get("/month-plans/{month_plan_id}/trips.csv")
def export_trips_csv(
    month_plan_id: int,
    mode: Literal["all", "manual", "generated", "private"] = "all",
    db: Session = Depends(get_db),
) -> Response:
    month_plan = (
        db.query(models.MonthPlan)
        .options(joinedload(models.MonthPlan.vehicle), joinedload(models.MonthPlan.driver))
        .filter(models.MonthPlan.id == month_plan_id)
        .first()
    )
    if not month_plan:
        raise HTTPException(status_code=404, detail="Mesačný plán sa nenašiel")

    query = db.query(models.Trip).options(joinedload(models.Trip.customer)).filter(models.Trip.month_plan_id == month_plan_id)
    if mode == "manual":
        query = query.filter(models.Trip.generated.is_(False), models.Trip.is_private.is_(False))
    elif mode == "generated":
        query = query.filter(models.Trip.generated.is_(True), models.Trip.is_private.is_(False))
    elif mode == "private":
        query = query.filter(models.Trip.is_private.is_(True))
    rows = query.order_by(models.Trip.trip_date.asc(), models.Trip.id.asc()).all()
    export_rows = build_export_rows_for_month_plan(month_plan, rows)
    csv_content = render_trip_export_csv(export_rows)

    filename = f"month_plan_{month_plan_id}_trips_{mode}.csv"
    return Response(
        content=csv_content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/month-plans/{month_plan_id}/trips.xlsx")
def export_trips_xlsx(
    month_plan_id: int,
    mode: Literal["all", "manual", "generated", "private"] = "all",
    db: Session = Depends(get_db),
) -> Response:
    target_month_plan = (
        db.query(models.MonthPlan)
        .options(joinedload(models.MonthPlan.vehicle), joinedload(models.MonthPlan.driver))
        .filter(models.MonthPlan.id == month_plan_id)
        .first()
    )
    if not target_month_plan:
        raise HTTPException(status_code=404, detail="Mesačný plán sa nenašiel")

    settings_row = ensure_settings_row(db)
    workbook = _load_template_workbook(target_month_plan.year)
    filled_sheets: list = []
    year_plans = (
        db.query(models.MonthPlan)
        .options(joinedload(models.MonthPlan.vehicle), joinedload(models.MonthPlan.driver))
        .filter(
            models.MonthPlan.vehicle_id == target_month_plan.vehicle_id,
            models.MonthPlan.year == target_month_plan.year,
        )
        .order_by(models.MonthPlan.month.asc())
        .all()
    )
    for plan in year_plans:
        query = db.query(models.Trip).options(joinedload(models.Trip.customer)).filter(models.Trip.month_plan_id == plan.id)
        if mode == "manual":
            query = query.filter(models.Trip.generated.is_(False), models.Trip.is_private.is_(False))
        elif mode == "generated":
            query = query.filter(models.Trip.generated.is_(True), models.Trip.is_private.is_(False))
        elif mode == "private":
            query = query.filter(models.Trip.is_private.is_(True))
        rows = query.order_by(models.Trip.trip_date.asc(), models.Trip.id.asc()).all()
        sheet = _resolve_template_sheet(workbook, plan.month, plan.year)
        _fill_template_month_sheet(sheet, plan, rows, settings_row.company_name)
        filled_sheets.append(sheet)
    stamp_unfilled_month_headers(workbook, filled_sheets, target_month_plan.year, settings_row.company_name)

    stream = BytesIO()
    neutralize_workbook_properties(workbook)
    workbook.save(stream)
    xlsx_content = stream.getvalue()

    filename = f"kniha_jazd_{target_month_plan.vehicle.plate_number}_{target_month_plan.year}_{mode}.xlsx"
    return Response(
        content=xlsx_content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def query_filtered_trips_for_export(
    month_plan_id: int | None = None,
    year: int | None = None,
    month: int | None = None,
    vehicle_id: int | None = None,
    driver_id: int | None = None,
    mode: Literal["all", "manual", "generated", "private"] = "all",
    db: Session | None = None,
) -> list[models.Trip]:
    if db is None:
        raise ValueError("Chýba databázová relácia")
    query = (
        db.query(models.Trip)
        .join(models.MonthPlan, models.MonthPlan.id == models.Trip.month_plan_id)
        .options(
            joinedload(models.Trip.customer),
            joinedload(models.Trip.month_plan).joinedload(models.MonthPlan.vehicle),
            joinedload(models.Trip.month_plan).joinedload(models.MonthPlan.driver),
        )
    )
    if month_plan_id is not None:
        query = query.filter(models.Trip.month_plan_id == month_plan_id)
    if year is not None:
        query = query.filter(models.MonthPlan.year == year)
    if month is not None:
        query = query.filter(models.MonthPlan.month == month)
    if vehicle_id is not None:
        query = query.filter(models.MonthPlan.vehicle_id == vehicle_id)
    if driver_id is not None:
        query = query.filter(models.MonthPlan.driver_id == driver_id)
    if mode == "manual":
        query = query.filter(models.Trip.generated.is_(False), models.Trip.is_private.is_(False))
    elif mode == "generated":
        query = query.filter(models.Trip.generated.is_(True), models.Trip.is_private.is_(False))
    elif mode == "private":
        query = query.filter(models.Trip.is_private.is_(True))

    return query.order_by(models.MonthPlan.year.asc(), models.MonthPlan.month.asc(), models.Trip.trip_date.asc(), models.Trip.id.asc()).all()


@app.get("/trips.csv")
def export_filtered_trips_csv(
    month_plan_id: int | None = None,
    year: int | None = Query(default=None, ge=HOLIDAY_YEAR_MIN, le=HOLIDAY_YEAR_MAX),
    month: int | None = None,
    vehicle_id: int | None = None,
    driver_id: int | None = None,
    mode: Literal["all", "manual", "generated", "private"] = "all",
    db: Session = Depends(get_db),
) -> Response:
    trips = query_filtered_trips_for_export(
        month_plan_id=month_plan_id,
        year=year,
        month=month,
        vehicle_id=vehicle_id,
        driver_id=driver_id,
        mode=mode,
        db=db,
    )
    export_rows = build_export_rows_for_mixed_trips(trips)
    csv_content = render_trip_export_csv(export_rows)

    year_part = year if year is not None else "all"
    month_part = month if month is not None else "all"
    plan_part = month_plan_id if month_plan_id is not None else "all"
    filename = f"trips_plan{plan_part}_y{year_part}_m{month_part}_{mode}.csv"
    return Response(
        content=csv_content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/trips.xlsx")
def export_filtered_trips_xlsx(
    month_plan_id: int | None = None,
    year: int | None = Query(default=None, ge=HOLIDAY_YEAR_MIN, le=HOLIDAY_YEAR_MAX),
    month: int | None = None,
    vehicle_id: int | None = None,
    driver_id: int | None = None,
    mode: Literal["all", "manual", "generated", "private"] = "all",
    db: Session = Depends(get_db),
) -> Response:
    trips = query_filtered_trips_for_export(
        month_plan_id=month_plan_id,
        year=year,
        month=month,
        vehicle_id=vehicle_id,
        driver_id=driver_id,
        mode=mode,
        db=db,
    )
    export_rows = build_export_rows_for_mixed_trips(trips)
    xlsx_content = render_trip_export_xlsx(export_rows)

    year_part = year if year is not None else "all"
    month_part = month if month is not None else "all"
    plan_part = month_plan_id if month_plan_id is not None else "all"
    filename = f"trips_plan{plan_part}_y{year_part}_m{month_part}_{mode}.xlsx"
    return Response(
        content=xlsx_content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/month-plans/{month_plan_id}/full-export.xlsx")
def export_month_plan_full_xlsx(month_plan_id: int, db: Session = Depends(get_db)) -> Response:
    target_month_plan = (
        db.query(models.MonthPlan)
        .options(joinedload(models.MonthPlan.vehicle), joinedload(models.MonthPlan.driver))
        .filter(models.MonthPlan.id == month_plan_id)
        .first()
    )
    if not target_month_plan:
        raise HTTPException(status_code=404, detail="Mesačný plán sa nenašiel")

    year_plans = (
        db.query(models.MonthPlan)
        .options(joinedload(models.MonthPlan.vehicle), joinedload(models.MonthPlan.driver))
        .filter(
            models.MonthPlan.vehicle_id == target_month_plan.vehicle_id,
            models.MonthPlan.year == target_month_plan.year,
        )
        .order_by(models.MonthPlan.month.asc())
        .all()
    )
    year_plan_ids = [p.id for p in year_plans]

    settings_row = ensure_settings_row(db)
    wb = _load_template_workbook(target_month_plan.year)
    filled_sheets: list = []
    for plan in year_plans:
        trips = (
            db.query(models.Trip)
            .options(joinedload(models.Trip.customer))
            .filter(models.Trip.month_plan_id == plan.id)
            .order_by(models.Trip.trip_date.asc(), models.Trip.id.asc())
            .all()
        )
        sheet = _resolve_template_sheet(wb, plan.month, plan.year)
        _fill_template_month_sheet(sheet, plan, trips, settings_row.company_name)
        filled_sheets.append(sheet)
    stamp_unfilled_month_headers(wb, filled_sheets, target_month_plan.year, settings_row.company_name)

    refuels = (
        db.query(models.Refuel)
        .join(models.MonthPlan, models.MonthPlan.id == models.Refuel.month_plan_id)
        .options(joinedload(models.Refuel.month_plan))
        .filter(models.Refuel.month_plan_id.in_(year_plan_ids))
        .order_by(models.MonthPlan.month.asc(), models.Refuel.refuel_date.asc(), models.Refuel.id.asc())
        .all()
    )

    refuels_sheet = wb.create_sheet(title="Tankovania")
    refuels_sheet.append(["Mesiac", "Dátum", "Litre", "Cena (€)", "Mesto", "Zahraničie", "Tachometer (km)"])
    for row in refuels:
        refuels_sheet.append(
            [
                MONTH_NAMES_SK.get(row.month_plan.month, str(row.month_plan.month)).capitalize(),
                format_date_sk(row.refuel_date.isoformat()),
                row.liters,
                row.total_price_eur,
                row.location_city,
                "áno" if row.is_foreign else "nie",
                row.odometer_km,
            ]
        )
    format_refuels_sheet(refuels_sheet)

    stream = BytesIO()
    neutralize_workbook_properties(wb)
    wb.save(stream)
    filename = f"kniha_jazd_{target_month_plan.vehicle.plate_number}_{target_month_plan.year}_full_export.xlsx"
    return Response(
        content=stream.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename=\"{filename}\"'},
    )


@app.get("/month-plans/{month_plan_id}/report.csv")
def export_report_csv(month_plan_id: int, db: Session = Depends(get_db)) -> Response:
    month_plan = db.get(models.MonthPlan, month_plan_id)
    if not month_plan:
        raise HTTPException(status_code=404, detail="Mesačný plán sa nenašiel")

    all_trips = db.query(models.Trip).filter(models.Trip.month_plan_id == month_plan_id).all()
    recorded_service_km = round(sum(t.distance_km for t in all_trips if not t.is_private), 1)
    target_km = month_plan.end_odometer_km - month_plan.start_odometer_km
    hidden_private_km = round(sum(t.distance_km for t in all_trips if t.is_private), 1)
    service_target_km = generator.plan_service_target_km(month_plan)
    total_km = round(recorded_service_km + hidden_private_km, 1)
    refueled_l = round(sum(r.liters for r in month_plan.refuels), 1)
    estimated_fuel_l = round((target_km * month_plan.vehicle.expected_consumption_l_per_100km) / 100.0, 1)
    average_consumption = round((refueled_l / total_km) * 100.0, 2) if total_km > 0 else ""

    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "month_plan_id",
            "target_km",
            "service_target_km",
            "recorded_service_km",
            "hidden_private_km",
            "total_km",
            "refueled_l",
            "estimated_fuel_l",
            "fuel_difference_l",
            "average_consumption_l_per_100km",
        ]
    )
    writer.writerow(
        [
            month_plan.id,
            target_km,
            service_target_km,
            recorded_service_km,
            hidden_private_km,
            total_km,
            refueled_l,
            estimated_fuel_l,
            round(refueled_l - estimated_fuel_l, 1),
            average_consumption,
        ]
    )

    filename = f"month_plan_{month_plan_id}_report.csv"
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
