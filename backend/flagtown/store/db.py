"""SQLite engine. The tables are created when the engine is made, i.e. on startup (B18).

`create_all` makes missing tables but never changes existing ones, so a column added later
(e.g. `decisions.repairs_json`, D-028) is added to an older database here. Only nullable
columns are added this way, which keeps it safe: existing rows just read NULL.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, inspect
from sqlmodel import SQLModel, create_engine

from flagtown.store import models  # noqa: F401  (registers the tables)


def make_engine(database_url: str) -> Engine:
    connect_args = {}
    if database_url.startswith("sqlite:///"):
        Path(database_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        connect_args = {"check_same_thread": False}
    engine = create_engine(database_url, connect_args=connect_args)
    SQLModel.metadata.create_all(engine)
    add_missing_columns(engine)
    return engine


def add_missing_columns(engine: Engine) -> list[str]:
    """Add nullable model columns that an older database lacks. Returns what was added."""
    inspector = inspect(engine)
    added: list[str] = []
    for table in SQLModel.metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        present = {c["name"] for c in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in present or not column.nullable:
                continue
            kind = column.type.compile(dialect=engine.dialect)
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {kind}'
                )
            added.append(f"{table.name}.{column.name}")
    return added
