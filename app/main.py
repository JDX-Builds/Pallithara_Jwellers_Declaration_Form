from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.models.db import Base, engine
from app.models import orm_models
from app.models.migrate import run_migrations
from app.routers import documents, forms, branch, transactions

Base.metadata.create_all(bind=engine)
run_migrations(engine, Base)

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