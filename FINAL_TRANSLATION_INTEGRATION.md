# Final translation integration — engineering handoff

Apply to the backend after `translation-workbench-multilingual.zip` and `multilingual-language-evaluation.zip`. This patch includes the v2 changes too. No migrations or extra packages are needed. Back up local configuration and review the diff before committing. Do not extract over a modified file without reconciling your changes. Keep the workbench on loopback only, using a development database.

## Source availability

Strict ingestion remains the default. `--allow-sparse` recognizes exactly `{}` and the observed empty `<div class=ar lang=ar></div>` (optional validated ayah_keys). Other invalid/missing text is an error. Source metadata records unavailable group anchors and their ayah relationships, tied to the original snapshot hash. No empty translation entry is created. This records digital source availability, not a claim about what a scholar wrote. Overlap with available groups is retained. Existing source changes require an explicit versioned import, not overwrite.

```
python manage.py audit_tafsir_corpus --allow-sparse --check-chunks
```

Use `import_qul --allow-sparse` with the four sparse data files after dry-run validation. Existing `al-baghawi` and `tafsir-as-saadi` source slugs must be reused, not duplicated. `GET /api/v1/tafsir/availability/{source_slug}/{surah_number}/{ayah_number}` returns `available`, `source_unavailable` or `not_in_imported_corpus`, plus lists of available and unavailable group anchors. An available group may overlap an unavailable one. The workbench shows unavailable groups without enabling generation for absent commentary.

## Screening policy v3

The gate validates matched Quran delimiters against canonical Imlaei verses, permitting complete verses or a contiguous excerpt of at least four words from a single verse. Evaluation uses the bundled Quran snapshot; live commands use a per-job index of database Ayahs. Unknown quotations block import, including attempts to hide copied prose. This is deliberately conservative: variant readings, short excerpts and multi-verse quotations may require inspection. It does not validate theological meaning, attribution or semantic completeness. Hindi and Urdu still require statistical screening in live command/workbench runs; English and Turkish use explicit `--check-language` as before. The lower-level persistence service is structural only. Hindi thresholds remain unchanged; do not use the already inspected holdout for fresh accuracy claims.

```
python manage.py evaluate_language_gate --split calibration --sweep --output storage/language_eval/calibration-v3.json
python manage.py evaluate_language_gate --split holdout --output storage/language_eval/holdout-regression-v3.json
python manage.py evaluate_language_gate --dataset data/language_eval/devanagari_calibration.jsonl --split calibration --sweep --output storage/language_eval/devanagari-v3.json
python manage.py evaluate_language_gate --dataset data/language_eval/quotation_regression.jsonl --split calibration --output storage/language_eval/quotation-v3.json
```

The additional nine quotation examples are synthetic engineering fixtures, not a new independent benchmark. Collect a fresh independently reviewed benchmark before making accuracy claims or lowering thresholds.

## Run tracking and provider recovery

Each live run has `storage/translation_pipeline/<source>/<language>/runs/<run_id>/job.json`, plus its own segment results and graph report when available. The latest export files remain compatible with prior tooling. A successful report carries generation_run_id in QA metadata for newly registered revisions. Configuration, profile and prompt digests are stored rather than secret-bearing configurations. The report tracks requested configuration, not proof of which actual provider served every request; token/cost accounting remains future work. A process hard-killed before completion can leave status running; reconcile with stored revisions. Audit files and DB commits are not a distributed atomic transaction.

Provider quota errors are surfaced without raw provider exception text in the management command; pipeline/provider logging can still include provider diagnostics. No provider or billing configuration is overwritten and no paid fallback is automatically introduced. Existing LiteLLM routing can be configured to include a separately authorized critic fallback. Use `--llm-config path/to/approved.yaml` for alternate routes or `--max-concurrency 1` to reduce parallel requests; this does not increase daily quota. Resume the original command without `--fresh` after a quota interruption. `--fresh` explicitly ignores previous cached LLM results.

Real LLM checkpoint keys now include a routing/config fingerprint. This intentionally makes pre-patch real-model checkpoints stale on the first live run. Existing files and registered revisions remain unchanged. After that, unchanged configuration/prompt inputs can resume normally. Configuration changes conservatively invalidate checkpoint keys, including routing and generation parameters. Existing glossary terms are retained; inspect them if changing profile conventions. Do not run a full corpus live job until quota and costs are understood.

## Release checks (offline)

```
python manage.py check
python manage.py makemigrations --check --dry-run
$env:RUN_CORPUS_TESTS = '1'
python manage.py test --verbosity 2
Remove-Item Env:RUN_CORPUS_TESTS
python manage.py audit_tafsir_corpus --allow-sparse --check-chunks
```

Then run the language evaluation commands above. Expect 208 Django tests with all earlier patches and corpus flag enabled, including new routing fingerprint regression. Actual PostgreSQL, full Pocket Flow and Lingua validation must occur locally. Do not claim completion of live Hindi/Urdu acceptance until provider access and bilingual inspection are complete. Multi-host job coordination, staging load testing, qualified reviewer validation, independent benchmark, and deployment security remain production gates. Use Git `add -f` for the three labelled datasets under data/language_eval because the original `.gitignore` excludes `/data/`; never commit raw .env or storage artifacts.
