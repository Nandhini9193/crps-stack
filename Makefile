.PHONY: schema load features train score pipeline api web

schema:   ; psql "$$PGURL" -f api/db/01_schema.sql
load:     ; cd ml && python load_orders.py data/crps_orders.csv
features: ; cd ml && python build_features.py
train:    ; cd ml && python train.py
score:    ; cd ml && python score.py
pipeline: load features train score
api:      ; cd api && uvicorn main:app --reload --port 8000
web:      ; cd web && npm run dev
