"""Local test harness: in-memory SQLite, no server, synthetic data only.

The connection env is set to an unreachable host BEFORE the app is imported, so any
accidental use of the real PostgreSQL engine fails fast instead of reaching a database.
"""
import os
import signal
from pathlib import Path

os.environ["POSTGRES_HOST"] = "db-must-not-be-used.invalid"
os.environ["POSTGRES_PORT"] = "1"
os.environ["POSTGRES_DB"] = "test_unused"
os.environ["POSTGRES_USER"] = "test_unused"
os.environ["POSTGRES_PASSWORD"] = "test_unused"
# Login (invented values, set BEFORE the app is imported: the app refuses to start without them).
TEST_USERNAME = "kniha-test"
TEST_PASSWORD = "Test-Heslo-123456"
os.environ["APP_USERNAME"] = TEST_USERNAME
os.environ["APP_PASSWORD"] = TEST_PASSWORD
# The receipt scan is OFF unless a test turns it on (never a key from the developer's environment).
for _name in ("MISTRAL_API_KEY", "MISTRAL_API_KEY_FILE", "SCAN_ZDR_CONFIRMED", "MISTRAL_REGION", "SCAN_OCR_MODEL",
              "SCAN_EXTRACT_MODEL", "SCAN_MAX_BYTES"):
    os.environ.pop(_name, None)

import base64  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import models  # noqa: E402
from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app import receipts as _receipts  # noqa: E402

REAL_MAKE_CLIENT = _receipts.make_client  # the untouched factory (tests inspect it; the autouse guard replaces the module attribute)

def basic_header(username: str, password: str) -> dict[str, str]:
    token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
    return {"Authorization": f"Basic {token}"}


TEST_AUTH_HEADERS = basic_header(TEST_USERNAME, TEST_PASSWORD)

# ONE central mechanism: every TestClient built anywhere in the tests (fixtures, local imports) sends the test
# credentials by default. A test that passes its own `headers=` (even `{}`) keeps full control, so the login tests
# build explicitly unauthenticated clients with `TestClient(app, headers={})`.
_original_testclient_init = TestClient.__init__


def _testclient_init_with_default_auth(self, *args, headers=None, **kwargs):
    _original_testclient_init(self, *args, headers=TEST_AUTH_HEADERS if headers is None else headers, **kwargs)


TestClient.__init__ = _testclient_init_with_default_auth

UPLOADS_DIR = Path(__file__).resolve().parent.parent / "app" / "static" / "uploads"
TEST_TIMEOUT_SECONDS = 30


def precondition(condition, message: str) -> None:
    """Check a test precondition. Fails with pytest.fail (NOT AssertionError), so that a broken
    precondition can never be mistaken for the reproduced bug in an xfail(raises=AssertionError) test."""
    if not condition:
        pytest.fail(f"PRECONDITION FAILED: {message}", pytrace=False)


@pytest.fixture(autouse=True)
def _timeout():
    def _on_alarm(signum, frame):
        raise TimeoutError(f"test exceeded {TEST_TIMEOUT_SECONDS} s")

    previous = signal.signal(signal.SIGALRM, _on_alarm)
    signal.alarm(TEST_TIMEOUT_SECONDS)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def _snapshot_uploads() -> dict[str, tuple[int, int]]:
    if not UPLOADS_DIR.exists():
        return {}
    return {str(p.relative_to(UPLOADS_DIR)): (p.stat().st_size, p.stat().st_mtime_ns) for p in UPLOADS_DIR.rglob("*") if p.is_file()}


@pytest.fixture(autouse=True)
def _no_uploads_writes():
    existed = UPLOADS_DIR.exists()
    before = _snapshot_uploads()
    yield
    after = _snapshot_uploads()
    assert UPLOADS_DIR.exists() == existed, "test created or removed app/static/uploads"
    assert after == before, "test wrote under app/static/uploads"


