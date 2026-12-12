"""
Tiny startup migration for SQLite.

Base.metadata.create_all() creates missing TABLES but never adds columns to a
table that already exists. This adds any missing nullable columns and the
unique index on transaction_no, so an existing data/local.db keeps working.
"""
import logging

from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError

log = logging.getLogger("migrate")

TXN_INDEX = "uq_declaration_records_transaction_no"


def run_migrations(engine, base) -> None:
    insp = inspect(engine)

    with engine.begin() as conn:
        for table in base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            existing = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in existing:
                    continue
                if not col.nullable and col.default is None and col.server_default is None:
                    log.warning("cannot auto-add NOT NULL column %s.%s", table.name, col.name)
                    continue
                col_type = col.type.compile(dialect=engine.dialect)
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col_type}'))
                log.info("added column %s.%s", table.name, col.name)

    # Unique index in its own transaction: it fails if old data already has duplicates.
    try:
        with engine.begin() as conn:
            conn.execute(text(
                f'CREATE UNIQUE INDEX IF NOT EXISTS {TXN_INDEX} '
                'ON declaration_records (transaction_no)'
            ))
    except DBAPIError:
        log.warning(
            "Could not enforce unique transaction_no: existing records contain "
            "duplicate transaction numbers. Fix them, then restart."
        )