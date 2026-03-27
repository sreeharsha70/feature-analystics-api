from sqlalchemy import Column, String, DateTime, JSON
from sqlalchemy.dialects.sqlite import TEXT
import uuid
from datetime import datetime, timezone
from app.db.database import Base


class FeatureEvent(Base):
    __tablename__ = "feature_events"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    feature_name = Column(String, nullable=False, index=True)
    user_id = Column(String, nullable=False, index=True)
    timestamp = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    metadata_ = Column("metadata", JSON, nullable=True)
