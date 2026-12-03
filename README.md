# Mini Event Feed API

A FastAPI service that serves the member-space activity waterfall: one endpoint,
three tabs, an optional event-type filter and keyset (cursor) pagination. The
repository ships the API, Pydantic response models, 72 automated tests, an
Alembic migration, a
20-row fictional fixture, an OpenAPI fragment and the PostgreSQL DDL.

## Endpoint

`GET /api/mini/events`

| Query parameter | Required | Default | Notes |
| --- | --- | --- | --- |
| `tab` | yes | - | One of `open`, `upcoming`, `recap` |
| `types` | no | empty | Comma separated subset of `salon,roadshow,visit,training,networking`; empty means all |
| `page_size` | no | 10 | Clamped to 20; values above the cap return 20 items |
| `cursor` | no | - | Opaque value copied from `next_cursor` |

Optional headers: `X-Site-Id` selects the site (defaults to the configured
site), `X-Mini-Subject`, `X-Mini-Verified` and `X-Mini-Membership` describe the
viewer. Unknown tabs, unknown types, malformed cursors and cursors issued for a
different tab return HTTP 422 with a `detail` array whose entries carry a
`loc` such as `query.types`.

## Trust boundary

The headers above stand in for the separate identity order, and they are
ignored unless the deployment explicitly trusts an upstream gateway:
`MINI_EVENTS_TRUST_IDENTITY_HEADERS=1`. With the default, every request is
anonymous and stays on the configured default site, so a client cannot promote
itself to a member or read another site by sending headers. The gateway is
expected to verify and overwrite those headers; `app/iam.py` is the single
module to replace when the real identity service arrives.

`cover_url` is also validated on the way out by `safe_cover_url` in
`app/views.py`: only site-relative paths that start with one slash and https
URLs whose host appears in `MINI_EVENTS_MEDIA_HOSTS` (comma separated) are
returned. Anything else, including protocol-relative URLs and non-https
schemes, is replaced by an empty string, so stored javascript or tracking URLs
cannot reach the client. Both behaviours are covered by tests.

## Tab membership and ordering

All comparisons use a single server clock value per request.

| Tab | Membership | Sort key |
| --- | --- | --- |
| `open` | signup already started, signup not yet closed, activity not yet started | signup close ascending |
| `upcoming` | activity not finished and not in its signup window, including signup not opened yet and signup already closed | start ascending |
| `recap` | activity finished and `recap_status` is `published` | end descending |

Only activities of the requested site that are `published` and not soft deleted
are visible. The three tabs are mutually exclusive and together cover every
published, non-deleted activity except those whose recap is still pending.

## Response item

`id`, `title`, `cover_url`, `cover_w`, `cover_h`, `start_at`, `end_at`,
`venue_name`, `event_type`, `access_level`, `remaining`, `waitlist_count`,
`badge`, `locked`.

`start_at` and `end_at` are ISO 8601 strings in UTC with a trailing `Z`.
`remaining` is `max(capacity - confirmed_count, 0)` and is omitted for `recap`
items. `badge` is `ongoing`, `almost_full` (remaining at most 5), `new`
(published within 72 hours) or `null`, in that priority order. `locked` is true
when the viewer cannot unlock the activity: public activities are always
unlocked, member-only activities need a verified member, closed-door activities
stay locked.

The response body is `{"items": [...], "next_cursor": string | null}`.
`next_cursor` is null exactly on the last page. The response model forbids extra
fields, and organizer name, phone, email and WeChat are never serialized.

## Cursor

The cursor is base64url of a compact JSON document holding the sort key in
microseconds since the epoch, the row id, the tab name and a version number.
Nothing else is exposed. A cursor is bound to its tab and is rejected when the
sort key is out of range or the id is not a UUID. Clients must treat the value
as opaque.

## Fixture

`fixtures/events.json` holds 20 entirely fictional activities evaluated at
`2026-11-20T10:00:00Z`. Two sites are present, one soft-deleted row, one draft
row, one pending recap and one published recap for another site. The expected
membership is `open` six items, `upcoming` seven items and `recap` four items;
the boundary rows sit one second before and one second after the signup
deadline and exactly on the activity end instant. All times, names, venues and
contact values are invented; contact columns exist only to prove they never
leave the service.

## Run the checks

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m pytest -q
```

Expect 72 passing tests in roughly five seconds: 14 tab and boundary tests,
18 pagination tests, 7 filter tests, 7 privacy tests, 16 contract and schema
tests, 2 migration tests and 8 self-check tests. The suite uses an in-memory
SQLite database by default; tests create and drop their own tables, so no
external service is required.

Seed a database and start the application:

```
python scripts/seed_fixture.py --reset
python -m uvicorn app.main:app --port 8000
```

Set `MINI_EVENTS_DATABASE_URL` to point at PostgreSQL 16 or any SQLAlchemy
supported database; the DDL in `docs/schema.sql` is compiled for PostgreSQL.
The schema is also produced by Alembic: `python -m alembic upgrade head`
applies `migrations/versions/1b49d6e858bc_create_events.py`, and
`python -m alembic downgrade base` reverts it. `tests/test_migrations.py`
asserts that the upgraded column set equals the SQLAlchemy metadata and that
the downgrade removes the table.

## Evidence and reference files

| File | Content |
| --- | --- |
| `docs/checks/pytest.log` | Full suite and per-file runs, 72 passed |
| `docs/checks/ac-evidence.log` | Acceptance checks with method, expectation, measurement and evidence file |
| `docs/checks/api-probe.log` | Raw request and response probes behind the measurements |
| `docs/checks/negative-control.log` | Injected defects that must turn the suite red |
| `docs/checks/security-scan.log` | Secret, absolute-path and banned-token scan over tracked files |
| `docs/checks/clean-run.log` | Fresh clone plus fresh virtual environment rerun, 72 passed |
| `docs/openapi-events.json` | OpenAPI 3.1 fragment for the endpoint |
| `docs/schema.sql` | PostgreSQL 16 DDL for the activity table |
| `fixtures/events.json` | 20 fictional activities with fixed evaluation time |

Regenerate the derived files with `python scripts/export_openapi.py`,
`python scripts/dump_schema.py`, `python scripts/ac_evidence.py`,
`python scripts/negative_control.py` and `python scripts/security_scan.py`.
`python scripts/sanitize_log.py docs/checks/pytest.log` strips machine specific
path prefixes before logs are published.
