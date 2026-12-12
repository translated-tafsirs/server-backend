# Translated Tafsirs: server backend

The Django backend for **Translated Tafsirs**. It serves the Quran text and classical Tafsir (Quranic commentary), AI-translated Tafsir passages, and the human review workflow in which volunteer reviewers and maintainers verify those translations.

- **Stack:** Python 3.12+, Django 5.2 LTS, Django Ninja, PostgreSQL (Psycopg 3) and Pydantic
- **Sign-in:** Quran ID (OAuth 2.0 / OpenID Connect via Authlib), stored in a Django session cookie
- **API:** JSON under `/api/v1/`, with interactive docs at `/api/v1/docs`

---

## Contents

1. [Quick start](#quick-start)
2. [Configuration](#configuration)
3. [Loading data](#loading-data)
4. [API overview](#api-overview)
5. [Authentication and roles](#authentication-and-roles)
6. [Project layout](#project-layout)
7. [Testing](#testing)
8. [Known gaps](#known-gaps)
9. [Contributing](#contributing)
10. [Deployment](#deployment)

---

## Quick start

### 1. Prerequisites

- Python 3.12 or newer
- PostgreSQL 14 or newer

### 2. Install

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

### 3. Create the database

Create a database user and database that match your `.env`. The user needs `CREATEDB` so that the tests can create a temporary test database:

```sql
CREATE USER tafsir WITH PASSWORD 'change-me' CREATEDB;
CREATE DATABASE tafsir OWNER tafsir;
```

Then edit `.env`: set `SECRET_KEY` and the `DB_*` values (see [Configuration](#configuration)).

### 4. Migrate, load data and run

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py import_qul --quran imlaei-script-ayah-by-ayah.json \
  --tafsir tafsirs/tafsir-ibn-kathir.json --source ibn-kathir \
  --name "Tafsir Ibn Kathir" --author "Ibn Kathir"
python manage.py runserver
```

Open <http://localhost:8000/api/v1/docs> to explore the API, or <http://localhost:8000/admin/> for the admin site.

---

## Configuration

Settings are read from environment variables, loaded from `.env` at the repository root. `.env.example` lists them all.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `SECRET_KEY` | yes | none | Django secret key. Use a long random value |
| `DEBUG` | no | `false` | `true` only for local development. When `false`, cookies are HTTPS-only |
| `DB_NAME` | yes | none | PostgreSQL database name |
| `DB_USER` | yes | none | PostgreSQL user |
| `DB_PASSWORD` | yes | none | PostgreSQL password |
| `DB_HOST` | yes | none | PostgreSQL host |
| `DB_PORT` | yes | none | PostgreSQL port, usually `5432` |
| `QURAN_ID_CLIENT_ID` | for sign-in | empty | Quran ID OAuth client ID |
| `QURAN_ID_CLIENT_SECRET` | for sign-in | empty | Quran ID OAuth client secret |
| `QURAN_ID_ISSUER` | no | `https://prelive-oauth2.quran.foundation` | OpenID Connect issuer |
| `QURAN_ID_REDIRECT_URI` | no | `http://localhost:8000/auth/quran/callback/` | Must match the URL registered with Quran ID |

`ALLOWED_HOSTS` is currently fixed to `localhost` and `127.0.0.1` in `config/settings.py`.

Without Quran ID credentials the server still runs: public endpoints work, and `/auth/quran/login/` returns `503`.

---

## Loading data

Quran and Tafsir data come from [QUL](https://qul.tarteel.ai/) JSON exports. The Quran file is `imlaei-script-ayah-by-ayah.json`, and there are 8 Tafsir sources in `tafsirs/`. Import one source at a time:

```bash
# Validate without writing anything
python manage.py import_qul --quran imlaei-script-ayah-by-ayah.json \
  --tafsir tafsirs/tafsir-al-baghawi.json --source al-baghawi \
  --name "Tafsir Al-Baghawi" --author "Al-Baghawi" --dry-run

# Then run again without --dry-run
```

Imports are idempotent: re-running one creates no duplicates. See **[INGESTION.md](INGESTION.md)** for every option, the full list of source files and notes on the data.

---

## API overview

All API paths are under `/api/v1/`. The full schema is at `/api/v1/openapi.json`, and a snapshot is committed as `openapi.json`.

### System

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/health` | none | Application is up |
| GET | `/ready` | none | Database is reachable (`503` if not) |

### Quran

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/quran/surahs` | none | All 114 surahs |
| GET | `/quran/surahs/{number}` | none | One surah |
| GET | `/quran/surahs/{number}/ayahs` | none | Ayahs of a surah (Arabic text) |
| GET | `/quran/ayah/{surah}/{ayah}` | none | One ayah |

### Tafsir

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/tafsir/sources` | none | Tafsir catalogue |
| GET | `/tafsir/sources/{slug}` | none | One source |
| GET | `/tafsir/ayah/{surah}/{ayah}?source=` | none | Tafsir entry covering an ayah |
| GET | `/tafsir/entries/{entry_id}` | none | One Tafsir entry |

### Public translations

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/translations/by-entry/{entry_id}?language=` | none | Published translations of a Tafsir entry, with verification status |
| GET | `/translations/{translation_id}` | none | One published translation |

### Accounts

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/accounts/me` | session | Current user, role and reviewer languages |
| GET | `/accounts/csrf` | session | Sets the CSRF cookie for `POST` requests |
| POST | `/accounts/reviewer/apply` | session | Apply to become a reviewer for given languages |
| POST | `/accounts/logout` | session | Sign out |

### Reviews

All require a signed-in reviewer or maintainer for the translation's language.

| Method | Path | Description |
|---|---|---|
| GET | `/reviews/pending?language=` | Review queue |
| GET | `/reviews/reports?language=&status=` | Reviewer reports |
| GET | `/reviews/translations/{id}` | Translation with its latest revision |
| GET | `/reviews/translations/{id}/history` | All revisions |
| GET | `/reviews/translations/{id}/compare?old_version=&new_version=` | Diff between two revisions |
| GET | `/reviews/translations/{id}/reports` | Reports on a translation |
| POST | `/reviews/translations/{id}/report` | Report an issue, propose new text or recommend verification |
| POST | `/reviews/translations/{id}/approve` | Approve a revision (maintainer) |
| POST | `/reviews/translations/{id}/reject` | Reject a revision (maintainer) |
| POST | `/reviews/translations/{id}/reports/{report_id}/resolve` | Resolve or dismiss a report (maintainer) |

### Browser routes (outside `/api/v1/`)

| Path | Description |
|---|---|
| `/admin/` | Django admin |
| `/auth/quran/login/` | Starts Quran ID sign-in |
| `/auth/quran/callback/` | Quran ID redirect target. Creates the session |

---

## Authentication and roles

1. **Sign-in.** The browser goes to `/auth/quran/login/` and is redirected to Quran ID. On return, `/auth/quran/callback/` creates or links a local user, matched by issuer and subject, never by email. It then starts a Django session.
2. **API calls.** Protected endpoints use that session cookie, so a frontend served from the same origin needs no extra setup.
3. **POST requests.** These need a CSRF token. Call `GET /accounts/csrf` first, then send the `csrftoken` cookie value in the `X-CSRFToken` header.

`/accounts/me` reports one of three roles:

| Role | Meaning |
|---|---|
| `user` | Signed in. Can read and apply to become a reviewer |
| `reviewer` | Approved reviewer for one or more languages. Can see the queue and file reports |
| `maintainer` | Reviewer with decision rights (`can_decide`) for a language. Can approve, reject and resolve |

Permissions are enforced per language on the server (`apps/reviews/permissions.py`). The frontend uses the role only to decide what to show.

---

## Project layout

```
config/                Settings, root URLs, API router, health and readiness
apps/
  accounts/            User model, Quran ID sign-in, reviewer profiles and languages
  quran/               Surah and Ayah models, QUL importer (import_qul command)
  tafsir/              Tafsir sources, entries and segments
  reviews/             Translations, revisions, decisions, reports, review workflow
                       and the public translations API
verification/          Framework-independent verification domain logic
                       (registry, verifier, tokenizer, storage, service)
qul_tafsir.py          Standalone QUL JSON parser, used by the importer
tafsirs/               QUL Tafsir source files
imlaei-script-ayah-by-ayah.json   QUL Quran source file
tests/                 Tests for the verification package
openapi.json           Snapshot of the API schema
```

Each Django app owns its models, API schemas (`schemas.py`), routers (`api.py`), admin, business logic (`services.py` / `workflow.py`) and tests.

The root scripts `main.py`, `demo_persistence.py`, `verification_demo.py` and `test_persistence_demo.py` are standalone demos of the verification package. They are not part of the web application.

---

## Testing

```bash
python manage.py check
python manage.py test
```

Tests run against a temporary PostgreSQL database that is created and destroyed automatically, so the database user needs `CREATEDB`. One test simulates a database outage, so a logged `OperationalError: Simulated database failure` traceback is expected.

---

## Known gaps

- **No frontend yet.** The UI exists as a separate static site (`translated-tafsirs/ui`) and is being wired to this API.
- **No ayah translations.** The Quran endpoints return Arabic text only.
- **Translation segments.** `import_qul` loads Quran and Tafsir text but does not create translation segments. The review and public translation endpoints stay empty until translations are registered.
- **Not production-ready.** `ALLOWED_HOSTS` is hard-coded, and HSTS and HTTPS redirect are not configured (see [Deployment](#deployment)).

---

## Contributing

- **Branches.** Develop each feature on its own branch.
- **Separation.**
  - Keep API schemas separate from database models.
  - Keep business logic out of HTTP endpoints.
- **Migrations.** Commit them together with the model changes.
- **Tests.** Add tests for new functionality, and make sure `python manage.py test` passes.
- **Secrets.** Never commit credentials or `.env` files.
- **Source content.** Never modify the original Quran and Tafsir source text.
- **Dependencies.** When you add one, pin it in `requirements.txt`.

---

## Deployment

The current configuration is for local development. Before deploying:

- **Settings.**
  - Make `ALLOWED_HOSTS` configurable.
  - Set `DEBUG=false` and a strong `SECRET_KEY`.
- **Server and HTTPS.**
  - Run behind a production WSGI/ASGI server, such as gunicorn or uvicorn, with HTTPS.
  - Configure `SECURE_HSTS_SECONDS` and `SECURE_SSL_REDIRECT`.
  - Check with `python manage.py check --deploy`.
- **Quran ID.** Register the production redirect URI with Quran ID and set the `QURAN_ID_*` variables.
- **Operations.** Set up database backups and restrict admin access.
