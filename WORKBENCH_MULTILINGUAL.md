# Phase 3.3 — Workbench and multilingual screening

Apply this overlay after the translation-integration, corrective and hardening overlays. It replaces two existing files (the command and persistence adapter); merge any independent edits rather than discarding them. No migrations.

## Install and run (PowerShell)

```powershell
python -m pip install -r requirements-language.txt
python manage.py check
python manage.py runserver 127.0.0.1:8001 --settings=config.workbench_settings --noreload
```

Visit http://127.0.0.1:8001/. Use a **development database**: workbench live runs write pending revisions into the configured DB. Only bind to 127.0.0.1; do not deploy these settings, expose via proxy, tunnel, or share this port. The alternate URLconf exposes only the workbench; the ordinary production URLconf is unchanged. The workbench is intentionally unauthenticated on loopback, CSRF-protected, and displays private revision/QA details; it is not a production user interface. Standard API can run on port 8000 using regular settings. Run requests synchronously; browser displays no live log stream, and refreshing a POST may rerun the command. Do not refresh during a run. Existing file locks and atomic persistence still apply. No provider raw exception is shown in the browser. A failed job can be diagnosed from the CLI. Source selection resolves all Tafsir groups linked to a verse, not only the group whose anchor equals the verse. Limit is 20,000 source characters; use CLI for bigger jobs.

1. Load a short passage (As-Saadi 112:1 recommended).
2. Select English, Turkish, Hindi or Urdu and load the selection.
3. Run offline (EchoLLM): validates execution only; no real translation and no persistence.
4. Confirm quota and DB writes explicitly, then run live. Existing translations are preserved. Stored revisions are displayed with actual status and QA report, not a new generated preview if v1 already existed.
5. Repeat with Ayah 38:49 (As-Saadi) to exercise overlapping groups.
6. Compare with ordinary public API on port 8000; human verification still uses the existing workflow.

## Language profiles

New hi.yaml and ur.yaml are draft style guides, not certified translations. Review terminology, honorifics, spelling, treatment of quotations and citations with qualified bilingual reviewers. Compare against edition-specific published translations; track author, publisher, edition, licensing, reviewed examples and reviewer decisions in version control. Do not claim QUL or any publisher endorsed these drafts. The profiles contain only original proposed rules and short common terminology examples.

## Language gate

The existing structural validation now rejects normalized source echoes (NFKC, casefold, letters/digits, no tatweel). The new statistical gate uses Lingua locally (no network). It removes only explicitly delimited Quran quotes from classification, not from stored translation. Initial thresholds: 20 alphabetic characters, top target score >= 0.70, margin >= 0.20. Scores are relative, not calibrated probabilities. On short, wrong or ambiguous output the command blocks the whole batch and records the reason in segment_results.json. It is mandatory for live hi/ur CLI and GUI runs; opt-in for en/tr (`--check-language`) until thresholds have been calibrated. Dry runs skip it. Direct calls to the lower-level persist_results() service still use structural validation only; do not expose this service to untrusted clients. Language detection is not theological validation and cannot reliably detect every mixed-language or partially untranslated passage. Before production, benchmark against a bilingual labeled corpus (Arabic, Urdu, Persian, Hindi, Turkish, English, short excerpts, mixed quotations, partial echoes); tune thresholds, add sentence/window-level analysis and rerun accuracy tests. No human approval status is changed.

```powershell
python manage.py translate_tafsir --source tafsir-as-saadi --profile hi --group-key 112:1 --dry-run
python manage.py translate_tafsir --source tafsir-as-saadi --profile ur --group-key 112:1 --dry-run
python manage.py translate_tafsir --source tafsir-as-saadi --profile hi --group-key 112:1
python manage.py translate_tafsir --source tafsir-as-saadi --profile ur --group-key 112:1
python manage.py translate_tafsir --source tafsir-as-saadi --profile en --group-key 112:1 --check-language
```

## Test

```powershell
python manage.py test apps.tafsir.test_workbench apps.tafsir.test_workbench_graph apps.tafsir.test_language_gate --verbosity 2
$env:RUN_CORPUS_TESTS = '1'
python manage.py test --verbosity 2
Remove-Item Env:RUN_CORPUS_TESTS
```

The optional graph tests require the previously installed pipeline dependencies and CAMeL morphology data. They use EchoLLM and a deterministic provider double; the real Lingua smoke test requires requirements-language.txt. No test makes real provider calls. Run real hi/ur translations only once your Gemini critic quota is available. The log reported a daily limit on gemini-3.6-flash; switching target language will not reset that project/model quota. Do not bypass the critic. The workbench doesn't fix provider configuration or implement job queues.
