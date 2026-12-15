"""0.8.0 round 3b, T3: every number-like column of the backup sections is covered by normalize_backup_numbers."""
import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app import backup


def test_float_is_a_numeric_so_one_isinstance_covers_both():
    assert issubclass(sa.Float, sa.Numeric)


def test_every_float_or_numeric_column_of_the_backup_sections_is_covered():
    missing = []
    for section, model in backup.SECTION_MODELS.items():
        covered = set(backup._float_columns(model))
        for column in sa.inspect(model).columns:
            if isinstance(column.type, (sa.Float, sa.Numeric)) and column.key not in covered:
                missing.append(f"{section}.{column.key}")
    assert missing == []


def test_a_plain_numeric_column_is_also_found():
    class Base(DeclarativeBase):
        pass

    class Probe(Base):
        __tablename__ = "probe"
        id: Mapped[int] = mapped_column(primary_key=True)
        amount: Mapped[float] = mapped_column(sa.Numeric(10, 2))
        ratio: Mapped[float] = mapped_column(sa.Float)
        name: Mapped[str] = mapped_column(sa.String(10))

    assert backup._float_columns(Probe) == ["amount", "ratio"]
