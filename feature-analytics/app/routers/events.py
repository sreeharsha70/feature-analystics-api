from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.models.event import FeatureEvent
from app.schemas.event import EventIn, EventOut, BatchEventIn, BatchResult
import uuid
from datetime import timezone

router = APIRouter()


def _build_orm_event(event_in: EventIn) -> FeatureEvent:
    ts = event_in.timestamp
    if ts and ts.tzinfo is not None:
        ts = ts.replace(tzinfo=None)
    return FeatureEvent(
        id=str(uuid.uuid4()),
        feature_name=event_in.feature_name,
        user_id=event_in.user_id,
        timestamp=ts,
        metadata_=event_in.metadata,
    )


@router.post("", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def ingest_event(event: EventIn, db: Session = Depends(get_db)):
    """Ingest a single feature usage event."""
    orm_event = _build_orm_event(event)
    db.add(orm_event)
    db.commit()
    db.refresh(orm_event)
    return EventOut.from_orm_event(orm_event)


@router.post("/batch", response_model=BatchResult, status_code=status.HTTP_201_CREATED)
def ingest_batch(payload: BatchEventIn, db: Session = Depends(get_db)):
    """Ingest a batch of feature usage events (up to 1000)."""
    orm_events = [_build_orm_event(e) for e in payload.events]
    db.add_all(orm_events)
    db.commit()
    return BatchResult(accepted=len(orm_events), ids=[e.id for e in orm_events])
