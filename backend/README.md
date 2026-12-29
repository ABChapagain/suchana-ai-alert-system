# Suchana backend

Python 3.12 / FastAPI / Pydantic / official PyMongo `AsyncMongoClient`. Authentication uses Argon2 password hashes and signed HS256 JWTs; detector routes use a separate constant-time API-key comparison.

From the repository root, create the environment using the [root setup](../README.md), then:

```sh
backend/.venv/bin/python scripts/setup_local.py
cd backend
.venv/bin/python -m scripts.create_admin
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

MongoDB must be running. Environment variables override `backend/.env`. Uploads resolve under `backend/uploads/detections` by default. Timestamps are written in UTC and PyMongo reads with `tz_aware=True`. The database stores paths, not image binary data.

Run tests from the repository root with `backend/.venv/bin/pytest backend/tests -q`. The session fixture launches a separate local `mongod`, creates random database names and drops only those databases. If `mongod` is unavailable, database tests explicitly skip; install it to run them. This is not a production database test switch.

See [API contract](../docs/api.md), [indexes and documents](../docs/database.md), and automatic Swagger at `/docs`. One FastAPI worker is required. For standalone MongoDB, cleanup compensates failed multi-collection writes; a replica-set transaction and shared pub/sub would be needed for stronger guarantees/multiple workers.

Phase 5 security & durability defaults: `ACCESS_TOKEN_EXPIRE_MINUTES=60` (existing issued tokens remain valid until their original `exp`), `MAX_SUBSCRIPTIONS_PER_USER=5`, `PUSH_MAX_CONCURRENCY=5`, `NOTIFICATION_TTL_SECONDS=900`, `LOGIN_RATE_LIMIT_ATTEMPTS=5` per `60s` (in-memory single-worker sliding window), and ASGI `UploadGuardMiddleware` (`MAX_UPLOAD_BYTES=5242880` + `MULTIPART_OVERHEAD_BYTES=262144`).

Reference: [official async PyMongo connection guide](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/connect/mongoclient/).
