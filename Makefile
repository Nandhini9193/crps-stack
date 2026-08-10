.PHONY: clean-data load features train score pipeline api web

# The ML scripts use repo-root-relative paths (data_pipeline/cleaned,
# ml/artifacts), so they run from the repo root with ml/ on the path - not from
# inside ml/. DATABASE_URL comes from .env; ml/db.py falls back to localhost.
PY := PYTHONPATH=ml python

clean-data: ; $(PY) data_pipeline/clean_data.py
load:       ; $(PY) ml/load_to_postgres.py
features:   ; $(PY) ml/build_features.py
train:      ; $(PY) ml/train.py
score:      ; $(PY) ml/score_bridge.py
pipeline:   load features train score

schema:     ; psql "$$PGURL" -f api/db/01_schema.sql
api:        ; cd api && uvicorn main:app --reload --port 8000
web:        ; cd web && npm run dev
