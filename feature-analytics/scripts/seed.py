#!/usr/bin/env python3
"""
Seed script: generates 5,000 realistic feature usage events into the database.
Run with: python scripts/seed.py
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import random
from datetime import datetime, timedelta, timezone
from app.db.database import SessionLocal, engine, Base
from app.models.event import FeatureEvent
import uuid

Base.metadata.create_all(bind=engine)

FEATURES = [
    "search", "voice_call", "video_call", "hotspot", "data_boost",
    "international_roaming", "autopay", "paperless_billing", "device_protection",
    "family_controls", "spam_shield", "caller_id", "voicemail", "wifi_calling",
    "scam_shield", "t_life_app", "digits", "name_id", "app_store", "usage_dashboard",
]

PLANS = ["Essentials", "Magenta", "Magenta_MAX", "Go5G", "Go5G_Plus", "Business_Unlimited"]
DEVICES = ["iOS", "Android", "Web", "Tablet"]
REGIONS = ["northwest", "southwest", "northeast", "southeast", "midwest", "central"]

NOW = datetime.utcnow()


def random_timestamp() -> datetime:
    delta = timedelta(days=random.randint(0, 90), hours=random.randint(0, 23), minutes=random.randint(0, 59))
    return NOW - delta


def seed(n: int = 5000):
    db = SessionLocal()
    print(f"Seeding {n} events...")
    batch = []
    for _ in range(n):
        batch.append(FeatureEvent(
            id=str(uuid.uuid4()),
            feature_name=random.choice(FEATURES),
            user_id=f"user_{random.randint(1, 500):04d}",
            timestamp=random_timestamp(),
            metadata_={
                "plan": random.choice(PLANS),
                "device": random.choice(DEVICES),
                "region": random.choice(REGIONS),
                "app_version": f"{random.randint(1,5)}.{random.randint(0,9)}.{random.randint(0,9)}",
            },
        ))
        if len(batch) >= 500:
            db.add_all(batch)
            db.commit()
            batch = []
    if batch:
        db.add_all(batch)
        db.commit()
    db.close()
    print(f"Done. {n} events seeded.")


if __name__ == "__main__":
    seed()
