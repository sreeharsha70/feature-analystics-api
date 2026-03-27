# LLM Interactions Log

This document is how I used Claude (Anthropic) while building this project. It covers the prompts I gave, how Claude responded, what broke, and what I had to figure out myself.

---

## How I approached using AI on this

My mindset going in was simple. I used Claude to speed up the parts I already know well, so I could spend more time on the parts that actually need thinking. I mainly used it for boilerplate, setting up endpoints, writing basic queries, and structuring tests. Things that are repetitive but not where the real value is.
I didn’t use it for architecture decisions or anything I didn’t fully understand. Every piece of code it generated, I read through before using it. If I couldn’t explain what it was doing or why it worked, I didn’t include it. The goal was to stay in control of the design and logic, and just use the tool to move faster where it made sense.

---

## Setting up the project structure

I started by thinking through the scope myself before even asking Claude. From my understanding, this is not just about building a working API. It’s more about showing how I think about designing something that could go to production, even if the implementation is simple.

Then I used Claude to sanity check my approach and move faster on setup.

> "I have a 24-hour take-home to build a FastAPI analytics service. It needs to ingest feature usage events and expose analytics endpoints for total usage, unique users, top features, and metadata breakdowns. What stack should I use and what should I prioritize?"

Claude suggested FastAPI, SQLAlchemy, SQLite, and Pydantic v2, which matched what I was already thinking, so I went with that. One useful point it made was that the README and trade-off explanations matter just as much as the code. That helped me focus more on documenting decisions instead of trying to overbuild features.

There was one suggestion I didn’t agree with. It proposed creating separate normalized tables for metadata instead of storing it as JSON. For this assignment, that felt like overkill. The metadata is dynamic, and I only need it for simple breakdown queries. Using a JSON column is much faster to implement and flexible enough, and I can clearly explain the trade-off. So I decided to keep metadata as JSON and moved forward with that approach.

## Building the ORM model

I asked Claude to generate a basic SQLAlchemy model for the event:

> "Write a SQLAlchemy ORM model for a feature usage event. Fields: id (uuid), feature_name, user_id, timestamp, and a flexible metadata dict. Add indexes on feature_name, user_id, and timestamp."

It gave me a clean starting point, but while reviewing it, I noticed an issue.

It used metadata as a field name in the model. In SQLAlchemy, metadata is already used internally by the `Base` class. So even though the code might look fine at first, it can cause subtle issues later. I fixed it by renaming the Python attribute to `metadata_`, and keeping the actual column name as `metadata` in the database:

So something like:

`Python side → metadata_`
`DB column → "metadata"`

That’s the standard way to handle reserved names in SQLAlchemy. This was a good example of why I didn’t just copy-paste generated code. I made sure to read through everything and adjust anything that didn’t look right.

---

## Writing the analytics endpoints

I gave Claude one prompt to generate all four analytics endpoints:

> "Write four FastAPI GET endpoints: total event count per feature, distinct user count per feature, top N features by event count, and a breakdown grouped by a metadata key. All should accept optional feature_name, start, and end query params for filtering."

The overall structure it generated was solid. It used `func.count`, `func.count(distinct(...))`, and also tried to handle the metadata breakdown using JSON functions.

But when I reviewed the breakdown query, I noticed an issue. It used `json_extract` as a raw string instead of going through SQLAlchemy’s `func`. That means it bypasses the ORM layer and doesn’t handle things like parameter binding properly, which can lead to problems.

So I fixed that part by rewriting it to use SQLAlchemy expressions:

`func.json_extract(FeatureEvent.metadata_, f"$.{dimension}").label("dimension_value")`

This way, it stays inside SQLAlchemy’s query system and works correctly with `group_by` and other clauses.

## Again, this was one of those cases where the generated code was close, but needed a small correction to be safe and consistent.

## Hitting the timezone error

When I started testing time window filtering, I ran into this error:

`TypeError: can't compare offset-naive and offset-aware datetimes`

I asked Claude what was going on:

> "My analytics endpoints are throwing a timezone comparison error when I pass start and end params. Why and how do I fix it?"

The explanation made sense. SQLite doesn’t really store timezone info - it just stores datetimes as plain values. But when FastAPI/Pydantic parses something like `2024-01-01T00:00:00Z`, it creates a timezone-aware datetime. So now I’m comparing timezone-aware values from the API with timezone-naive values from the database, which causes the error.

Claude suggested stripping the timezone before saving to the database. That’s correct, but I realized that’s only half the fix.

Even if I store everything as naive, the query params `(start, end)` are still coming in as timezone-aware. So the comparison would still fail unless I normalize those too.

So I fixed it in two places:

when ingesting events, I strip timezone before storing
when applying filters in queries, I also strip timezone from `start` and `end`

I used `.replace(tzinfo=None)` for both.

I also documented this clearly in the README. The API accepts ISO 8601 timestamps with or without timezone, but internally everything is normalized to UTC and stored as naive datetimes so comparisons stay consistent.

