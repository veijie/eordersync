# Web Console

This project now includes a small web console with a separated backend and frontend.

## Backend

- Location: `backend/app.py`
- Framework: FastAPI
- Auth: MSSQL `loginuser` + `employee` query

Install dependencies:

```
pip install -r requirements.txt
```

Run API:

```
uvicorn backend.app:app --host 0.0.0.0 --port 8000
```

Create a `.env` (see `backend/.env.example`) for MSSQL/MySQL connection info.
If your MSSQL login table columns differ, set `LOGIN_SQL` in `.env`.

## Frontend

- Location: `frontend/`
- Framework: React + Vite

Install dependencies:

```
npm install
```

Run UI:

```
npm run dev
```

If backend runs on a different host/port, set:

```
VITE_API_BASE=http://localhost:8000
```
