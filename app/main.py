import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect

from app.models.db import Base, engine
from app.models import orm_models
from app.models.migrate import run_migrations
from app.routers import documents, forms, branch, transactions
from app.services.pdf_service import clear_generated_forms

log = logging.getLogger("startup")

# A database without the records table is a brand-new one (e.g. local.db was
# deleted). Its record ids start at 1 again, so PDFs left over from the old
# database must go: they belong to other customers.
_new_database = not inspect(engine).has_table(orm_models.DeclarationRecord.__tablename__)

Base.metadata.create_all(bind=engine)
run_migrations(engine, Base)

if _new_database:
    removed = clear_generated_forms()
    if removed:
        log.warning("New database created: removed %d old PDF files from generated_forms", removed)

app = FastAPI(title="Pallithara Jewellers - Declaration Form Backend")

# Local frontend development (Live Server commonly uses port 5500).
# Restrict this permissive pattern to localhost/127.0.0.1 origins.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(documents.router)
app.include_router(forms.router)
app.include_router(branch.router)
app.include_router(transactions.router)


@app.get("/")
def root():
    return {"status": "running", "service": "declaration-form-backend"}