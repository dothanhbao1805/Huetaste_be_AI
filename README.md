# HueTaste Backend

REST API for **HueTaste**, a context-aware food recommendation system for Hue City, Vietnam (graduation project). It serves an Android app for users and a React web app for administrators.

## Features

- **Authentication:** register, login, Google sign-in, JWT access and refresh tokens, password reset with an emailed 6-digit code, `user` and `admin` roles.
- **Recommendations** (`POST /api/v1/goi-y`): ranks dishes and restaurants by time of day, weather, Vietnamese lunar calendar, location, budget, diet and preferences, and explains each suggestion. Weighted content-based scoring with context rules.
- **Dish recognition** from photos (Gemini vision).
- **Chatbot** that looks up dishes and restaurants in the database through Gemini function calling.
- **Data pipeline:** collects dishes and restaurants with Groq/Gemini, verifies them against Wikipedia and Google Maps results (Serper), prevents duplicates and runs on a schedule.
- **User features:** search, favorites, ratings, daily meal needs, image upload, notifications and reports.
- **Admin:** user management, dish categories, report handling, statistics and manual data collection.

## Tech stack

Python 3.13, FastAPI, SQLAlchemy 2.0, Alembic, MySQL 8, Pydantic, PyJWT, bcrypt, APScheduler, HTTPX, pytest.

## Testing

The test suite covers authentication, recommendations, reports, data collection, image scan, chatbot, uploads and other API features.

```powershell
.venv\Scripts\python -m pytest
```

- API tests use FastAPI `TestClient`.
- Each test that needs a database gets a fresh in-memory SQLite database, so MySQL is not required.
- External services (LLMs, image download, email) are replaced with `monkeypatch`.
- Limitation: SQLite does not catch MySQL-specific problems. Run migrations against MySQL after changing the schema.

## Getting started

Requirements: Python 3.13 and MySQL 8. Commands are for Windows PowerShell.

1. Create a virtual environment and install dependencies.

   ```powershell
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   ```

2. Create the database.

   ```sql
   CREATE DATABASE huetaste CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```

3. Copy the example configuration, then set `DATABASE_URL` and a long random `SECRET_KEY` in `.env`.

   ```powershell
   Copy-Item .env.example .env
   ```

4. Create the tables and the first admin account (replace the email and password).

   ```powershell
   .venv\Scripts\python -m alembic upgrade head
   .venv\Scripts\python -m scripts.create_admin --email <email> --password <password> --name "Admin"
   ```

5. Start the server.

   ```powershell
   .venv\Scripts\python -m uvicorn app.main:app --reload
   ```

Interactive API docs: <http://localhost:8000/docs>

### Optional services

| Setting in `.env` | Used for |
|---|---|
| `GROQ_API_KEY`, `GEMINI_API_KEY` | Data pipeline |
| `GEMINI_API_KEY` | Dish recognition, chatbot and nutrition estimates |
| `CHAT_LANGGRAPH_BAT=true` | Run each chatbot turn with LangGraph. Defaults to `false` |
| `SERPER_API_KEY` | Restaurant and image search |
| `GOOGLE_CLIENT_ID` | Google sign-in |
| `SMTP_*` | Sending email (without `SMTP_HOST`, emails are printed to the console) |

Weather data comes from [Open-Meteo](https://open-meteo.com/) and needs no key.

### Data collection

These commands call external APIs and use their quota.

```powershell
.venv\Scripts\python -m scripts.thu_thap_du_lieu --mon-an --so-mon 20
.venv\Scripts\python -m scripts.thu_thap_du_lieu --dia-diem
```

`python -m scripts.worker` runs the same pipeline on the schedule set in `.env`.
Each scheduled dish collection, restaurant collection and nutrition run has a 10-minute limit. Committed results are kept when the run reaches its deadline.

To start a dedicated worker that runs its job immediately and then follows its regular schedule:

```powershell
.venv\Scripts\python -m scripts.worker --chi-dich
.venv\Scripts\python -m scripts.worker --chi-dinh-duong
```

The translation worker repeats every 15 minutes. The nutrition worker follows `LICH_DINH_DUONG`. Both use `GEMINI_API_KEY`. An empty nutrition schedule runs one batch and exits in dedicated mode.

The worker estimates nutrition per 100 g for active dishes using their stored ingredients and labels those values as AI estimates. The default schedule is 04:00 Vietnam time (`LICH_DINH_DUONG`), with at most 20 dishes per run (`DINH_DUONG_SO_MON`) and five per Gemini request. Set `LICH_DINH_DUONG=` to disable scheduling. After applying migration `0014`, run a batch on demand with:

```powershell
.venv\Scripts\python -m scripts.bo_sung_dinh_duong --so-mon 20
```

Each batch skips dishes that have sourced data or an existing estimate for the same ingredients. An unsuccessful estimate is eligible again after seven days for the same ingredients. A Gemini provider error stops the current batch and leaves the unprocessed dishes eligible for the next run.

## Project structure

```
app/
  api/            routes and dependencies
  core/           configuration, security, errors, constants
  db/             database session
  models/         SQLAlchemy models
  schemas/        Pydantic request and response models
  repositories/   database queries
  services/       business logic and external services
alembic/          database migrations
scripts/          admin creation, data collection, worker
tests/            pytest suite
claude/           architecture notes and coding rules (Vietnamese)
```

Request flow: `endpoint -> service -> repository -> model`.

This project was developed with AI assistance. The rules shared with the AI tools are in [`CLAUDE.md`](CLAUDE.md) and [`claude/`](claude/README.md).
