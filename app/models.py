from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    plate_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    expected_consumption_l_per_100km: Mapped[float] = mapped_column(Float, nullable=False)
    tank_capacity_l: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)
    default_driver_id: Mapped[int | None] = mapped_column(ForeignKey("drivers.id"), nullable=True)
    use_custom_customer_catalog: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    month_plans: Mapped[list["MonthPlan"]] = relationship(back_populates="vehicle")
    default_driver: Mapped["Driver | None"] = relationship(foreign_keys=[default_driver_id])


class Driver(Base):
    __tablename__ = "drivers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    license_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)

    month_plans: Mapped[list["MonthPlan"]] = relationship(back_populates="driver")


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    address: Mapped[str] = mapped_column(String(256), nullable=False)
    distance_from_base_km: Mapped[float] = mapped_column(Float, nullable=False)
    active_for_generation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id"), nullable=True)
    source_customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    vehicle: Mapped[Vehicle | None] = relationship(foreign_keys=[vehicle_id])
    source_customer: Mapped["Customer | None"] = relationship(remote_side="Customer.id", foreign_keys=[source_customer_id])


class MonthPlan(Base):
    __tablename__ = "month_plans"
    __table_args__ = (UniqueConstraint("vehicle_id", "year", "month", name="uq_vehicle_period"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), nullable=False)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.id"), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    base_address: Mapped[str] = mapped_column(String(256), nullable=False)
    start_odometer_km: Mapped[int] = mapped_column(Integer, nullable=False)
    end_odometer_km: Mapped[int] = mapped_column(Integer, nullable=False)
    private_km_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    private_km_ratio_percent: Mapped[float] = mapped_column(Float, nullable=False, default=10.0)

    vehicle: Mapped[Vehicle] = relationship(back_populates="month_plans")
    driver: Mapped[Driver] = relationship(back_populates="month_plans")
    refuels: Mapped[list["Refuel"]] = relationship(back_populates="month_plan", cascade="all,delete")
    trips: Mapped[list["Trip"]] = relationship(back_populates="month_plan", cascade="all,delete")


class Refuel(Base):
    __tablename__ = "refuels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    month_plan_id: Mapped[int] = mapped_column(ForeignKey("month_plans.id"), nullable=False)
    refuel_date: Mapped[date] = mapped_column(Date, nullable=False)
    liters: Mapped[float] = mapped_column(Float, nullable=False)
    odometer_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_price_eur: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_city: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_foreign: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    month_plan: Mapped[MonthPlan] = relationship(back_populates="refuels")


class Trip(Base):
    __tablename__ = "trips"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    month_plan_id: Mapped[int] = mapped_column(ForeignKey("month_plans.id"), nullable=False)
    trip_date: Mapped[date] = mapped_column(Date, nullable=False)
    trip_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True)
    start_address: Mapped[str] = mapped_column(String(256), nullable=False)
    end_address: Mapped[str] = mapped_column(String(256), nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_private: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    note: Mapped[str | None] = mapped_column(String(256), nullable=True)

    month_plan: Mapped[MonthPlan] = relationship(back_populates="trips")
    customer: Mapped[Customer | None] = relationship()


class AppSettings(Base):
    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    company_ico: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    company_logo_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    company_base_address: Mapped[str | None] = mapped_column(String(256), nullable=True)


class Holiday(Base):
    __tablename__ = "holidays"
    __table_args__ = (UniqueConstraint("holiday_date", name="uq_holiday_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    holiday_date: Mapped[date] = mapped_column(Date, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)


class User(Base):
    """A web user (the emergency account from the environment is NEVER stored here)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(32), nullable=False)
    name_key: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)  # casefolded name: uniqueness
    display_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class AuthSession(Base):
    """A cookie session. Only the SHA-256 of the token is stored. user_id NULL = emergency account (deleted at every
    start). Role and is_active are read from `users` on every request, never stored here. No foreign key on
    purpose: the code deletes the sessions of a user explicitly and does not rely on cascades."""

    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
