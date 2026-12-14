import csv
from copy import copy
import json
import re
import threading
import time
from datetime import date, datetime, timedelta
from io import BytesIO, StringIO
from pathlib import Path
from typing import Literal

import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from openpyxl import Workbook, load_workbook
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from . import fuel, generator, models, schemas
from .db import Base, engine, get_db
from .version import APP_CONTACTS, APP_VERSION

app = FastAPI(title="Kniha jázd API", version=APP_VERSION)
STATIC_INDEX = Path(__file__).parent / "static" / "index.html"
TRIPS_TEMPLATE_XLSX = Path(__file__).parent / "templates" / "kniha_jazd_template.xlsx"


def _plural_sk(n: int, one: str, few: str, many: str) -> str:
    """Slovak plural form for a count: 1 znak, 2 až 4 znaky (not 12 to 14), otherwise znakov."""
    n = abs(int(n))
    if n == 1:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def _limit_sk(value) -> str:
    """A limit from the error context for a Slovak sentence: decimal comma, no trailing zeros (0,5 / 12)."""
    text = f"{round(float(value), 2):.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


_INVALID_VALUE_SK = "Neplatná hodnota."
_SK_LETTERS = set("áäčďéíĺľňóôŕšťúýžÁÄČĎÉÍĹĽŇÓÔŔŠŤÚÝŽ")


def _translate_validation_error(error: dict) -> str:
    """Slovak text for one Pydantic error (only `msg` is replaced; type, loc and the rest stay as they are).
    Types reachable from the app's schemas and Query/Path/Form parameters are mapped; any other type gets a generic text."""
    kind = error.get("type", "")
    ctx = error.get("ctx") or {}
    if kind == "missing":
        return "Hodnota je povinná."
    if kind == "string_too_short":
        n = int(ctx.get("min_length", 0))
        return f"Hodnota musí mať aspoň {n} {_plural_sk(n, 'znak', 'znaky', 'znakov')}."
    if kind == "string_too_long":
        n = int(ctx.get("max_length", 0))
        return f"Hodnota môže mať najviac {n} {_plural_sk(n, 'znak', 'znaky', 'znakov')}."
    if kind == "too_short":
        n = int(ctx.get("min_length", 0))
        return f"Zoznam musí mať aspoň {n} {_plural_sk(n, 'položku', 'položky', 'položiek')}."
    if kind == "too_long":
        n = int(ctx.get("max_length", 0))
        return f"Zoznam môže mať najviac {n} {_plural_sk(n, 'položku', 'položky', 'položiek')}."
    if kind == "greater_than" and "gt" in ctx:
        return f"Hodnota musí byť väčšia ako {_limit_sk(ctx['gt'])}."
    if kind == "greater_than_equal" and "ge" in ctx:
        return f"Hodnota musí byť aspoň {_limit_sk(ctx['ge'])}."
    if kind == "less_than" and "lt" in ctx:
        return f"Hodnota musí byť menšia ako {_limit_sk(ctx['lt'])}."
    if kind == "less_than_equal" and "le" in ctx:
        return f"Hodnota môže byť najviac {_limit_sk(ctx['le'])}."
    if kind in ("int_parsing", "int_type", "int_from_float"):
        return "Zadaj celé číslo."
    if kind in ("float_parsing", "float_type"):
        return "Zadaj číslo."
    if kind in ("bool_parsing", "bool_type"):
        return "Zadaj áno alebo nie."
    if kind in ("date_parsing", "date_type", "date_from_datetime_parsing", "date_from_datetime_inexact"):
        return "Zadaj platný dátum."
    if kind == "string_type":
        return "Zadaj text."
    if kind == "list_type":
        return "Zadaj zoznam."
    if kind == "literal_error" and ctx.get("expected"):
        return f"Povolené hodnoty: {str(ctx['expected']).replace(chr(39), '').replace(' or ', ' alebo ')}."
    if kind == "json_invalid":
        return "Údaje nie sú platný JSON."
    if kind in ("model_attributes_type", "dict_type", "model_type"):
        return "Zadané údaje majú neplatný tvar."
    if kind == "value_error":
        # A validator's own text arrives as "Value error, <text>"; keep it only when it is already Slovak.
        message = str(error.get("msg", ""))
        message = message[len("Value error, "):] if message.startswith("Value error, ") else message
        return message if message and any(ch in _SK_LETTERS for ch in message) else _INVALID_VALUE_SK
    return _INVALID_VALUE_SK


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc: RequestValidationError) -> JSONResponse:
    """The FastAPI default response ({"detail": [ {type, loc, msg, input, ctx, url}, ... ]}, status 422) with `msg` in Slovak."""
    errors = [{**error, "msg": _translate_validation_error(error)} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})
MONTH_NAMES_SK = {
    1: "január",
    2: "február",
    3: "marec",
    4: "apríl",
    5: "máj",
    6: "jún",
    7: "júl",
    8: "august",
    9: "september",
    10: "október",
    11: "november",
    12: "december",
}
# Notes of generated trips: the old rows in the database keep the form without diacritics, new rows use the correct one.
AUTO_GENERATED_MARKERS = ("auto-generated", "automaticky generovana jazda", "automaticky generovaná jazda")
# The notes the generator writes, in both forms (old rows have no diacritics): one group per meaning.
NOTE_GROUPS = {
    "auto": ("Automaticky generovana jazda", "Automaticky generovaná jazda"),
    "private": ("Sukromna jazda", "Súkromná jazda"),
}


def _note_group(note):
    """Identity of a trip note for the backup import: both forms of a generated note count as one, others stay exact."""
    for group, forms in NOTE_GROUPS.items():
        if note in forms:
            return ("generated-note", group)
    return ("note", note)   # a tuple: can never equal a user's note, even a note that is literally "auto"


FULL_RESTORE_OPTIONAL_SECTIONS = ("holidays",)  # older backups lack it
BACKUP_SECTIONS = ("settings", "drivers", "vehicles", "customers", "month_plans", "trips", "refuels", "holidays")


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


def ensure_settings_row(db: Session) -> models.AppSettings:
    row = db.query(models.AppSettings).filter(models.AppSettings.id == 1).first()
    if row:
        return row
    row = models.AppSettings(id=1, company_name="", company_ico="", company_logo_url=None, company_base_address=None)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@app.on_event("startup")
