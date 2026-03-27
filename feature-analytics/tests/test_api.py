"""
PyTest test suite for Feature Usage Analytics API.
Uses an in-memory SQLite database — no side effects on the real DB.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.db.database import Base, get_db
 
# ── Test DB setup ─────────────────────────────────────────────────────────────
 
# Use a file-based test DB (not :memory:) so the same tables are visible
# across threads (FastAPI runs handlers in a threadpool).
TEST_DB_URL = "sqlite:///./test_analytics.db"
 
test_engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
 
 
def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()
 
 
@pytest.fixture(autouse=True)
def setup_db():
    # Create all tables on the test engine before each test
    Base.metadata.create_all(bind=test_engine)
 
    # Import app here so the override is set before any request is made
    from app.main import app
    app.dependency_overrides[get_db] = override_get_db
    yield
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
 
 
@pytest.fixture
def client(setup_db):
    from app.main import app
    return TestClient(app)
 
 
# ── Health ────────────────────────────────────────────────────────────────────
 
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
 
 
# ── Event ingestion ───────────────────────────────────────────────────────────
 
def test_ingest_single_event(client):
    payload = {"feature_name": "search", "user_id": "u001"}
    r = client.post("/events", json=payload)
    assert r.status_code == 201
    data = r.json()
    assert data["feature_name"] == "search"
    assert data["user_id"] == "u001"
    assert "id" in data
    assert "timestamp" in data
 
 
def test_ingest_event_with_metadata(client):
    payload = {
        "feature_name": "hotspot",
        "user_id": "u002",
        "metadata": {"plan": "Magenta", "device": "iOS"},
    }
    r = client.post("/events", json=payload)
    assert r.status_code == 201
    assert r.json()["metadata"]["plan"] == "Magenta"
 
 
def test_ingest_event_missing_feature_name(client):
    r = client.post("/events", json={"user_id": "u001"})
    assert r.status_code == 422
 
 
def test_ingest_event_missing_user_id(client):
    r = client.post("/events", json={"feature_name": "search"})
    assert r.status_code == 422
 
 
def test_ingest_batch(client):
    payload = {
        "events": [
            {"feature_name": "search", "user_id": "u001"},
            {"feature_name": "video_call", "user_id": "u002"},
            {"feature_name": "hotspot", "user_id": "u001"},
        ]
    }
    r = client.post("/events/batch", json=payload)
    assert r.status_code == 201
    data = r.json()
    assert data["accepted"] == 3
    assert len(data["ids"]) == 3
 
 
def test_ingest_batch_empty_fails(client):
    r = client.post("/events/batch", json={"events": []})
    assert r.status_code == 422
 
 
# ── Analytics: usage ──────────────────────────────────────────────────────────
 
def _seed(client, events):
    client.post("/events/batch", json={"events": events})
 
 
def test_analytics_usage_total(client):
    _seed(client, [
        {"feature_name": "search", "user_id": "u1"},
        {"feature_name": "search", "user_id": "u2"},
        {"feature_name": "hotspot", "user_id": "u1"},
    ])
    r = client.get("/analytics/usage")
    assert r.status_code == 200
    data = {row["feature_name"]: row["event_count"] for row in r.json()}
    assert data["search"] == 2
    assert data["hotspot"] == 1
 
 
def test_analytics_usage_filter_by_feature(client):
    _seed(client, [
        {"feature_name": "search", "user_id": "u1"},
        {"feature_name": "hotspot", "user_id": "u1"},
    ])
    r = client.get("/analytics/usage?feature_name=search")
    assert r.status_code == 200
    assert len(r.json()) == 1
    assert r.json()[0]["feature_name"] == "search"
 
 
def test_analytics_usage_time_window(client):
    _seed(client, [
        {"feature_name": "search", "user_id": "u1", "timestamp": "2024-01-15T10:00:00"},
        {"feature_name": "search", "user_id": "u2", "timestamp": "2024-06-15T10:00:00"},
    ])
    r = client.get("/analytics/usage?start=2024-01-01T00:00:00&end=2024-02-01T00:00:00")
    assert r.status_code == 200
    data = {row["feature_name"]: row["event_count"] for row in r.json()}
    assert data.get("search") == 1
 
 
# ── Analytics: unique users ───────────────────────────────────────────────────
 
def test_analytics_unique_users(client):
    _seed(client, [
        {"feature_name": "search", "user_id": "u1"},
        {"feature_name": "search", "user_id": "u1"},  # same user again
        {"feature_name": "search", "user_id": "u2"},
    ])
    r = client.get("/analytics/unique-users?feature_name=search")
    assert r.status_code == 200
    assert r.json()[0]["unique_users"] == 2
 
 
# ── Analytics: top features ───────────────────────────────────────────────────
 
def test_analytics_top_features(client):
    _seed(client, [
        {"feature_name": "search", "user_id": "u1"},
        {"feature_name": "search", "user_id": "u2"},
        {"feature_name": "search", "user_id": "u3"},
        {"feature_name": "hotspot", "user_id": "u1"},
        {"feature_name": "hotspot", "user_id": "u2"},
        {"feature_name": "video_call", "user_id": "u1"},
    ])
    r = client.get("/analytics/top-features?n=2")
    assert r.status_code == 200
    results = r.json()
    assert len(results) == 2
    assert results[0]["feature_name"] == "search"
    assert results[0]["rank"] == 1
    assert results[1]["feature_name"] == "hotspot"
    assert results[1]["rank"] == 2
 
 
def test_analytics_top_features_n_validation(client):
    r = client.get("/analytics/top-features?n=0")
    assert r.status_code == 422
    r = client.get("/analytics/top-features?n=101")
    assert r.status_code == 422
 
 
# ── Analytics: breakdown ──────────────────────────────────────────────────────
 
def test_analytics_breakdown_by_plan(client):
    _seed(client, [
        {"feature_name": "search", "user_id": "u1", "metadata": {"plan": "Magenta"}},
        {"feature_name": "search", "user_id": "u2", "metadata": {"plan": "Magenta"}},
        {"feature_name": "search", "user_id": "u3", "metadata": {"plan": "Essentials"}},
        {"feature_name": "hotspot", "user_id": "u1", "metadata": {"plan": "Magenta"}},
    ])
    r = client.get("/analytics/breakdown?dimension=plan&feature_name=search")
    assert r.status_code == 200
    data = {row["dimension_value"]: row["event_count"] for row in r.json()}
    assert data["Magenta"] == 2
    assert data["Essentials"] == 1
 
 
def test_analytics_breakdown_missing_dimension(client):
    r = client.get("/analytics/breakdown")
    assert r.status_code == 422
 