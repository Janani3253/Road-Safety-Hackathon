# LifeLink AI Backend

## Setup

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Update `.env` with the PostgreSQL URL, JWT secret, and allowed CORS origins.

Create the PostgreSQL database and role, then run:

```powershell
alembic upgrade head
uvicorn app.main:app --reload
```

Swagger documentation is available at `http://127.0.0.1:8000/docs`.

Run controlled tests with:

```powershell
pytest
```

Logout is stateless: the client removes the JWT. The server does not revoke previously issued tokens.
