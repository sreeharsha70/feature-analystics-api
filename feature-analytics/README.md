# Feature Usage Analytics API

A FastAPI service for ingesting and analyzing mobile feature usage events.

---

## Overview

This service ingests feature usage events from client applications and exposes analytics APIs for querying usage patterns, unique users, top features, and metadata-based breakdowns. The goal of this implementation is to demonstrate production-oriented design decisions under time constraints, not just a working API. This implementation prioritizes clarity, correctness, and clean structure, while documenting how it would evolve for production scale.

## Quick Start

### Docker

```bash
docker compose up --build
```

API available at `http://localhost:8000`. Docs at `http://localhost:8000/docs`.

### Local

```bash
python3 --version
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python scripts/seed.py       # seeds 5,000 events
uvicorn app.main:app --reload
```

### Try it quickly

#### Example queries

```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8000/events \
  -H "Content-Type: application/json" \
  -d '{"feature_name": "hotspot", "user_id": "user_0001", "metadata": {"plan": "Magenta", "device": "iOS"}}'
curl "http://localhost:8000/analytics/top-features?n=5"
curl "http://localhost:8000/analytics/usage"
curl "http://localhost:8000/analytics/breakdown?dimension=plan"
```

### Run Tests

```bash
pytest tests/ -v
```

---

## Data Model

Each event represents a single feature usage:

- `feature_name`: name of the feature
- `user_id`: user identifier
- `timestamp`: stored as UTC (timezone removed)
- `metadata`: flexible JSON (plan, device, region, etc.)

Example:

```bash
{
  "feature_name": "hotspot",
  "user_id": "user_0042",
  "timestamp": "2024-06-01T12:00:00Z",
  "metadata":
  {
    "plan": "Magenta",
    "device": "iOS"
  }
}
```

---

## API Reference

### Ingest Events

#### Single event

```text
POST /events
{
  "feature_name": "hotspot",
  "user_id": "user_0042",
  "timestamp": "2024-06-01T12:00:00Z",   // optional, defaults to now
  "metadata": { "plan": "Magenta", "device": "iOS" }  // optional
}

```

#### Batch (up to 1,000 events)

```text
POST /events/batch
{ "events": [ ...array of event objects... ] }
```

### Analytics Endpoints

| Endpoint                      | Description                                                        | Query Parameters                                       |
| ----------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------ |
| `GET /analytics/usage`        | Returns total event count for a feature within a time range        | `feature_name`, `start`, `end`                         |
| `GET /analytics/unique-users` | Returns number of distinct users for a feature within a time range | `feature_name`, `start`, `end`                         |
| `GET /analytics/top-features` | Returns top N features by event count within a time range          | `n` (1–100), `start`, `end`                            |
| `GET /analytics/breakdown`    | Returns counts grouped by a metadata dimension                     | `dimension` (required), `feature_name`, `start`, `end` |

#### Example queries

```bash
# Top 5 features in the last 30 days
GET /analytics/top-features?n=5&start=2024-05-01T00:00:00

# Unique users of hotspot by plan
GET /analytics/breakdown?dimension=plan&feature_name=hotspot

# Usage filtered to a time window
GET /analytics/usage?start=2024-01-01T00:00:00&end=2024-03-31T23:59:59
```

---

## Assumptions & Design Decisions

| Decision                         | Rationale                                                                      |
| -------------------------------- | ------------------------------------------------------------------------------ |
| SQLite                           | Chosen for simplicity and easy local setup; not intended for production scale. |
| Metadata as JSON                 | Allows flexible schema without migrations; trade-off is limited indexing.      |
| Batch ingestion (all-or-nothing) | Keeps ingestion logic simple; avoids handling partial failures.                |
| Timestamps as UTC (no timezone)  | Normalized to UTC since SQLite does not support timezone-aware types.          |
| No authentication                | Left out to keep scope focused; required for production.                       |
| Exact counts                     | Uses precise aggregations; approximations would be used at scale.              |

---

## Known Limitations

I kept the implementation simple and focused on correctness and clarity, so there are a few intentional limitations:

- I’m using SQLite, which is easy to set up but won’t handle high write throughput or large-scale analytics workloads
- Metadata is stored as JSON, which gives flexibility but isn’t indexed, so breakdown queries are not very efficient at scale
- I did not implement event deduplication, so duplicate events would be counted multiple times
- All analytics are computed at query time instead of using pre-aggregated data
- There is no authentication or rate limiting in this version
- Queries are not restricted by time window, which could lead to expensive operations on large datasets

These were conscious trade-offs to keep the implementation complete within the time constraints.

## Production Evolution (T-Mobile Scale)

This assignment version is a polished MVP. At T-Mobile scale (~120M subscribers, potentially billions of events/month), the architecture would evolve significantly:

### Ingestion Layer

- Decouple ingestion from storage: POST /events publishes to Kafka/Kinesis; consumers write to storage asynchronously
- Rate limiting & backpressure: per-user and per-IP rate limits at the API gateway
- Schema registry: enforce event schema evolution with Avro/Protobuf
- Idempotency: deduplicate events by client-generated event ID

### Traffic Assumptions

- At large scale, even a few events per user per day quickly turns into hundreds of millions of events. Because of that, doing synchronous writes and running heavy aggregations directly on the same store won’t scale well.

- From a system behavior perspective:
  - Ingestion is write-heavy (continuous event flow)
  - Analytics is read-heavy and compute-heavy (aggregations, distinct counts, breakdowns)

Because of this, I would separate ingestion and analytics workloads instead of running both on the same system. This avoids read queries impacting ingestion performance.

### Storage Layer

- Replace SQLite with a more appropriate datastore depending on scale:
  - PostgreSQL for moderate scale where transactional consistency and indexing matters
  - ClickHouse, BigQuery, or Redshift for high-volume analytics (optimized for large scans and aggregations)

At larger scale, I would also:

- Separate write and read workloads (write-optimized ingestion store vs read-optimized analytics store)
- Use batching or streaming (Kafka/Kinesis) to avoid overwhelming the database with writes
- Introduce partitioning (by time) to keep queries efficient

### Analytics Layer

- Pre-aggregated materialized views for common queries (hourly/daily rollups)
- Approximate distinct counts via HyperLogLog for unique-user queries at scale
- Query caching (Redis) for repeated analytics queries

### Reliability & Operations

- Authentication & authorization: OAuth2 / API keys at the API layer before allowing access to ingestion or analytics endpoints
- Observability: structured logging (JSON), distributed tracing (OpenTelemetry), metrics (Prometheus)
- CI/CD: automated test + lint pipeline, canary deployments
- SLA: P99 ingestion < 50ms, analytics queries < 2s for 90-day windows

---

## Project Structure

```
feature-analytics/
├── app/
│   ├── main.py              # FastAPI app entry point
│   ├── db/
│   │   └── database.py      # SQLAlchemy engine, session, Base
│   ├── models/
│   │   └── event.py         # ORM model
│   ├── schemas/
│   │   └── event.py         # Pydantic request/response models
│   └── routers/
│       ├── events.py        # POST /events, POST /events/batch
│       └── analytics.py     # GET /analytics/*
├── scripts/
│   └── seed.py              # Seeds 5,000 realistic events
├── tests/
│   └── test_api.py          # PyTest integration tests
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```