def on_startup() -> None:
    Base.metadata.create_all(bind=engine)
    run_lightweight_migrations()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/meta")
def meta() -> dict:
    return {"version": APP_VERSION, "contacts": APP_CONTACTS}


@app.get("/ui", include_in_schema=False)
def ui() -> FileResponse:
    return FileResponse(STATIC_INDEX, headers={"Cache-Control": "no-cache"})


@app.get("/settings")
def get_settings(db: Session = Depends(get_db)) -> dict:
    return serialize_settings(ensure_settings_row(db))


@app.put("/settings")
def update_settings(payload: schemas.AppSettingsUpdate, db: Session = Depends(get_db)) -> dict:
    row = ensure_settings_row(db)
    row.company_name = payload.company_name.strip()
    row.company_ico = payload.company_ico.strip()
    row.company_logo_url = payload.company_logo_url.strip() if payload.company_logo_url else None
    row.company_base_address = payload.company_base_address.strip() if payload.company_base_address else None
    db.commit()
    db.refresh(row)
    return serialize_settings(row)


@app.get("/holidays")
def list_holidays(year: int | None = None, db: Session = Depends(get_db)) -> list[dict]:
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


@app.post("/holidays")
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


@app.delete("/holidays/{holiday_id}")
def delete_holiday(holiday_id: int, db: Session = Depends(get_db)) -> dict:
    row = db.get(models.Holiday, holiday_id)
    if not row:
        raise HTTPException(status_code=404, detail="Sviatok sa nenašiel")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": holiday_id}


@app.post("/settings/logo")
def upload_logo(file: UploadFile = File(...), db: Session = Depends(get_db)) -> dict:
    allowed = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in allowed:
        raise HTTPException(status_code=400, detail="Nepodporovaný formát loga. Povolené sú PNG, JPG, JPEG, WEBP a SVG.")

    content = file.file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Súbor s logom je prázdny")

    uploads_dir = Path(__file__).parent / "static" / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    logo_path = uploads_dir / f"company_logo{suffix}"
    logo_path.write_bytes(content)

    row = ensure_settings_row(db)
    row.company_logo_url = f"/assets/company_logo{suffix}"
    db.commit()
    db.refresh(row)
    return serialize_settings(row)


