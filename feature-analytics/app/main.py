from fastapi import FastAPI
from app.db.database import engine, Base
from app.routers import events, analytics

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Feature Usage Analytics API",
    description="Ingest and analyze feature usage events",
    version="1.0.0",
)

app.include_router(events.router, prefix="/events", tags=["Events"])
app.include_router(analytics.router, prefix="/analytics", tags=["Analytics"])


@app.get("/health")
def health():
    return {"status": "ok"}
