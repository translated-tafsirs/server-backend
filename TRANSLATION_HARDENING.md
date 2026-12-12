# Translation hardening: regression and acceptance testing

Overlay on the original Django backend plus both previous translation integration patches. No migrations or new dependencies. Do not apply to a different repository revision without reviewing the diff. The overlay does not include `.env`, credentials, database contents or runtime output.

## 1. Automated verification (no paid provider calls)

Run from the backend root in the existing virtual environment. PowerShell:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
$env:RUN_CORPUS_TESTS = '1'
python manage.py test --verbosity 2
Remove-Item Env:RUN_CORPUS_TESTS
```

Django uses an isolated test database. Use the configured PostgreSQL development/test server, not a production database. The corpus tests import four complete source snapshots and re-import them, compare all canonical text and ordered Ayah links. They require the unchanged bundled JSON datasets. Do not treat skips in graph or PostgreSQL tests as success: inspect their reasons with verbosity 2.

For targeted tests:

```powershell
python manage.py test apps.tafsir.test_translation_hardening apps.tafsir.test_translation_command apps.tafsir.test_translation_integration apps.tafsir.test_pipeline_runner apps.reviews.test_api apps.reviews.test_repository --verbosity 2
```

The provider-double command tests execute the real graph, including glossary, translation, critic, review, exports and persistence; only the remote LLM is substituted. They cover English/Turkish, provider timeout and checkpoint recovery, major-finding blocking, and file locking. Database/API fixtures additionally cover Hindi and Urdu Unicode text and permissions. They are not generated Hindi/Urdu translations: the original pipeline supplies only en/tr profiles. Add reviewed profiles and extend the same test matrix before claiming those target languages are supported end to end.

## 2. Dataset audits (no database or LLM writes)

```powershell
python manage.py audit_tafsir_corpus
python manage.py audit_tafsir_corpus --check-chunks --source tafsir-as-saadi --source tafsir-al-baghawi --source tafsir-al-tabari --source tafsir-ibn-kathir
```

The first command intentionally returns nonzero with the provided snapshots: four have empty/null entries. Do not skip those records silently. Establish a missing-commentary policy and verify with QUL/source maintainers before supporting them. The second exercises the original Chonkie splitter on every passage of the four valid datasets and fails on any coverage or budget error. It may take substantial local compute time, but calls no providers. The corpus test does not itself use Chonkie.

## 3. Controlled live acceptance tests (provider cost, pending DB revisions)

Run only on a development database. As-Saadi is already imported in the user's logs. The English group 112:1 was previously translated; reruns preserve that revision, even if a new model output differs. Start with Turkish to exercise a new target and review the output. Use explicit group keys; avoid a corpus-wide run or `--allow-open-major` while validating.

```powershell
python manage.py translate_tafsir --source tafsir-as-saadi --profile tr --group-key 112:1 --dry-run
python manage.py translate_tafsir --source tafsir-as-saadi --profile tr --group-key 112:1
python manage.py translate_tafsir --source tafsir-as-saadi --profile tr --group-key 112:1
python manage.py translate_tafsir --source tafsir-as-saadi --profile en --group-key 112:1
python manage.py shell -c "from apps.reviews.models import TranslationRevision; print(list(TranslationRevision.objects.filter(translation__segment__entry__source__slug='tafsir-as-saadi',translation__segment__entry__group_key='112:1').values('translation__language','translation__segment__segment_id','version','status','text')))"
```

Expected if both jobs pass quality gates: one shared segment for 112:1, two languages, one initial revision per language unless human revisions already exist, and pending/unverified status until maintainer action. Second Turkish run creates zero additional revisions. Inspect `storage/translation_pipeline/tafsir-as-saadi/tr/segment_results.json`, `run_report.json` and the review output. Artifacts are latest-run outputs, not an immutable history; copy them into a separate acceptance evidence folder before the next run. Do not expose the raw QA reports publicly.

Next exercise the overlapping groups together in each language, initially offline:

```powershell
python manage.py translate_tafsir --source tafsir-as-saadi --profile en --group-key 38:48 --group-key 38:49 --dry-run
python manage.py translate_tafsir --source tafsir-as-saadi --profile tr --group-key 38:48 --group-key 38:49 --dry-run
```

Repeat without `--dry-run` only after checking the prepared segment counts and provider budget. Run one longer, multi-chunk group next, and inspect per-segment QA and the canonical group mapping. The legacy `al-baghawi:1:1` has development-test segment_order=99999 and must remain blocked. Use another clean group such as 112:1 if available; do not delete or renumber the development segment without inspecting linked revisions. The full corpus tests use isolated fixtures and do not modify it.

## 4. Human acceptance and release gates

For each target language, qualified bilingual reviewers should compare a stratified sample with the exact canonical Arabic (short, medium, long, overlapping, hadith, quotations, names, numerical citations, variant scholarly opinions). Record omissions/additions, meaning, attribution, terminology, uncertainty, readability and reference preservation. A clean AI critic is not human verification. Require no unresolved critical semantic errors in the release sample; all software tests pass on PostgreSQL with graph deps, audit clean supported corpora, and correct public/reviewer/maintainer API behaviour. For load testing, pick a staging batch, record segment throughput, duration, token use, provider failures, memory and database latency, then agree thresholds; don't run paid full corpus tests blindly.

## Local execution evidence

Reconstructed backend from original zip + first integration + previous fix. Django tests used SQLite with the available Django dependencies, not the user's DB. With RUN_CORPUS_TESTS=1: 161 discovered, 151 passed, 10 skipped (7 graph tests; 3 PostgreSQL concurrency tests). Real Pocket Flow dependencies and provider keys not available here; those checks must run locally. Full-corpus DB test passed with 9,437 entries and 24,945 links, four valid sources and repeated import. The read-only audit found 4 invalid datasets. Script checks are conservative: they detect obvious source echoes, missing letters, wrong script and leaked prompt markers, not same-script language errors or linguistic correctness. No claim of 100% reliability is made.
