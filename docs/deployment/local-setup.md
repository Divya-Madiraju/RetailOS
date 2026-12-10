# Local Development Setup

## Prerequisites

- Python 3.11+
- Node.js 20+
- Docker & Docker Compose (for PostgreSQL, Redis, and MongoDB)

## Option A: Full Docker Stack

```bash
cp .env.example .env
docker compose up -d --build
```

## Option B: Local Python + Vite Development

```bash
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt

cd backend
pytest -q
uvicorn app.main:app --reload
```

For the frontend:

```bash
cd frontend
npm install
npm run dev
```
