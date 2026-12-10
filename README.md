<<<<<<< HEAD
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
=======
# Proposed Architecture
Django modular monolith + PostgreSQL + background workers for load balancing

**Suggestion**: The manual review triggers the translation layer improvement rather than a separate critiquer LLM. 

# Base functionality
- Register a new translation with a pending status (Connected to QA Layer code, importing verifier class)
- Allow a reviewer to approve or reject a translation
- Allow a reviewer to propose an amendment
- Preserve previous versions of the translation
- Retrieve a translation's current status and history

<img width="671" height="633" alt="image" src="https://github.com/user-attachments/assets/06404138-1f16-4bab-bc59-6999106ce954" />

# Table Structure

<img width="609" height="745" alt="image" src="https://github.com/user-attachments/assets/596eca75-68ed-4914-9cff-fe931ae566e7" />

- **models.py** - Defines the translations, revisions, reviews and statuses
- **verifier.py** - Implements the verification functionality
- **registry.py** - Storage of individual translation objects with its own revision history

# Example:
```
{
    ("tafsir-test:2:1:seg-001", "en"): english_translation,
    ("tafsir-test:2:1:seg-001", "zh-Hans"): chinese_translation,
    ("tafsir-test:2:1:seg-001", "es"): spanish_translation
}
```

# Initial use of the verifier per translation generated

```
from verification.verifier import Verifier

verifier = Verifier()

# Register a machine-generated translation
translation = verifier.register_translation(
    source_id="ayah:1:1",
    language="en",
    text="In the name of Allah, the Most Gracious, the Most Merciful.",
    author="translation_system"
)

# Check its verification status
verifier.get_status(translation.id)

# Approve the initial revision
verifier.approve(
    translation_id=translation.id,
    revision=1,
    reviewer="reviewer_001",
    comment="Translation accurately reflects the source."
)

# Propose an amendment
verifier.amend(
    translation_id=translation.id,
    base_revision=1,
    text="In the name of Allah, the Entirely Merciful, the Especially Merciful.",
    author="contributor_001",
    comment="Terminology adjustment."
)

# Retrieve revision history
verifier.get_history(translation.id)
```

# Multilingual architecture
<img width="642" height="535" alt="image" src="https://github.com/user-attachments/assets/6ad683d6-87f7-480e-b826-dbdcfd191134" />

We should be using **BCP 47** language tags which are widely used:
English - en
Simplified Chinese - zh-Hans
Japanese - ja

The QA report json format should be updated to include multilingual support:
```
{
    "segment_id": "tafsir-test:2:1:seg-001",
    "source_arabic": "القرآن كتاب هداية ورحمة",
    "language": "zh-Hans",
    "translation": "《古兰经》是一部引导与慈悯之书。"
}
```
# Django Implementation

When the DJango backend is integrated, the registry.py should be instead replaced by a database query:
```
class Meta:
    constraints = [
        models.UniqueConstraint(
            fields=["segment_id", "language"],
            name="unique_segment_language"
        )
    ]
```

# Remaining limitations and work needed

- **Language identifiers:** The current registry uses exact language tags. We need to standardise the tags such that zh-Hans and zh-hans does not trigger separate amendment histories, they both refer to the same thing.
- **Language permissions:** Even if revision history is split between languages, it does not stop an English reviewer approving a Chinese translation.
- **QA format:** QA Report format needs to be updated to support multilingual compatibility as currently it just hardcodes english.
- **Connect to persistent storage**
>>>>>>> other/review-layer
