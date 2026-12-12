# Language gate v2 (experimental)

Apply over the workbench and language evaluation patches. No dependencies or migrations added. This preserves the 158 original examples. Do not use old calibration/holdout metrics as evidence of v2 accuracy.

Changes:
- Whole-text score and margin unchanged (0.70/0.20); minimum 20 letters.
- A copied source fragment of six consecutive Arabic-script words containing at least 25 letters outside marked Quran quotation spans blocks import. Normalizes diacritics/tatweel, not all spelling variants. Exact matching does not detect arbitrary paraphrased Arabic. Punctuation is treated as a word boundary.
- Independent lines/sentences with >=20 letters are scored. A non-target top language with score >=0.85 and margin >=0.40 blocks import. Ambiguous local spans are not automatically blocked. This is not sliding-window detection or semantic coverage analysis.
- Existing explicit quotation delimiter exemption retained. Delimiters alone do not authenticate Quran text; arbitrary Arabic wrapped in those delimiters remains a potential bypass. Future work: validate quotations against canonical Quran spans, test valid hadith and scholarly quotations, and add unmarked/malicious quotation fixtures.
- Evaluation captures independent classifier calls and marks hard blocks as ineligible for threshold sweeps; global thresholds alone cannot override those blocks. The sweep does not change local thresholds.
- Command reports experimental-v2 for accepted and blocked reports. Existing stored records not re-screened by this patch. English/Turkish screening remains optional.
- Workbench invokes the command with no_color=True.

Run:
```
python manage.py test apps.tafsir.test_language_gate_v2 apps.tafsir.test_language_gate apps.tafsir.test_language_evaluation apps.tafsir.test_workbench apps.tafsir.test_workbench_graph --verbosity 2
python manage.py evaluate_language_gate --split calibration --sweep --output storage/language_eval/calibration-v2.json
python manage.py evaluate_language_gate --split holdout --output storage/language_eval/holdout-regression-v2.json
python manage.py evaluate_language_gate --dataset data/language_eval/devanagari_calibration.jsonl --split calibration --sweep --output storage/language_eval/devanagari-v2.json
```
The previously viewed holdout is now development/regression evidence only. Before choosing Hindi thresholds, expand the new 18-case draft Hindi/Marathi/Nepali set with independently reviewed examples, then freeze a fresh independent holdout. The 18 examples are assistant-authored and not verified reference translations.

Local verification: 24 focused pure-Python tests discovered, 23 passed, real Lingua test skipped (dependency unavailable). Full Django/graph tests not run here. Deterministic fragment matching caught all 12 partial-untranslated seed examples and none of 60 accept-labelled examples; this does not establish combined v2 gate accuracy. No live provider calls made. Full expected Django test count 196 (185 + 11) if all previous patches are installed.