@app.get("/assets/{filename}", include_in_schema=False)
def assets(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    static_root = Path(__file__).parent / "static"
    candidates = [
        static_root / "uploads" / safe_name,
        static_root / "branding" / safe_name,
    ]
    for asset_path in candidates:
        if asset_path.exists():
            return FileResponse(asset_path)
    raise HTTPException(status_code=404, detail="Súbor sa nenašiel")


def _parse_backup_date(value: str | None) -> date | None:
    if not value:
        return None
    text = value.strip()
    if not text:
        return None
    if "." in text:
        day, month, year = text.split(".")
        return date(int(year), int(month), int(day))
    return date.fromisoformat(text)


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


def _reset_postgres_sequences(db: Session) -> None:
    bind = db.get_bind()
    if not bind or bind.dialect.name != "postgresql":
        return
    table_names = ["vehicles", "drivers", "customers", "month_plans", "trips", "refuels", "holidays"]
    for table in table_names:
        db.execute(
            text(
                f"""
                SELECT setval(
                    pg_get_serial_sequence('{table}', 'id'),
                    COALESCE((SELECT MAX(id) FROM {table}), 1),
                    COALESCE((SELECT MAX(id) IS NOT NULL FROM {table}), false)
                )
                """
            )
        )


def _normalize_backup_sections(values: list[str] | None) -> list[str]:
    if not values:
        return list(BACKUP_SECTIONS)
    sections: list[str] = []
    for raw in values:
        for part in str(raw).split(","):
            section = part.strip()
            if section and section in BACKUP_SECTIONS and section not in sections:
                sections.append(section)
    return sections or list(BACKUP_SECTIONS)


def _normalize_customer_key(name: str, address: str) -> tuple[str, str]:
    return (name.strip().casefold(), address.strip().casefold())


def _build_backup_payload(db: Session, sections: list[str]) -> dict:
    payload: dict = {
        "app": "kniha-jazd-mvp",
        "exported_at": datetime.utcnow().isoformat() + "Z",
        "meta": {"sections": sections, "app_version": APP_VERSION},
    }
    if "settings" in sections:
        payload["settings"] = serialize_settings(ensure_settings_row(db))
    if "vehicles" in sections:
        payload["vehicles"] = [
            {
                "id": v.id,
                "plate_number": v.plate_number,
                "model": v.model,
                "expected_consumption_l_per_100km": v.expected_consumption_l_per_100km,
                "tank_capacity_l": v.tank_capacity_l,
                "default_driver_id": v.default_driver_id,
                "use_custom_customer_catalog": v.use_custom_customer_catalog,
            }
            for v in db.query(models.Vehicle).order_by(models.Vehicle.id.asc()).all()
        ]
    if "drivers" in sections:
        payload["drivers"] = [
            {"id": d.id, "full_name": d.full_name, "license_number": d.license_number}
            for d in db.query(models.Driver).order_by(models.Driver.id.asc()).all()
        ]
    if "customers" in sections:
        payload["customers"] = [
            {
                "id": c.id,
                "name": c.name,
                "address": c.address,
                "distance_from_base_km": c.distance_from_base_km,
                "active_for_generation": c.active_for_generation,
                "vehicle_id": c.vehicle_id,
                "source_customer_id": c.source_customer_id,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "updated_at": c.updated_at.isoformat() if c.updated_at else None,
            }
            for c in db.query(models.Customer).order_by(models.Customer.id.asc()).all()
        ]
    if "month_plans" in sections:
        payload["month_plans"] = [
            {
                "id": p.id,
                "vehicle_id": p.vehicle_id,
                "driver_id": p.driver_id,
                "year": p.year,
                "month": p.month,
                "base_address": p.base_address,
                "start_odometer_km": p.start_odometer_km,
                "end_odometer_km": p.end_odometer_km,
                "private_km_enabled": p.private_km_enabled,
                "private_km_ratio_percent": p.private_km_ratio_percent,
            }
            for p in db.query(models.MonthPlan).order_by(models.MonthPlan.id.asc()).all()
        ]
    if "trips" in sections:
        payload["trips"] = [
            {
                "id": t.id,
                "month_plan_id": t.month_plan_id,
                "trip_date": t.trip_date.isoformat(),
                "trip_end_date": t.trip_end_date.isoformat() if t.trip_end_date else None,
                "customer_id": t.customer_id,
                "start_address": t.start_address,
                "end_address": t.end_address,
                "distance_km": t.distance_km,
                "generated": t.generated,
                "is_private": t.is_private,
                "note": t.note,
            }
            for t in db.query(models.Trip).order_by(models.Trip.id.asc()).all()
        ]
    if "refuels" in sections:
        payload["refuels"] = [
            {
                "id": r.id,
                "month_plan_id": r.month_plan_id,
                "refuel_date": r.refuel_date.isoformat(),
                "liters": r.liters,
                "odometer_km": r.odometer_km,
                "total_price_eur": r.total_price_eur,
                "location_city": r.location_city,
                "is_foreign": r.is_foreign,
            }
            for r in db.query(models.Refuel).order_by(models.Refuel.id.asc()).all()
        ]
    if "holidays" in sections:
        payload["holidays"] = [
            {"id": h.id, "holiday_date": h.holiday_date.isoformat(), "name": h.name}
            for h in db.query(models.Holiday).order_by(models.Holiday.holiday_date.asc(), models.Holiday.id.asc()).all()
        ]
    return payload


def _apply_settings(row: models.AppSettings, s: dict) -> None:
    """Assign only the keys the file's settings object has: a partial object never blanks the other fields."""
    if "company_name" in s:
        row.company_name = (s.get("company_name") or "").strip()
    if "company_ico" in s:
        row.company_ico = (s.get("company_ico") or "").strip()
    if "company_logo_url" in s:
        row.company_logo_url = s.get("company_logo_url")
    if "company_base_address" in s:
        row.company_base_address = s.get("company_base_address")


def _full_restore_backup(db: Session, payload: dict) -> dict:
    new_settings = payload.get("settings")
    replace_settings = isinstance(new_settings, dict) and bool(new_settings)  # null or {} keeps the stored settings
    replace_holidays = "holidays" in payload  # older backups lack it: keep the stored holidays then

    if replace_holidays:
        db.query(models.Holiday).delete()
    db.query(models.Refuel).delete()
    db.query(models.Trip).delete()
    db.query(models.MonthPlan).delete()
    db.query(models.Customer).delete()
    db.query(models.Vehicle).delete()  # before drivers: vehicles.default_driver_id points at drivers
    db.query(models.Driver).delete()

    if replace_settings:
        row = db.query(models.AppSettings).filter(models.AppSettings.id == 1).first()
        if row is None:  # no commit here: the restore is one transaction
            row = models.AppSettings(id=1, company_name="", company_ico="", company_logo_url=None, company_base_address=None)
            db.add(row)
        _apply_settings(row, new_settings)

    for d in payload.get("drivers", []):
        db.add(models.Driver(id=int(d["id"]), full_name=d["full_name"], license_number=d["license_number"]))
    for v in payload.get("vehicles", []):
        db.add(
            models.Vehicle(
                id=int(v["id"]),
                plate_number=v["plate_number"],
                model=v["model"],
                expected_consumption_l_per_100km=float(v["expected_consumption_l_per_100km"]),
                tank_capacity_l=float(v.get("tank_capacity_l", 50)),
                default_driver_id=int(v["default_driver_id"]) if v.get("default_driver_id") else None,
                use_custom_customer_catalog=bool(v.get("use_custom_customer_catalog", False)),
            )
        )
    for c in payload.get("customers", []):
        db.add(
            models.Customer(
                id=int(c["id"]),
                name=c["name"],
                address=c["address"],
                distance_from_base_km=float(c["distance_from_base_km"]),
                active_for_generation=bool(c.get("active_for_generation", True)),
                vehicle_id=int(c["vehicle_id"]) if c.get("vehicle_id") is not None else None,
                source_customer_id=int(c["source_customer_id"]) if c.get("source_customer_id") is not None else None,
                created_at=datetime.fromisoformat(c["created_at"]) if c.get("created_at") else datetime.utcnow(),
                updated_at=datetime.fromisoformat(c["updated_at"]) if c.get("updated_at") else datetime.utcnow(),
            )
        )
    for p in payload.get("month_plans", []):
        db.add(
            models.MonthPlan(
                id=int(p["id"]),
                vehicle_id=int(p["vehicle_id"]),
                driver_id=int(p["driver_id"]),
                year=int(p["year"]),
                month=int(p["month"]),
                base_address=p["base_address"],
                start_odometer_km=int(p["start_odometer_km"]),
                end_odometer_km=int(p["end_odometer_km"]),
                private_km_enabled=bool(p.get("private_km_enabled", False)),
                private_km_ratio_percent=float(p.get("private_km_ratio_percent", 10.0)),
            )
        )
    for t in payload.get("trips", []):
        db.add(
            models.Trip(
                id=int(t["id"]),
                month_plan_id=int(t["month_plan_id"]),
                trip_date=_parse_backup_date(t.get("trip_date")),
                trip_end_date=_parse_backup_date(t.get("trip_end_date")),
                customer_id=int(t["customer_id"]) if t.get("customer_id") is not None else None,
                start_address=t["start_address"],
                end_address=t["end_address"],
                distance_km=float(t["distance_km"]),
                generated=bool(t.get("generated", False)),
                is_private=bool(t.get("is_private", False)),
                note=t.get("note"),
            )
        )
    for r in payload.get("refuels", []):
        db.add(
            models.Refuel(
                id=int(r["id"]),
                month_plan_id=int(r["month_plan_id"]),
                refuel_date=_parse_backup_date(r.get("refuel_date")),
                liters=float(r["liters"]),
                odometer_km=int(r["odometer_km"]) if r.get("odometer_km") is not None else None,
                total_price_eur=float(r["total_price_eur"]) if r.get("total_price_eur") is not None else None,
                location_city=r.get("location_city"),
                is_foreign=bool(r.get("is_foreign", False)),
            )
        )
    for h in payload.get("holidays", []):
        db.add(models.Holiday(id=int(h["id"]), holiday_date=_parse_backup_date(h.get("holiday_date")), name=h["name"]))
    db.flush()
    _reset_postgres_sequences(db)
    return {
        "mode": "replace_all",
        "vehicles": len(payload.get("vehicles", [])),
        "drivers": len(payload.get("drivers", [])),
        "customers": len(payload.get("customers", [])),
        "month_plans": len(payload.get("month_plans", [])),
        "trips": len(payload.get("trips", [])),
        "refuels": len(payload.get("refuels", [])),
        "holidays": len(payload.get("holidays", [])) if replace_holidays else 0,
    }


def _trip_identity(plan_id: int, trip: dict, trip_date, trip_end_date) -> tuple:
    """The fields merge mode uses to recognise 'the same trip', from a backup dict."""
    return (plan_id, trip_date, trip_end_date, float(trip["distance_km"]), bool(trip.get("generated", False)), bool(trip.get("is_private", False)), _note_group(trip.get("note")))


def _merge_backup_sections(db: Session, payload: dict, sections: list[str], replace_existing: bool) -> dict:
    driver_id_map: dict[int, int] = {}
    vehicle_id_map: dict[int, int] = {}
    customer_id_map: dict[int, int] = {}
    month_plan_id_map: dict[int, int] = {}

    # A ticked section that is absent from the file is skipped, never applied as "empty": applying it would
    # blank settings and clear default drivers. The id maps stay as they were (empty for a ticked section,
    # identity for an unticked one) on purpose: do not intersect `sections` with the payload keys, because
    # absent sections would then fall into the identity-map branches and the replace-mode deletes below
    # would act on raw ids that belong to another database.
    present = {name for name in sections if name in payload}
    if not (isinstance(payload.get("settings"), dict) and payload["settings"]):
        present.discard("settings")  # null or {} would blank the stored settings: treated as absent
    skipped_dependents = {"customers": 0, "month_plans": 0, "trips": 0, "refuels": 0}

    if "settings" in sections and "settings" in present:
        s = payload["settings"]
        _apply_settings(ensure_settings_row(db), s)

    if "drivers" in sections:
        existing_by_license = {d.license_number: d for d in db.query(models.Driver).all()}
        for d in payload.get("drivers", []):
            row = existing_by_license.get(d["license_number"])
            if not row:
                row = models.Driver(full_name=d["full_name"], license_number=d["license_number"])
                db.add(row)
                db.flush()
                existing_by_license[row.license_number] = row
            else:
                row.full_name = d["full_name"]
            driver_id_map[int(d["id"])] = row.id
    else:
        driver_id_map = {d.id: d.id for d in db.query(models.Driver).all()}

    if "vehicles" in sections:
        existing_by_plate = {v.plate_number: v for v in db.query(models.Vehicle).all()}
        for v in payload.get("vehicles", []):
            row = existing_by_plate.get(v["plate_number"])
            if not row:
                row = models.Vehicle(plate_number=v["plate_number"], model=v["model"], expected_consumption_l_per_100km=float(v["expected_consumption_l_per_100km"]), tank_capacity_l=float(v.get("tank_capacity_l", 50)))
                db.add(row)
                db.flush()
                existing_by_plate[row.plate_number] = row
            row.model = v["model"]
            row.expected_consumption_l_per_100km = float(v["expected_consumption_l_per_100km"])
            row.tank_capacity_l = float(v.get("tank_capacity_l", 50))
            if "drivers" in sections and "drivers" not in payload:
                pass  # drivers ticked but absent from the file: keep the stored default driver
            else:
                default_driver_id = int(v["default_driver_id"]) if v.get("default_driver_id") else None
                row.default_driver_id = driver_id_map.get(default_driver_id) if default_driver_id else None
            row.use_custom_customer_catalog = bool(v.get("use_custom_customer_catalog", False))
            vehicle_id_map[int(v["id"])] = row.id
    else:
        vehicle_id_map = {v.id: v.id for v in db.query(models.Vehicle).all()}

    if "customers" in sections:
        existing_customers = db.query(models.Customer).all()
        existing_by_key = {(_normalize_customer_key(c.name, c.address), c.vehicle_id): c for c in existing_customers}
        for c in payload.get("customers", []):
            mapped_vehicle_id = vehicle_id_map.get(int(c["vehicle_id"])) if c.get("vehicle_id") is not None else None
            if c.get("vehicle_id") is not None and mapped_vehicle_id is None:
                # The file's vehicle id cannot be mapped (vehicles absent, empty, inconsistent, or unknown in this
                # database): applying it with vehicle None would match or overwrite a GLOBAL customer of the same
                # name and address. Skip instead.
                skipped_dependents["customers"] += 1
                continue
            key = (_normalize_customer_key(c["name"], c["address"]), mapped_vehicle_id)
            row = existing_by_key.get(key)
            if not row:
                row = models.Customer(
                    name=c["name"],
                    address=c["address"],
                    distance_from_base_km=float(c["distance_from_base_km"]),
                    active_for_generation=bool(c.get("active_for_generation", True)),
                    vehicle_id=mapped_vehicle_id,
                )
                db.add(row)
                db.flush()
                existing_by_key[key] = row
            row.distance_from_base_km = float(c["distance_from_base_km"])
            row.active_for_generation = bool(c.get("active_for_generation", True))
            row.vehicle_id = mapped_vehicle_id
            row.created_at = datetime.fromisoformat(c["created_at"]) if c.get("created_at") else row.created_at
            row.updated_at = datetime.fromisoformat(c["updated_at"]) if c.get("updated_at") else datetime.utcnow()
            customer_id_map[int(c["id"])] = row.id
    else:
        customer_id_map = {c.id: c.id for c in db.query(models.Customer).all()}

    if "month_plans" in sections:
        existing_plans = db.query(models.MonthPlan).all()
        existing_by_key = {(p.vehicle_id, p.year, p.month): p for p in existing_plans}
        for p in payload.get("month_plans", []):
            vehicle_id = vehicle_id_map.get(int(p["vehicle_id"]))
            driver_id = driver_id_map.get(int(p["driver_id"]))
            if not vehicle_id or not driver_id:
                skipped_dependents["month_plans"] += 1
                continue
            key = (vehicle_id, int(p["year"]), int(p["month"]))
            row = existing_by_key.get(key)
            if not row:
                row = models.MonthPlan(
                    vehicle_id=vehicle_id,
                    driver_id=driver_id,
                    year=int(p["year"]),
                    month=int(p["month"]),
                    base_address=p["base_address"],
                    start_odometer_km=int(p["start_odometer_km"]),
                    end_odometer_km=int(p["end_odometer_km"]),
                    private_km_enabled=bool(p.get("private_km_enabled", False)),
                    private_km_ratio_percent=float(p.get("private_km_ratio_percent", 10.0)),
                )
                db.add(row)
                db.flush()
                existing_by_key[key] = row
            row.driver_id = driver_id
            row.base_address = p["base_address"]
            row.start_odometer_km = int(p["start_odometer_km"])
            row.end_odometer_km = int(p["end_odometer_km"])
            row.private_km_enabled = bool(p.get("private_km_enabled", False))
            row.private_km_ratio_percent = float(p.get("private_km_ratio_percent", 10.0))
            month_plan_id_map[int(p["id"])] = row.id
    else:
        month_plan_id_map = {p.id: p.id for p in db.query(models.MonthPlan).all()}

    if "holidays" in sections:
        existing_by_date = {h.holiday_date: h for h in db.query(models.Holiday).all()}
        for h in payload.get("holidays", []):
            holiday_date = _parse_backup_date(h.get("holiday_date"))
            row = existing_by_date.get(holiday_date)
            if not row:
                row = models.Holiday(holiday_date=holiday_date, name=h["name"])
                db.add(row)
                existing_by_date[holiday_date] = row
            else:
                row.name = h["name"]

    if "refuels" in sections and replace_existing:
        imported_plan_ids = [month_plan_id_map.get(int(r["month_plan_id"])) for r in payload.get("refuels", [])]
        imported_plan_ids = [plan_id for plan_id in imported_plan_ids if plan_id]
        if imported_plan_ids:
            db.query(models.Refuel).filter(models.Refuel.month_plan_id.in_(imported_plan_ids)).delete(synchronize_session=False)

    stored_customer_links: dict[tuple, list] = {}  # replace mode: customer links of the trips about to be deleted
    if "trips" in sections and replace_existing:
        imported_plan_ids = [month_plan_id_map.get(int(t["month_plan_id"])) for t in payload.get("trips", [])]
        imported_plan_ids = [plan_id for plan_id in imported_plan_ids if plan_id]
        if imported_plan_ids:
            stored = (  # plain column rows, not entities: the bulk delete below does not synchronise the session
                db.query(models.Trip.month_plan_id, models.Trip.trip_date, models.Trip.trip_end_date, models.Trip.distance_km, models.Trip.generated, models.Trip.is_private, models.Trip.note, models.Trip.customer_id)
                .filter(models.Trip.month_plan_id.in_(imported_plan_ids))
                .order_by(models.Trip.id.asc())
                .all()
            )
            for old in stored:
                stored_customer_links.setdefault((old[0], old[1], old[2], float(old[3]), bool(old[4]), bool(old[5]), _note_group(old[6])), []).append(old[7])
            db.query(models.Trip).filter(models.Trip.month_plan_id.in_(imported_plan_ids)).delete(synchronize_session=False)

    imported_trips = 0
    if "trips" in sections:
        for t in payload.get("trips", []):
            plan_id = month_plan_id_map.get(int(t["month_plan_id"]))
            if not plan_id:
                skipped_dependents["trips"] += 1
                continue
            customer_id = customer_id_map.get(int(t["customer_id"])) if t.get("customer_id") is not None else None
            customer_unmapped = t.get("customer_id") is not None and customer_id is None
            trip_date = _parse_backup_date(t.get("trip_date"))
            trip_end_date = _parse_backup_date(t.get("trip_end_date"))
            query = db.query(models.Trip).filter(
                models.Trip.month_plan_id == plan_id,
                models.Trip.trip_date == trip_date,
                models.Trip.trip_end_date == trip_end_date,
                models.Trip.distance_km == float(t["distance_km"]),
                models.Trip.generated == bool(t.get("generated", False)),
                models.Trip.is_private == bool(t.get("is_private", False)),
            )
            incoming_kind, incoming_value = _note_group(t.get("note"))
            if incoming_kind == "generated-note":
                query = query.filter(models.Trip.note.in_(NOTE_GROUPS[incoming_value]))
            else:
                query = query.filter(models.Trip.note == t.get("note"))
            row = None if replace_existing else query.first()
            if not row:
                if replace_existing:
                    # every incoming trip consumes one stored counterpart of its identity, so the queue stays aligned;
                    # the stored link is used only when the file's customer cannot be mapped (same rule as merge mode)
                    links = stored_customer_links.get(_trip_identity(plan_id, t, trip_date, trip_end_date))
                    stored_link = links.pop(0) if links else None
                    if customer_unmapped:
                        customer_id = stored_link
                row = models.Trip(
                    month_plan_id=plan_id,
                    trip_date=trip_date,
                    trip_end_date=trip_end_date,
                    customer_id=customer_id,
                    start_address=t["start_address"],
                    end_address=t["end_address"],
                    distance_km=float(t["distance_km"]),
                    generated=bool(t.get("generated", False)),
                    is_private=bool(t.get("is_private", False)),
                    note=t.get("note"),
                )
                db.add(row)
            else:
                if not customer_unmapped:  # keep the stored customer link when the file's customer cannot be mapped
                    row.customer_id = customer_id
                row.start_address = t["start_address"]
                row.end_address = t["end_address"]
            imported_trips += 1

    imported_refuels = 0
    if "refuels" in sections:
        for r in payload.get("refuels", []):
            plan_id = month_plan_id_map.get(int(r["month_plan_id"]))
            if not plan_id:
                skipped_dependents["refuels"] += 1
                continue
            refuel_date = _parse_backup_date(r.get("refuel_date"))
            query = db.query(models.Refuel).filter(
                models.Refuel.month_plan_id == plan_id,
                models.Refuel.refuel_date == refuel_date,
                models.Refuel.liters == float(r["liters"]),
                models.Refuel.odometer_km == (int(r["odometer_km"]) if r.get("odometer_km") is not None else None),
            )
            row = None if replace_existing else query.first()
            if not row:
                row = models.Refuel(
                    month_plan_id=plan_id,
                    refuel_date=refuel_date,
                    liters=float(r["liters"]),
                    odometer_km=int(r["odometer_km"]) if r.get("odometer_km") is not None else None,
                    total_price_eur=float(r["total_price_eur"]) if r.get("total_price_eur") is not None else None,
                    location_city=r.get("location_city"),
                    is_foreign=bool(r.get("is_foreign", False)),
                )
                db.add(row)
            else:
                row.total_price_eur = float(r["total_price_eur"]) if r.get("total_price_eur") is not None else None
                row.location_city = r.get("location_city")
                row.is_foreign = bool(r.get("is_foreign", False))
            imported_refuels += 1

    db.flush()
    _reset_postgres_sequences(db)
    return {
        "mode": "replace_selected" if replace_existing else "merge",
        "vehicles": len(payload.get("vehicles", [])) if "vehicles" in sections else 0,
        "drivers": len(payload.get("drivers", [])) if "drivers" in sections else 0,
        "customers": len(payload.get("customers", [])) - skipped_dependents["customers"] if "customers" in sections else 0,
        "month_plans": len(payload.get("month_plans", [])) - skipped_dependents["month_plans"] if "month_plans" in sections else 0,
        "trips": imported_trips,
        "refuels": imported_refuels,
        "holidays": len(payload.get("holidays", [])) if "holidays" in sections else 0,
        "sections": sections,
        "sections_applied": [name for name in BACKUP_SECTIONS if name in present],
        "sections_skipped": [name for name in BACKUP_SECTIONS if name in sections and name not in present],
        "skipped_dependents": skipped_dependents,
    }


@app.get("/backup/export")
def export_backup_json(sections: list[str] = Query(default=[]), db: Session = Depends(get_db)) -> Response:
    payload = _build_backup_payload(db, _normalize_backup_sections(sections))
    backup_name = f"kniha_jazd_backup_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
    return Response(
        content=json.dumps(payload, ensure_ascii=False, indent=2),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{backup_name}"'},
    )


# The handler stays async; item 4 (blocking handlers) did not change that.
@app.post("/backup/import")
async def import_backup_json(
    file: UploadFile = File(...),
    replace_existing: bool = Form(True),
    sections: list[str] = Form(default=[]),
    db: Session = Depends(get_db),
) -> dict:
    if not file.filename.lower().endswith(".json"):
        raise HTTPException(status_code=400, detail="Podporované sú iba súbory zálohy vo formáte .json")
    try:
        payload = json.loads((await file.read()).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Súbor zálohy nie je platný súbor JSON") from exc

    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Neplatný súbor zálohy: na najvyššej úrovni musí byť objekt JSON")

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

    try:
        result = _full_restore_backup(db, payload) if is_full_restore else _merge_backup_sections(db, payload, selected_sections, replace_existing)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Import zálohy zlyhal: {exc}") from exc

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


def serialize_settings(row: models.AppSettings) -> dict:
    logo_url = row.company_logo_url
    if logo_url and "/assets/company-logo" in logo_url:
        logo_url = logo_url.replace("/assets/company-logo", "/assets/company_logo")
    if not logo_url:
        logo_url = "/assets/airo_default_logo.png"
    return {
        "company_name": row.company_name,
        "company_ico": row.company_ico,
        "company_logo_url": logo_url,
        "company_base_address": row.company_base_address,
        "app_version": APP_VERSION,
        "support_contacts": APP_CONTACTS,
    }


def trip_purpose_label(trip: models.Trip) -> str:
    if trip.is_private:
        return "Súkromná jazda"
    if trip.note:
        note = trip.note.strip()
        normalized_note = note.lower()
        if not trip.generated and note:
            return note
        if not any(marker in normalized_note for marker in AUTO_GENERATED_MARKERS):
            return note
    if trip.customer:
        return f"Cesta k zákazníkovi: {trip.customer.name}"
    return "Služobná cesta"


def format_date_sk(date_iso: str) -> str:
    parts = date_iso.split("-")
    if len(parts) != 3:
        return date_iso
    return f"{parts[2]}.{parts[1]}.{parts[0]}"


def build_trip_odometer_rows(month_plan: models.MonthPlan, trips: list[models.Trip]) -> list[dict]:
    rows: list[dict] = []
    odometer = float(month_plan.start_odometer_km)
    for trip in sorted(trips, key=lambda t: (t.trip_date, t.id)):
        start_km = round(odometer, 1)
        end_km = round(start_km + trip.distance_km, 1)
        odometer = end_km
        rows.append(
            {
                "trip": trip,
                "odometer_start_km": start_km,
                "odometer_end_km": end_km,
            }
        )
    return rows


def render_trip_export_csv(rows: list[dict]) -> str:
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "Meno vodiča",
            "ŠPZ",
            "Dátum cesty",
            "Km na začiatku",
            "Km na konci",
            "Účel cesty",
            "Štartová adresa",
            "Cieľová adresa",
            "Vzdialenosť (km)",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row["driver_name"],
                row["plate_number"],
                row["trip_date"],
                row["odometer_start_km"],
                row["odometer_end_km"],
                row["purpose"],
                row["start_address"],
                row["end_address"],
                row["distance_km"],
            ]
        )
    return buffer.getvalue()


