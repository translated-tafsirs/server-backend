# Phase 3: Django translation pipeline integration

This overlay is intended for the supplied `server-backend` repository. Extract it into the existing repository root (the directory containing `manage.py`). It adds files only: it does not replace the existing models, migrations, API, verification service, settings, or requirements.txt.

## Architecture

Django canonical Quran/Tafsir entries → prepared stable segments → Pocket Flow glossary, translation, critique, deterministic checks and correction loop → final segment QA results → existing VerificationService → initial pending TranslationRevision → existing human review and public APIs.

The standalone pipeline is retained as an editable Python package under `translation_pipeline/`. The only change inside its upstream Python source is optional loader/chunker injection in `flow.py`; normal standalone CLI behavior is retained. Its existing sample data and demo book are included for standalone tests. Other source books remain in the backend or original pipeline repository. Django mode reads its content from the database, not these JSON fixtures.

## Install (PowerShell, from backend repository root)

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-translation.txt
python -m pip install --no-deps "camel-tools==1.6.*"
camel_data -i morphology-db-msa-r13
python manage.py check
python manage.py migrate
```

CAMeL Tools and its morphology data are required even for an EchoLLM run because the glossary machinery still executes. This follows the supplied pipeline's deliberate no-deps installation approach; do not replace the morphology checks with substring matching. Review the upstream README for the dependency/licence details. The backend and translation extra must be installed in the same virtual environment; provider-specific library compatibility should be checked locally. No new Django migrations are introduced by this integration.

For real calls, add the appropriate variable to the existing **backend root** `.env`, which is already loaded by Django. The supplied default configuration uses `GEMINI_API_KEY`. The alternative supplied demo configuration uses `ANTHROPIC_API_KEY`. The provider/model mappings are preserved as uploaded; model availability, quotas and costs have not been verified here. Never commit API keys.

## Run

The source slug must already be present in the Django database. If it is not, use the existing `import_qul` command first (example for Al-Saadi):

```powershell
python manage.py import_qul --quran data/imlaei-script-ayah-by-ayah.json --tafsir data/tafsir-as-saadi.json --source tafsir-as-saadi --name "Tafsir Al-Saadi"
```

Smoke test the graph, without API calls or database writes:

```powershell
python manage.py translate_tafsir --source tafsir-as-saadi --profile en --limit 1 --dry-run
```

Echo mode copies the Arabic; it is not a genuine translation. Temporary exports/glossary are discarded, and checkpointing is disabled. It cannot register a revision.

Run the real pipeline for the first entry (inspect before increasing scope):

```powershell
python manage.py translate_tafsir --source tafsir-as-saadi --profile en --limit 1
```

Select an existing group explicitly, e.g. `--group-key 1:1` if that group exists in the imported source. `--group-key` may be repeated. The supplied target profiles are `en` and `tr`; other target languages need a reviewed YAML profile first. A second language uses the same canonical segment boundaries:

```powershell
python manage.py translate_tafsir --source tafsir-as-saadi --profile tr --limit 1
```

Alternative provider configuration (the supplied demo YAML selects the Claude router):

```powershell
python manage.py translate_tafsir --source tafsir-as-saadi --profile en --limit 1 --config translation_pipeline/config/demo.yaml
```

Django always overrides the input data, target source name, output location and glossary path. Use `--source`, `--profile`, `--group-key`, and `--limit` for selection. Other pipeline settings (LLM routing, review loop, chunking budget, cache configuration) are taken from the selected YAML. Run the original standalone CLI for its separate JSON-based behavior.

## Guarantees and operational decisions

- Django's plain canonical source is sent verbatim, without converting it to Markdown or stripping editor footnotes. The original HTML is retained by the existing ingestion model, but the Django translation path does not preserve source HTML formatting in the generated translation. The original pipeline's Markdown conversion remains available in standalone mode.
- Reuse existing segment IDs, order, text and kind. New entries are split by the upstream Chonkie chunker, validated for complete canonical coverage, and registered through the existing segmentation service only after generation succeeds. Existing oversized segments are rejected, not resegmented. Configure a sufficient budget for them.
- The LLM runs outside Django database transactions, using immutable in-memory source snapshots; import then rechecks Arabic text, linked Quran ayahs, segment identity and coverage. The selected batch is committed atomically or not at all.
- Every initial revision is authored by the translation system, version 1, pending. No AI action impersonates a reviewer or maintainer or marks the translation verified. Per-segment findings, uncertainties and sense choices are retained in `qa_report` for the protected review API.
- By default any unresolved major finding blocks the entire selected batch. The generated exports and segment manifest remain available to inspect, but no new records are created. `--allow-open-major` is an explicit operator override for assessed results; even then reported prompt leakage and empty results are rejected. Important: current public APIs display initial pending revisions as unverified, so overriding major findings could make flawed translations publicly visible. The gate is based on pipeline findings, not a guarantee of translation correctness.
- Rerunning never replaces a v1 or any human amendment/approval. Existing language/segment translations are counted and skipped; a changed result is counted as `different_existing`. The operator can review the new export and use the established human amendment workflow if appropriate. Reruns may still generate/check results; unchanged inputs reuse the pipeline's cache.
- Runtime artifacts are isolated under `storage/translation_pipeline/<source>/<language>/`. Each run uses a process-level file lock for that directory. The glossary is persistent within a source/language; this deliberately avoids cross-book glossary write races. The artifacts include grouped QUL output, the upstream review JSON and run report, checkpoint cache, glossary and `segment_results.json` with exact per-segment reports. Outputs are ignored by Git. Keep the storage directory private and persistent on a worker host.
- The supplied API and verification permissions are unchanged. Use the existing public endpoint `/api/v1/translations/by-entry/{entry_id}?language=en`; reviewers use `/api/v1/reviews/pending` and `/api/v1/reviews/translations/{translation_id}`. Automated findings do not themselves create human ReviewerReports or change the existing public verification status.
- Generation is an operator management command, not a public HTTP endpoint. Production scheduling, queueing, worker supervision, distributed file locking, and provider rate-limit/load testing are separate deployment work. Start with small selected batches.

## Test

```powershell
python manage.py test apps.tafsir.test_translation_integration apps.tafsir.test_pipeline_runner apps.tafsir.test_services apps.reviews.test_repository
```

The database tests cover canonical registration, missing/invalid output, atomic rollback, major finding gates, multilingual identities, reruns and approved revision preservation. The separate graph test runs EchoLLM with grouped Ayah context and checks exact segment IDs, text and output. It needs the translation dependencies and CAMeL data. The original pipeline test suite can be run separately from `translation_pipeline` after installing its dev extra (`python -m pip install -e ".[dev]"`, then `python -m pytest`).

Validation in the preparation environment: 30 Django tests discovered, 28 passed, 2 skipped (the translation graph dependencies were unavailable and the existing PostgreSQL-specific concurrent repository test was skipped on SQLite). No real provider request or PostgreSQL concurrency test was executed here. The local graph smoke test above is therefore essential before a real run.

## Added files

- `apps/tafsir/translation_integration.py`: canonical source snapshot preparation, segment planning and transactional initial-revision import.
- `apps/tafsir/pipeline_runner.py`: prepared source/chunk nodes and conversion from the completed Pocket Flow shared store into segment QA reports.
- `apps/tafsir/management/commands/translate_tafsir.py`: operator entry point, configuration, dry-run isolation, runtime file lock and import gate.
- `apps/tafsir/test_translation_integration.py`: database/persistence regression tests.
- `apps/tafsir/test_pipeline_runner.py`: offline graph integration test.
- `translation_pipeline/`: supplied upstream package and runtime resources; `flow.py` accepts injected source/chunker nodes.
- `requirements-translation.txt`: separate translation dependencies; base backend remains unchanged.
- `storage/translation_pipeline/.gitignore`: prevents committing runtime artifacts.

## Git

Create a feature branch from the current Django integration branch before applying the overlay. Review `git status` and the new files, run the tests and a real single-entry translation, then commit. The overlay deliberately excludes backend .env, Git metadata, virtual environments and database contents.
