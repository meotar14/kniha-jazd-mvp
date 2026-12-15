import math
from datetime import date, datetime

from sqlalchemy import Numeric, inspect as sa_inspect, text
from sqlalchemy.orm import Session

from . import models
from .version import APP_CONTACTS, APP_VERSION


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


SECTION_MODELS = {
    "settings": models.AppSettings,
    "drivers": models.Driver,
    "vehicles": models.Vehicle,
    "customers": models.Customer,
    "month_plans": models.MonthPlan,
    "trips": models.Trip,
    "refuels": models.Refuel,
    "holidays": models.Holiday,
}


class BackupNumberError(ValueError):
    """A number in a backup file is not a finite number. The text is the Slovak message for the user."""


def _float_columns(model) -> list[str]:
    """Names of the number columns of a model (derived, never hand-listed). Float subclasses Numeric, so one check covers both."""
    return [c.key for c in sa_inspect(model).columns if isinstance(c.type, Numeric)]


def normalize_backup_numbers(payload: dict, sections: list[str]) -> None:
    """Before anything is written: every Float column value of the selected sections becomes a real finite float
    (a JSON string such as "12.5" is converted; "NaN", "inf", "1e999" and text that is no number are refused).
    Raises BackupNumberError naming section, row (1-based) and field; the payload is changed only on success."""
    pending: list[tuple[dict, str, float]] = []
    for section in sections:
        model = SECTION_MODELS.get(section)
        data = payload.get(section)
        if model is None or data is None:
            continue
        rows = [data] if isinstance(data, dict) else data if isinstance(data, list) else []
        columns = _float_columns(model)
        for index, row in enumerate(rows, start=1):
            if not isinstance(row, dict):
                continue
            for field in columns:
                value = row.get(field)
                if value is None:
                    continue
                try:
                    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
                        raise ValueError(value)
                    number = float(value)
                    if not math.isfinite(number):
                        raise ValueError(value)
                except (ValueError, OverflowError):
                    raise BackupNumberError(
                        f"Súbor zálohy: neplatné číslo v sekcii {section}, riadok {index}, pole {field}. Nič sa nezmenilo."
                    ) from None
                pending.append((row, field, number))
    for row, field, number in pending:
        row[field] = number


def find_non_finite_in_export(payload: dict) -> str | None:
    """First non-finite number of an export payload as 'tabuľka, id, pole' text, or None."""
    for section, model in SECTION_MODELS.items():
        data = payload.get(section)
        rows = [data] if isinstance(data, dict) else data if isinstance(data, list) else []
        for row in rows:
            if not isinstance(row, dict):
                continue
            for field in _float_columns(model):
                value = row.get(field)
                if isinstance(value, float) and not math.isfinite(value):
                    return f"tabuľka {model.__tablename__}, id {row.get('id')}, pole {field}"
    return None


def ensure_settings_row(db: Session) -> models.AppSettings:
    row = db.query(models.AppSettings).filter(models.AppSettings.id == 1).first()
    if row:
        return row
    row = models.AppSettings(id=1, company_name="", company_ico="", company_logo_url=None, company_base_address=None)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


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


def check_backup_meta_sections(payload: dict) -> None:
    """meta.sections, when the file has it, must be a list of strings (else BackupNumberError, a 400 before anything is written)."""
    meta = payload.get("meta")
    if not isinstance(meta, dict) or meta.get("sections") is None:
        return
    value = meta["sections"]
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise BackupNumberError("Súbor zálohy: meta.sections musí byť zoznam. Nič sa nezmenilo.")


def check_backup_structure(payload: dict, sections: list[str]) -> None:
    """Before anything is written: every selected section that the file has is a list of objects ([] is a legitimately empty
    table); settings is an object (null and {} keep the stored settings). A missing section is left to the callers."""
    for section in sections:
        if section not in payload:
            continue
        data = payload[section]
        if section == "settings":
            if data is not None and not isinstance(data, dict):
                raise BackupNumberError("Súbor zálohy: sekcia settings musí byť objekt. Nič sa nezmenilo.")
            continue
        if not isinstance(data, list):
            raise BackupNumberError(f"Súbor zálohy: sekcia {section} musí byť zoznam záznamov. Nič sa nezmenilo.")
        for index, row in enumerate(data, start=1):
            if not isinstance(row, dict):
                raise BackupNumberError(f"Súbor zálohy: v sekcii {section} je riadok {index} bez záznamu. Nič sa nezmenilo.")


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