def render_trip_export_xlsx(rows: list[dict]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Kniha jázd"
    headers = [
        "Meno vodiča",
        "ŠPZ",
        "Dátum cesty",
        "Km na začiatku",
        "Km na konci",
        "Účel cesty",
        "Štartová adresa",
        "Cieľová adresa",
        "Vzdialenosť (km)",
    ]
    sheet.append(headers)
    for row in rows:
        sheet.append(
            [
                row["driver_name"],
                row["plate_number"],
                row["trip_date"],
                row["odometer_start_km"],
                row["odometer_end_km"],
                row["purpose"],
                row["start_address"],
                row["end_address"],
                row["distance_km"],
            ]
        )
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def _retitle_month_sheets(workbook, year: int) -> None:
    """Rename every month tab (MM_YYYY) of an exported workbook to MM_<year>, keeping the template order. A tab whose
    new name is already taken is left as it is: a sheet is never overwritten or dropped. The template has no defined
    names, print areas, hyperlinks or formulas that refer to a sheet by title, so nothing else needs updating."""
    for sheet in list(workbook.worksheets):
        match = re.fullmatch(r"(\d{2})_(\d{4})", sheet.title)
        if not match or int(match.group(2)) == year:
            continue
        new_title = f"{match.group(1)}_{year}"
        if new_title not in workbook.sheetnames:
            sheet.title = new_title


def _load_template_workbook(year: int):
    workbook = load_workbook(TRIPS_TEMPLATE_XLSX)
    _retitle_month_sheets(workbook, year)
    return workbook


def _resolve_template_sheet(workbook, month: int, year: int):
    preferred_sheet = f"{month:02d}_{year}"
    fallback_sheet = f"{month:02d}_2026"
    if preferred_sheet in workbook.sheetnames:
        return workbook[preferred_sheet]
    elif fallback_sheet in workbook.sheetnames:
        return workbook[fallback_sheet]
    raise HTTPException(status_code=400, detail=f"V šablóne sa nenašiel hárok pre mesiac {month}")


def _fill_template_month_sheet(
    sheet,
    month_plan: models.MonthPlan,
    trips: list[models.Trip],
    company_name: str | None,
) -> None:

    data_start_row = 7
    base_capacity = 34
    summary_base_row = 41
    used_rows = len(trips)
    extra_rows = max(0, used_rows - base_capacity)

    month_name_display = MONTH_NAMES_SK.get(month_plan.month, str(month_plan.month)).capitalize()
    sheet["D2"] = month_plan.driver.full_name
    sheet["J2"] = company_name or "Spoločnosť"
    sheet["A3"] = f"ŠPZ : {month_plan.vehicle.plate_number}"
    sheet["A4"] = f"Značka vozidla: {month_plan.vehicle.model}"
    sheet["E4"] = month_plan.vehicle.expected_consumption_l_per_100km
    sheet["J3"] = month_name_display
    sheet["J4"] = month_plan.year

    # For bigger exports, push summary rows down and clone row styles so layout stays usable.
    if extra_rows > 0:
        sheet.insert_rows(summary_base_row, amount=extra_rows)
        # insert_rows moves the cells but not the merged ranges: shift the ranges of the summary block with the rows,
        # otherwise they stay at the old rows and swallow trip cells (odometer start/end, km) of the table.
        summary_merges = [rng for rng in sheet.merged_cells.ranges if rng.min_row >= summary_base_row]
        for rng in summary_merges:
            sheet.merged_cells.remove(rng)
        for rng in summary_merges:
            rng.shift(row_shift=extra_rows)
            sheet.merged_cells.add(rng)
        # Row heights are not moved by insert_rows either: shift the heights of the summary block with it.
        moved_heights = {r: dim.height for r, dim in list(sheet.row_dimensions.items()) if r >= summary_base_row}
        for r in moved_heights:
            sheet.row_dimensions[r].height = None
        for r, height in moved_heights.items():
            sheet.row_dimensions[r + extra_rows].height = height
        for i in range(extra_rows):
            src_row = data_start_row + base_capacity - 1
            dst_row = src_row + 1 + i
            for col in range(1, 12):  # A..K
                src_cell = sheet.cell(row=src_row, column=col)
                dst_cell = sheet.cell(row=dst_row, column=col)
                dst_cell._style = copy(src_cell._style)
                if src_cell.has_style and src_cell.number_format:
                    dst_cell.number_format = src_cell.number_format
            if src_row in sheet.row_dimensions:
                sheet.row_dimensions[dst_row].height = sheet.row_dimensions[src_row].height

    max_trip_rows = max(base_capacity, used_rows)
    # Clean trip table cells to avoid stale values from template.
    for row_no in range(data_start_row, data_start_row + max_trip_rows):
        for col in range(1, 12):  # A..K
            sheet.cell(row=row_no, column=col).value = None

    odometer_rows = build_trip_odometer_rows(month_plan, trips)
    for index, trip_row in enumerate(odometer_rows, start=1):
        trip = trip_row["trip"]
        row_no = data_start_row + index - 1
        start_km = trip_row["odometer_start_km"]
        end_km = trip_row["odometer_end_km"]

        sheet[f"A{row_no}"] = index
        sheet[f"B{row_no}"] = format_date_sk(trip.trip_date.isoformat())
        sheet[f"C{row_no}"] = "" if trip.is_private else trip.start_address
        sheet[f"D{row_no}"] = "" if trip.is_private else trip.end_address
        sheet[f"E{row_no}"] = ""
        sheet[f"F{row_no}"] = ""
        sheet[f"G{row_no}"] = start_km
        sheet[f"H{row_no}"] = end_km
        sheet[f"I{row_no}"] = round(trip.distance_km, 1)
        sheet[f"J{row_no}"] = month_plan.driver.full_name
        sheet[f"K{row_no}"] = trip_purpose_label(trip)

    summary_row = summary_base_row + extra_rows
    service_km = round(sum(t.distance_km for t in trips), 1)
    final_odometer = float(month_plan.end_odometer_km)
    sheet[f"I{summary_row}"] = service_km
    sheet[f"D{summary_row + 1}"] = month_plan.start_odometer_km
    sheet[f"D{summary_row + 2}"] = final_odometer
    sheet[f"D{summary_row + 3}"] = round(final_odometer - month_plan.start_odometer_km, 1)

    # A year other than the template's (2026) resolves to the 2026 sheet of that month: title it for the exported year.
    # The template has no defined names, print areas, hyperlinks or cross-sheet formulas that refer to a sheet title.
    target_title = f"{month_plan.month:02d}_{month_plan.year}"
    if sheet.title != target_title and target_title not in sheet.parent.sheetnames:
        sheet.title = target_title


def build_export_rows_for_month_plan(month_plan: models.MonthPlan, trips: list[models.Trip]) -> list[dict]:
    rows: list[dict] = []
    for trip_row in build_trip_odometer_rows(month_plan, trips):
        trip = trip_row["trip"]
        rows.append(
            {
                "driver_name": month_plan.driver.full_name,
                "plate_number": month_plan.vehicle.plate_number,
                "trip_date": format_date_sk(trip.trip_date.isoformat()),
                "odometer_start_km": trip_row["odometer_start_km"],
                "odometer_end_km": trip_row["odometer_end_km"],
                "purpose": trip_purpose_label(trip),
                "start_address": "" if trip.is_private else trip.start_address,
                "end_address": "" if trip.is_private else trip.end_address,
                "distance_km": trip.distance_km,
            }
        )
    return rows


def build_export_rows_for_mixed_trips(trips: list[models.Trip]) -> list[dict]:
    rows: list[dict] = []
    trips_by_plan: dict[int, list[models.Trip]] = {}
    for trip in trips:
        trips_by_plan.setdefault(trip.month_plan_id, []).append(trip)
    for plan_id, grouped_trips in trips_by_plan.items():
        month_plan = grouped_trips[0].month_plan
        for trip_row in build_trip_odometer_rows(month_plan, grouped_trips):
            trip = trip_row["trip"]
            rows.append(
                {
                    "driver_name": month_plan.driver.full_name,
                    "plate_number": month_plan.vehicle.plate_number,
                    "trip_date": format_date_sk(trip.trip_date.isoformat()),
                    "odometer_start_km": trip_row["odometer_start_km"],
                    "odometer_end_km": trip_row["odometer_end_km"],
                    "purpose": trip_purpose_label(trip),
                    "start_address": "" if trip.is_private else trip.start_address,
                    "end_address": "" if trip.is_private else trip.end_address,
                    "distance_km": trip.distance_km,
                }
            )
    return rows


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


def _plate_taken(db: Session, plate_number: str) -> bool:
    return db.query(models.Vehicle.id).filter(models.Vehicle.plate_number == plate_number).first() is not None


def _licence_taken(db: Session, license_number: str) -> bool:
    return db.query(models.Driver.id).filter(models.Driver.license_number == license_number).first() is not None


def _period_taken(db: Session, vehicle_id: int, year: int, month: int) -> bool:
    return (
        db.query(models.MonthPlan.id)
        .filter(models.MonthPlan.vehicle_id == vehicle_id, models.MonthPlan.year == year, models.MonthPlan.month == month)
        .first()
        is not None
    )


@app.post("/vehicles")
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


@app.put("/vehicles/{vehicle_id}")
def update_vehicle(vehicle_id: int, payload: schemas.VehicleUpdate, db: Session = Depends(get_db)) -> dict:
    vehicle = db.get(models.Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vozidlo sa nenašlo")
    if payload.default_driver_id and not db.get(models.Driver, payload.default_driver_id):
        raise HTTPException(status_code=404, detail="Hlavný vodič sa nenašiel")
    for key, value in payload.model_dump().items():
        setattr(vehicle, key, value)
    try:
        db.flush()
        ensure_vehicle_customer_catalog(db, vehicle)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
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


@app.delete("/vehicles/{vehicle_id}")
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


@app.post("/drivers")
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


@app.put("/drivers/{driver_id}")
def update_driver(driver_id: int, payload: schemas.DriverUpdate, db: Session = Depends(get_db)) -> dict:
    driver = db.get(models.Driver, driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Vodič sa nenašiel")
    for key, value in payload.model_dump().items():
        setattr(driver, key, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Vodiča sa nepodarilo upraviť, koliduje s existujúcimi údajmi") from exc
    db.refresh(driver)
    return serialize_driver(driver)


@app.delete("/drivers/{driver_id}")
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

    content = file.file.read().decode("utf-8-sig")
    preview_line = content.splitlines()[0] if content.splitlines() else ""
    delimiter = ";" if preview_line.count(";") > preview_line.count(",") else ","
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

    settings_row = ensure_settings_row(db)
    created = 0
    updated = 0
    failed = 0
    errors: list[dict] = []

    for row_idx, row in enumerate(reader, start=2):
        name = (row.get(name_key) or "").strip()
        address = (row.get(addr_key) or "").strip()
        if not name or not address:
            failed += 1
            errors.append({"row": row_idx, "reason": "chýba názov alebo adresa"})
            continue
        distance_value = (row.get(dist_key) or "").strip() if dist_key else ""
        distance_km: float | None = None
        if distance_value:
            try:
                distance_km = float(distance_value.replace(",", "."))
            except ValueError:
                distance_km = None
                errors.append({"row": row_idx, "reason": f"neplatná vzdialenosť: {distance_value}"})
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
    year: int | None = None,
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


@app.post("/refuels")
def create_refuel(payload: schemas.RefuelCreate, db: Session = Depends(get_db)) -> dict:
    month_plan = resolve_month_plan_for_refuel(payload, db)
    if payload.liters > month_plan.vehicle.tank_capacity_l:
        raise HTTPException(
            status_code=400,
            detail=f"Natankované litre presahujú kapacitu nádrže ({_num_sk(month_plan.vehicle.tank_capacity_l)} l)",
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
            detail=f"Natankované litre presahujú kapacitu nádrže ({_num_sk(month_plan.vehicle.tank_capacity_l)} l)",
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
    year: int | None = None,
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


@app.post("/vehicles/bulk-delete")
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


@app.post("/drivers/bulk-delete")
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
            "Rozdiel medzi odhadovanou spotrebou a tankovaním je väčší ako 10 l. "
            "Skontroluj ručné jazdy alebo spotrebu vozidla."
        )

    km_difference = round(total_km - target_km, 1)
    if abs(km_difference) >= 1.0:  # the generator itself tolerates 0.2 km
        direction = "viac" if km_difference > 0 else "menej"
        km_warning = (
            f"Spolu km za mesiac: {_num_sk(total_km)}, plán na mesiac: {_num_sk(target_km)} km "
            f"({direction} o {_num_sk(abs(km_difference))} km)."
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

    stream = BytesIO()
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
    year: int | None = None,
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
    year: int | None = None,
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

    stream = BytesIO()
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
