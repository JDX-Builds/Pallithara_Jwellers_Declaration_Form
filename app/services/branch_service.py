"""
Branch setup and transaction-number issuing.

Numbers are issued with a counter row per short form. The UPDATE is the first
write in the caller's transaction, so SQLite takes its write lock right there:
concurrent saves queue up (busy timeout) and each one gets its own number.
The number is consumed in the SAME transaction that inserts the record, so a
failed save never burns a number, and a number is never handed out twice.
"""
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.orm_models import BranchSetting

FIRST_NUMBER = 1001  # counter starts at 1000, first issued number is 1001


class BranchAlreadySetError(Exception):
    pass


class BranchNotConfiguredError(Exception):
    pass


def get_branch_settings(db: Session) -> BranchSetting | None:
    return db.query(BranchSetting).filter(BranchSetting.id == 1).first()


def create_branch_settings(db: Session, branch_name: str, short_form: str) -> BranchSetting:
    if get_branch_settings(db) is not None:
        raise BranchAlreadySetError()
    row = BranchSetting(id=1, branch_name=branch_name, short_form=short_form)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:          # two setups racing: the primary key (id=1) decides
        db.rollback()
        raise BranchAlreadySetError()
    db.refresh(row)
    return row


def peek_next_transaction_no(db: Session) -> str:
    """Preview only. Does NOT consume the number."""
    branch = get_branch_settings(db)
    if branch is None:
        raise BranchNotConfiguredError()
    last = db.execute(
        text("SELECT last_number FROM transaction_counters WHERE short_form = :s"),
        {"s": branch.short_form},
    ).scalar()
    return f"{branch.short_form}{(last if last is not None else FIRST_NUMBER - 1) + 1}"


def issue_transaction_no(db: Session, short_form: str) -> str:
    """
    Consumes and returns the next number. Does NOT commit: the caller commits it
    together with the declaration record (all or nothing).
    """
    params = {"s": short_form, "start": FIRST_NUMBER - 1}
    db.execute(
        text("INSERT INTO transaction_counters (short_form, last_number) "
             "VALUES (:s, :start) ON CONFLICT (short_form) DO NOTHING"),
        params,
    )
    db.execute(
        text("UPDATE transaction_counters SET last_number = last_number + 1 "
             "WHERE short_form = :s"),
        params,
    )
    number = db.execute(
        text("SELECT last_number FROM transaction_counters WHERE short_form = :s"),
        params,
    ).scalar_one()
    return f"{short_form}{number}"