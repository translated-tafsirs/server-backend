# Server Backend

A modular Django backend for Quranic content, Tafsir, multilingual translation and AI-powered services.

## Technology stack

- Python 3.12
- Django 5.2 LTS
- Django Ninja
- PostgreSQL
- Psycopg 3
- Pydantic

## Local development

Clone the repository and switch to the appropriate development branch.

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Install PostgreSQL and create a dedicated project database and database user.

Copy `.env.example` to `.env` and configure the database credentials, secret key and allowed hosts.

Apply database migrations:

```powershell
python manage.py migrate
python manage.py createsuperuser
```

Import the Quran and Tafsir datasets using the instructions in `INGESTION.md`.

Start the development server:

```powershell
python manage.py runserver
```

## Local endpoints

| Endpoint | Description |
|---|---|
| `/admin/` | Administration |
| `/api/v1/docs` | Interactive API documentation |
| `/api/v1/openapi.json` | OpenAPI schema |
| `/api/v1/health` | Application health |
| `/api/v1/ready` | Database readiness |
| `/api/v1/quran/surahs` | Quran chapters |
| `/api/v1/quran/ayah/1/1` | Individual verse |
| `/api/v1/tafsir/sources` | Tafsir catalogue |
| `/api/v1/tafsir/ayah/1/1` | Tafsir by verse |

## Architecture

- `config/`: Central configuration and API routing.
- `apps/accounts/`: User authentication and permissions.
- `apps/quran/`: Quran models, retrieval and ingestion.
- `apps/tafsir/`: Tafsir models and retrieval.
- `qul_tafsir.py`: Reusable QUL parser.
- `data/`: Local source datasets, excluded from Git.

Each Django application owns its models, API schemas, routers, administration configuration and business logic.

PostgreSQL is the primary persistent data store. Original source datasets are retained separately for reproducibility.

## Testing

```powershell
python manage.py check
python manage.py test
```

Automated database tests use an isolated temporary PostgreSQL database. The local development database user requires permission to create test databases.

## Contribution guidelines

- Develop new functionality on separate branches.
- Keep API schemas separate from database models.
- Keep business logic outside HTTP endpoints.
- Commit database migrations with model changes.
- Include automated tests for new functionality.
- Never commit credentials or private environment files.
- Preserve original Quran and Tafsir source content.

## Deployment

The current configuration is intended for local development. Production deployment requires secure settings, a production application server, HTTPS, backups and appropriate access controls.