@pytest.fixture(params=["fk_on", "fk_off"])
def fk_mode(request) -> str:
    return request.param


@pytest.fixture
def engine(fk_mode):
    eng = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    pragma = "ON" if fk_mode == "fk_on" else "OFF"

    @event.listens_for(eng, "connect")
    def _set_fk(dbapi_connection, _record):
        cur = dbapi_connection.cursor()
        cur.execute(f"PRAGMA foreign_keys={pragma}")
        cur.close()

    Base.metadata.create_all(bind=eng)
    yield eng
    eng.dispose()


@pytest.fixture
def session_factory(engine):
    return sessionmaker(bind=engine, autocommit=False, autoflush=False)


@pytest.fixture
def db(session_factory):
    session = session_factory()
    yield session
    session.close()


@pytest.fixture
def client(session_factory):
    def _override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    had_factory, previous_factory = hasattr(app.state, "session_factory"), getattr(app.state, "session_factory", None)
    app.state.session_factory = session_factory  # the middleware looks sessions up here (missing = loud failure)
    # No context manager: startup events (create_all on the real engine + Postgres-only migrations) never run.
    yield TestClient(app)
    app.dependency_overrides.clear()
    if had_factory:
        app.state.session_factory = previous_factory
    else:
        del app.state.session_factory


@pytest.fixture
def seed(db):
    """One vehicle, one driver, four customers with distances, one month plan (2026-03). All invented."""
    driver = models.Driver(full_name="Test Driver", license_number="TEST-LIC-001")
    db.add(driver)
    db.flush()
    vehicle = models.Vehicle(
        plate_number="TEST-001",
        model="Test Car",
        expected_consumption_l_per_100km=6.0,
        tank_capacity_l=50.0,
        default_driver_id=driver.id,
    )
    db.add(vehicle)
    db.flush()
    customers = [
        models.Customer(name=name, address=f"{name} Street 1, Testville", distance_from_base_km=km)
        for name, km in [("Customer Alpha", 10.0), ("Customer Beta", 25.0), ("Customer Gamma", 40.0), ("Customer Delta", 60.0)]
    ]
    db.add_all(customers)
    db.flush()
    plan = models.MonthPlan(
        vehicle_id=vehicle.id,
        driver_id=driver.id,
        year=2026,
        month=3,
        base_address="Test Base Street 1, Testville",
        start_odometer_km=10000,
        end_odometer_km=10600,
        private_km_enabled=False,
        private_km_ratio_percent=10.0,
    )
    db.add(plan)
    db.add(models.AppSettings(id=1, company_name="Test Company", company_ico="00000000", company_base_address="Test Base Street 1, Testville"))
    db.commit()
    return {
        "driver_id": driver.id,
        "vehicle_id": vehicle.id,
        "customer_ids": [c.id for c in customers],
        "plan_id": plan.id,
    }


@pytest.fixture
def fast_hashing(monkeypatch):
    """Opt-in: new password hashes and the dummy work use a cheap scrypt cost (stored hashes carry their own)."""
    from app import passwords

    monkeypatch.setattr(passwords, "COST", (2**10, 8, 1))


@pytest.fixture(autouse=True)
def _reset_auth_state():
    """The failed-Basic budget (and later the name waits) are process-global: every test starts clean."""
    from app import auth, auth_routes

    auth.reset_state()
    auth_routes.throttle.clear()
    yield
    auth.reset_state()
    auth_routes.throttle.clear()


@pytest.fixture(autouse=True)
def _scan_isolation(monkeypatch):
    """The receipt scan never reaches a network from a test: the HTTP client factory raises unless a test injects a
    fake transport; the admission counters start empty."""
    from app import receipts

    def _no_network():
        raise RuntimeError("a test tried to build a real HTTP client for the receipt scan")

    monkeypatch.setattr(receipts, "make_client", _no_network)
    receipts.admission.reset()
    yield
    receipts.admission.reset()
