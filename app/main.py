from fastapi import FastAPI

from app.models.db import Base, engine
from app.models import orm_models
from app.routers import documents, forms

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Pallithara Jewellers - Declaration Form Backend")

app.include_router(documents.router)
app.include_router(forms.router)


@app.get("/")
def root():
    return {"status": "running", "service": "declaration-form-backend"}