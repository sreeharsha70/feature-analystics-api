from pydantic import BaseModel, Field, field_validator
from typing import Optional, Any
from datetime import datetime, timezone


class EventIn(BaseModel):
    feature_name: str = Field(..., min_length=1, max_length=200)
    user_id: str = Field(..., min_length=1, max_length=200)
    timestamp: Optional[datetime] = None
    metadata: Optional[dict[str, Any]] = None

    @field_validator("timestamp", mode="before")
    @classmethod
    def default_timestamp(cls, v):
        return v or datetime.now(timezone.utc)


class EventOut(BaseModel):
    id: str
    feature_name: str
    user_id: str
    timestamp: datetime
    metadata: Optional[dict[str, Any]] = None

    model_config = {"from_attributes": True}

    @classmethod
    def from_orm_event(cls, obj):
        return cls(
            id=obj.id,
            feature_name=obj.feature_name,
            user_id=obj.user_id,
            timestamp=obj.timestamp,
            metadata=obj.metadata_,
        )


class BatchEventIn(BaseModel):
    events: list[EventIn] = Field(..., min_length=1, max_length=1000)


class BatchResult(BaseModel):
    accepted: int
    ids: list[str]


class UsageResult(BaseModel):
    feature_name: str
    event_count: int


class UniqueUsersResult(BaseModel):
    feature_name: str
    unique_users: int


class TopFeatureResult(BaseModel):
    rank: int
    feature_name: str
    event_count: int


class BreakdownResult(BaseModel):
    dimension_value: Optional[str]
    feature_name: str
    event_count: int
