from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.models.db import get_db
from app.models.schemas import BranchSettingsCreate, BranchSettingsResponse
from app.services.branch_service import (
    BranchAlreadySetError,
    create_branch_settings,
    get_branch_settings,
)

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/branch", response_model=BranchSettingsResponse)
def read_branch(db: Session = Depends(get_db)):
    """404 until the one-time branch setup has been done."""
    row = get_branch_settings(db)
    if row is None:
        raise HTTPException(status_code=404, detail="Branch is not set up yet")
    return row


@router.post("/branch", response_model=BranchSettingsResponse, status_code=201)
def setup_branch(data: BranchSettingsCreate, db: Session = Depends(get_db)):
    """One-time setup. A second call returns 409 (no edit endpoint on purpose)."""
    try:
        return create_branch_settings(db, data.branch_name, data.short_form)
    except BranchAlreadySetError:
        raise HTTPException(status_code=409, detail="Branch is already set up")