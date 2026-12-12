from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.models.db import get_db
from app.models.schemas import NextTransactionNo
from app.services.branch_service import BranchNotConfiguredError, peek_next_transaction_no

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("/next-number", response_model=NextTransactionNo)
def next_number(db: Session = Depends(get_db)):
    """
    Preview of the number the next save will get. It is NOT reserved: the real
    number is issued by the server when the declaration is saved.
    """
    try:
        return NextTransactionNo(transaction_no=peek_next_transaction_no(db))
    except BranchNotConfiguredError:
        raise HTTPException(status_code=409, detail="Branch setup is not completed")