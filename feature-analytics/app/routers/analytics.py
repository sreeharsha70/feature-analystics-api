from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, distinct
from typing import Optional
from datetime import datetime, timezone
from app.db.database import get_db
from app.models.event import FeatureEvent
from app.schemas.event import UsageResult, UniqueUsersResult, TopFeatureResult, BreakdownResult

router = APIRouter()


def _base_query(db: Session, feature_name: Optional[str], start: Optional[datetime], end: Optional[datetime]):
    q = db.query(FeatureEvent)
    if feature_name:
        q = q.filter(FeatureEvent.feature_name == feature_name)
    if start:
        s = start.replace(tzinfo=None) if start.tzinfo else start
        q = q.filter(FeatureEvent.timestamp >= s)
    if end:
        e = end.replace(tzinfo=None) if end.tzinfo else end
        q = q.filter(FeatureEvent.timestamp <= e)
    return q


@router.get("/usage", response_model=list[UsageResult])
def get_usage(
    feature_name: Optional[str] = Query(None, description="Filter by feature name"),
    start: Optional[datetime] = Query(None, description="Start of time window (ISO 8601)"),
    end: Optional[datetime] = Query(None, description="End of time window (ISO 8601)"),
    db: Session = Depends(get_db),
):
    """Total event count per feature, optionally filtered by feature and time window."""
    q = _base_query(db, feature_name, start, end)
    rows = (
        q.with_entities(FeatureEvent.feature_name, func.count(FeatureEvent.id).label("event_count"))
        .group_by(FeatureEvent.feature_name)
        .order_by(func.count(FeatureEvent.id).desc())
        .all()
    )
    return [UsageResult(feature_name=r.feature_name, event_count=r.event_count) for r in rows]


@router.get("/unique-users", response_model=list[UniqueUsersResult])
def get_unique_users(
    feature_name: Optional[str] = Query(None),
    start: Optional[datetime] = Query(None),
    end: Optional[datetime] = Query(None),
    db: Session = Depends(get_db),
):
    """Distinct user count per feature over the given time window."""
    q = _base_query(db, feature_name, start, end)
    rows = (
        q.with_entities(
            FeatureEvent.feature_name,
            func.count(distinct(FeatureEvent.user_id)).label("unique_users"),
        )
        .group_by(FeatureEvent.feature_name)
        .order_by(func.count(distinct(FeatureEvent.user_id)).desc())
        .all()
    )
    return [UniqueUsersResult(feature_name=r.feature_name, unique_users=r.unique_users) for r in rows]


@router.get("/top-features", response_model=list[TopFeatureResult])
def get_top_features(
    n: int = Query(10, ge=1, le=100, description="Number of top features to return"),
    start: Optional[datetime] = Query(None),
    end: Optional[datetime] = Query(None),
    db: Session = Depends(get_db),
):
    """Top N features by event count in the given time window."""
    q = _base_query(db, None, start, end)
    rows = (
        q.with_entities(FeatureEvent.feature_name, func.count(FeatureEvent.id).label("event_count"))
        .group_by(FeatureEvent.feature_name)
        .order_by(func.count(FeatureEvent.id).desc())
        .limit(n)
        .all()
    )
    return [
        TopFeatureResult(rank=i + 1, feature_name=r.feature_name, event_count=r.event_count)
        for i, r in enumerate(rows)
    ]


@router.get("/breakdown", response_model=list[BreakdownResult])
def get_breakdown(
    dimension: str = Query(..., description="Metadata key to group by (e.g. 'plan', 'device')"),
    feature_name: Optional[str] = Query(None),
    start: Optional[datetime] = Query(None),
    end: Optional[datetime] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Event count grouped by a metadata dimension value and feature.
    Uses SQLite JSON extraction (json_extract).
    """
    q = _base_query(db, feature_name, start, end)
    dim_expr = func.json_extract(FeatureEvent.metadata_, f"$.{dimension}").label("dimension_value")
    rows = (
        q.with_entities(dim_expr, FeatureEvent.feature_name, func.count(FeatureEvent.id).label("event_count"))
        .group_by("dimension_value", FeatureEvent.feature_name)
        .order_by(func.count(FeatureEvent.id).desc())
        .all()
    )
    return [
        BreakdownResult(dimension_value=r.dimension_value, feature_name=r.feature_name, event_count=r.event_count)
        for r in rows
    ]
