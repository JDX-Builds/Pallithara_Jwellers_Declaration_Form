from fastapi import FastAPI

from app.models.db import Base, engine
from app.models import orm_models  # ensures models are registered before create_all
from app.routers import documents

# Creates all tables defined in orm_models.py if they don't already exist
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Pallithara Jewellers - Declaration Form Backend", version="1.0.0")

app.include_router(documents.router)


@app.get("/")
def root():
    return {"status": "running", "service": "declaration-form-backend"}