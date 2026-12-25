# QUARANTINE

`InMemoryRepository` is allowed only when `NIVARAN_ALLOW_INMEMORY=1` (offline
tests/demo). Production must set `NIVARAN_DB_PERSIST=1` and fail closed if
Postgres is unavailable.
