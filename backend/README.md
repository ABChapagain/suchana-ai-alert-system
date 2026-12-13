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

Reference: [official async PyMongo connection guide](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/connect/mongoclient/).
