# Phase 3.4 — Labelled language evaluation

Apply after translation-workbench-multilingual.zip. Adds a JSONL seed dataset, a read-only Django management command, and six tests. No existing production files are replaced, no migrations or new dependencies beyond requirements-language.txt. Evaluation invokes the exact existing assess_language() gate, not the complete pipeline or structural persistence checks. No LLM calls or database writes; reports are written under storage/language_eval. All text is original illustrative prose authored for this benchmark, not authenticated Tafsir translations; all labels are draft. A short Quranic quotation is intentionally reused as a permitted-quote fixture, not as a reference translation. Do not publish these as verified translations. The 158 cases derive from 12 passage families plus two short echo families; they are correlated, not 158 independent passages. Families are split 79/79; the templates and quote are shared between splits, so the holdout is an engineering check, not an independent estimate of real-world performance.

## Run from repository root (PowerShell)

```powershell
python -m pip install -r requirements-language.txt
python manage.py test apps.tafsir.test_language_evaluation --verbosity 2
python manage.py evaluate_language_gate --split calibration --sweep
```

Read storage/language_eval/calibration.json. Each case includes expected decision, actual decision, top candidates, relative score, margin, reason, and TP/TN/FP/FN. Echoes/short samples rejected before scoring have null score. The threshold grid changes only score and margin; it leaves echo, minimum length and top-language rules unchanged. It never modifies production thresholds. Do not choose thresholds using the holdout. After choosing and recording a policy using calibration only, run:

```powershell
python manage.py evaluate_language_gate --split holdout
```

`--strict` returns nonzero if there are any FP/FN (after writing the report). `--output path.json` chooses an alternate output file. `--dataset path.jsonl` can use a reviewed external dataset. Default is calibration. Missing Lingua fails explicitly, not as a correct rejection. For initial diagnosis do not use `--strict` until you have inspected failures. No actual Lingua accuracy was measured in the build environment; six deterministic tests passed.

## Label semantics

`accept`: target-language prose sufficient for language screening, not meaning verification. `reject`: wrong language, echo or intentionally untranslated prose. `review`: insufficient evidence; must remain blocked under current fail-closed policy. `actual_language` can be a mixed-language label (`ur+ar_quote`, `ur+ar_prose`) or `und` for an ambiguous sample. False acceptance = accepted reject/review case; false rejection = blocked accept case. FAR = FP/(FP+TN), FRR = FN/(FN+TP). Relative Lingua scores are not calibrated probabilities. Partial Arabic prose intentionally challenges whole-passage screening; a confident target-language result on these examples is a defect relative to the desired policy, not proof of a broken classifier. Add sentence/window checks in a subsequent patch after measuring results. No acceptance result is human verification.

## Build a reviewed benchmark

Obtain edition-specific licensed parallel passages or commission bilingual examples. Record source edition/URL, passage key, license, reviewer identifier/date, and adjudication in a separate reviewed dataset with matching fields. Reviewers should independently label actual language and accept/reject/review for language suitability; a separate adequacy review checks meaning, citations, names and omissions. Preserve explicit Arabic quotations; distinguish unmarked copied prose from proper nouns and conventional religious expressions. Keep source families, translations and derived corruptions together in a single split. Add fresh independent held-out passages from each intended Tafsir author and genre, rare/short examples, Roman Urdu if supported, Persian and other competing languages, different scripts and natural mixed language; do not use benchmark text to build the translation prompts. Track performance per language and category; report sample counts and uncertainty. Freeze the final unseen evaluation set before tuning. A seed dataset cannot justify a production accuracy guarantee.
