# TREE GUARD — FastAPI Backend

Standalone Python 3.11+ FastAPI + SQLAlchemy 2.0 + GeoAlchemy2 + PostgreSQL/PostGIS backend for TREE GUARD (Kanniyakumari Hackathon KKH-42).

## Prerequisites
- Python 3.11+
- PostgreSQL 15+ with PostGIS 3.3+ extension enabled

## Setup & Run Commands

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your PostgreSQL/PostGIS DATABASE_URL and JWT_SECRET

# Run database migrations
alembic upgrade head

# Seed roles, Kanniyakumari jurisdictions, workflow rules, and DEMO data
python -m app.database.seed

# Start FastAPI server
PYTHONPATH=.. uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

## API Documentation
- Swagger UI: `http://localhost:8001/api/docs`
- ReDoc: `http://localhost:8001/api/redoc`

## Run Tests
```bash
PYTHONPATH=.. pytest -v
```