This was a good example where the initial suggestion was directionally right, but I had to think through the full flow to make sure it actually fixed the problem end to end.

---

## The test suite broke completely

I asked Claude to generate the pytest integration tests:

> "Write pytest integration tests for all the endpoints. Use an in-memory SQLite database and override the get_db dependency so tests don't touch the real database."

The structure it gave was actually pretty good. It covered happy paths, validation errors, and basic flows. But when I ran the tests, almost everything failed with:

`sqlite3.OperationalError: no such table: feature_events`

Interestingly, simple tests like health checks and 422 validation passed. But anything that actually touched the database failed.

I dug into it, and the issue turned out to be how SQLite in-memory databases work. They’re scoped to a single connection. FastAPI runs request handlers in a separate thread, so even though the test setup created the tables, the API code was running in a different thread with a completely separate in-memory database. From that thread’s perspective, the tables didn’t exist at all.

Claude didn’t catch this, which is fair - it’s one of those things you usually learn the hard way.

The fix was to switch to a file-based SQLite database for tests:

`sqlite:///./test_analytics.db`

Since it’s a real file, it’s shared across threads, so both the test setup and the API handlers see the same database. I still kept the tests isolated by creating the schema before each test and cleaning it up after. So I get the same isolation as in memory, but without the threading issue. This was a good reminder that sometimes the problem isn’t in the code itself, but in how the environment behaves under the hood.
This is one of those issues you only catch by running the system. The code looked correct, but the failure came from how SQLite behaves with threading, not from the logic itself.

## Seed data

I asked Claude to generate a seed script:

> "Write a script that seeds 5,000 realistic feature usage events. Use T-Mobile feature names and plan tiers, spread timestamps across 90 days, and generate events from a pool of about 500 users so there are realistic repeat-usage patterns."

The output was pretty solid. The feature names looked realistic, and the plan tiers made sense. I especially liked the idea of using a pool of 500 users to generate 5,000 events. That creates repeat usage patterns, so things like unique-user counts and top features actually look meaningful instead of random.
I made a couple of additions on top of that.
First, I added more metadata fields like `region` and `app_version`. Since the breakdown endpoint works on any metadata key, having richer seed data makes it easier to demonstrate different types of queries without changing anything in the code.
Second, I changed how inserts are done. Instead of inserting everything in one go, I batched it in chunks of 500. It’s a small change, but it avoids potential locking issues with SQLite and is closer to how I’d handle larger inserts in practice.
Overall, the seed data ended up being useful not just for testing, but also for showing how flexible the analytics endpoints are.

## What I learned about using AI on a project like this

The issues Claude missed all point to the same thing. They’re not syntax problems - they’re runtime problems.

Things like SQLAlchemy reserving `metadata`, FastAPI using a threadpool, or SQLite in-memory being tied to a single connection. These are not obvious from just reading code. You only catch them when you actually run the system and understand how things behave underneath.

Claude can generate code that looks correct, but it doesn’t really know how your app is running. It doesn’t see the environment, the threading model, or how different pieces interact at runtime.

So the way I approached it was to treat everything it generated as a first draft. Not something to trust blindly.

My role was to run the code, read the errors, and understand what’s actually happening. Not just fix things until tests pass, but understand the root cause well enough that I could explain it.

That’s how I caught and fixed things like:

the `metadata` naming issue in SQLAlchemy
the SQLite threading problem in tests
the timezone mismatch on both write and query paths

Claude definitely helped speed things up and saved a few hours on setup and repetitive work. But the important parts debugging, fixing edge cases, and making design decisions came from actually running the system and thinking through the behavior. Treating AI output as a first draft, not a final answer, made the difference.

## Where AI helped vs where I had to think

AI helped mostly with speed:

generating boilerplate (models, routes, tests)
structuring endpoints and queries
giving a starting point for test cases

But the parts that mattered required manual reasoning:

debugging runtime issues (SQLite threading, timezone mismatch)
catching ORM edge cases (`metadata` conflict)
validating query correctness and safety
deciding data modeling (JSON vs normalized tables)

In general, I treated AI as a coding assistant, not a source of truth. Anything involving runtime behavior or system design needed to be verified and understood before I used it.

## Summary table

| Area                    | Claude helped with     | What I did myself                                     |
| ----------------------- | ---------------------- | ----------------------------------------------------- |
| Stack and project setup | Good starting point    | Chose final approach and rejected normalized metadata |
| ORM model               | Generated base model   | Fixed `metadata` naming conflict                      |
| Analytics endpoints     | Gave correct structure | Fixed `json_extract` to use SQLAlchemy properly       |
| Timezone issue          | Explained root cause   | Fixed both write and query paths                      |
| Test suite              | Good test structure    | Diagnosed SQLite threading issue and fixed it         |
| Seed script             | Solid base             | Added more metadata and batched inserts               |
| README                  | Initial structure      | Rewrote with real trade-offs and production thinking  |
