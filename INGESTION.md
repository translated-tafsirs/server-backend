# QUL ingestion

How to load the Quran text and Tafsir sources from [QUL](https://qul.tarteel.ai/) into PostgreSQL.

## Source files

| File | Contents |
|---|---|
| `imlaei-script-ayah-by-ayah.json` | Quran text, ayah by ayah (114 surahs, 6,236 ayahs) |
| `tafsirs/tafsir-*.json` | One file per Tafsir source (8 sources) |
| `apps/quran/data/surahs.json` | Bundled surah names (development metadata) |

The available Tafsir files are:

| File | Suggested `--source` slug |
|---|---|
| `tafsirs/tafsir-al-baghawi.json` | `al-baghawi` |
| `tafsirs/tafsir-al-tabari.json` | `al-tabari` |
| `tafsirs/tafsir-as-saadi.json` | `as-saadi` |
| `tafsirs/tafsir-ibn-abi-hatim.json` | `ibn-abi-hatim` |
| `tafsirs/tafsir-ibn-abi-zamanin.json` | `ibn-abi-zamanin` |
| `tafsirs/tafsir-ibn-al-qayyim.json` | `ibn-al-qayyim` |
| `tafsirs/tafsir-ibn-kathir.json` | `ibn-kathir` |
| `tafsirs/tafsir-ibn-uthaymeen.json` | `ibn-uthaymeen` |

Check the redistribution permissions of these datasets before publishing the repository or the data.

## Importing

Run from the repository root with the virtual environment active and `.env` configured. Validate first:

    python manage.py check
    python manage.py test apps.quran.test_ingestion

Then do a dry run, which validates without writing anything:

    python manage.py import_qul --quran imlaei-script-ayah-by-ayah.json --tafsir tafsirs/tafsir-ibn-kathir.json --source ibn-kathir --name "Tafsir Ibn Kathir" --author "Ibn Kathir" --dry-run

Remove `--dry-run` to write to PostgreSQL. Import further sources by repeating the command with another Tafsir file, slug and name.

Each import passes the same Quran file. Surahs and ayahs are created by the first import only.

### Options

| Option | Required | Meaning |
|---|---|---|
| `--quran` | Arabic only | Path to the Quran JSON |
| `--tafsir` | yes | Path to the Tafsir JSON |
| `--source` | yes | Stable slug for the Tafsir source, used in the API (`?source=`) |
| `--name` | Arabic only | Display name of the Tafsir |
| `--author` | no | Author name |
| `--source-url` | no | Link to the original source |
| `--surahs` | no | Surah names JSON. Defaults to `apps/quran/data/surahs.json` |
| `--dry-run` | no | Validate only. Nothing is written |

## Behaviour

- **Idempotent.** Re-running the same import creates no duplicates.
- **Changes are refused.** A changed snapshot of an existing source is rejected rather than silently overwriting content.
- **One at a time.** Do not run imports in parallel.
- **Blank passages are normal.** Where the author wrote nothing on some ayahs, QUL writes empty markup or `{}`. These are stored as passages with empty text. The reader shows "No passage for this ayah" for them.
- **Supported formats.** The loader validates the ayah-by-ayah Quran format and the object/pointer Tafsir format used by the files above. It does not cover every QUL export variant.

## Corrections to QUL files

A few QUL exports group ayahs inconsistently: a passage claims an ayah that also starts or points to another passage. The import stops with `Inconsistent group membership`. Known cases are fixed by corrections in `apps/quran/data/qul_corrections.json`, which `import_qul` applies before validating. The QUL files themselves are not edited.

- **Exact files only.** Each correction is tied to the SHA-256 of the exact file it was written for. A different download, or a copy you fixed yourself, is not touched.
- **Checked first.** Each correction checks that the file still looks as expected, and stops the import if not.
- **Reported and recorded.** The command prints each correction it applies, and a newly imported source records them in its metadata (`corrections`).

| File | Passage | Problem | Correction |
|---|---|---|---|
| `tafsir-as-saadi.json` | 38:49 | Filed under 38:49, but its text starts at `{50}`. 38:49 is explained in the 38:48 passage, which declares 38:48–49 | Move the passage to 38:50 (38:50–54); 38:49 points to 38:48 |
| `tafsir-ibn-uthaymeen.json` | 31:1 | Declares 31:1–6, but 31:6 starts its own passage, and only 31:2–5 point to 31:1 | Declare 31:1–5 |
| `tafsir-ibn-uthaymeen.json` | 31:6 | The 31:6–10 passage holds only the number `3470`, not commentary | Blank, so the reader shows "no passage" for 31:6–10 |

To add one, find the passage from the error, read the text to see which ayahs it really explains, and add an entry under the file's SHA-256 (`sha256sum tafsirs/<file>`). Use `set_ayah_keys` when a passage's ayah list is wrong, `move_group` when a passage is filed under the wrong first ayah, and `blank_text` when a passage holds a placeholder instead of commentary. Each entry needs a `reason`.

The scholar's text is never edited. In Ibn Uthaymeen, the 31:1 passage still opens with the commentary on 30:60, which is blank.

## Importing a translation

A translation of an imported Tafsir uses **the same file format** as the Arabic files: ayah keys mapped to `{"text": ..., "ayah_keys": [...]}` groups or to pointers. Import it with the same command, adding `--language`:

    python manage.py import_qul --tafsir path/to/english-ibn-kathir.json --source ibn-kathir --language en --dry-run

Remove `--dry-run` to write. `--source` must be an Arabic source that is already imported. `--quran`, `--name`, `--author` and `--source-url` are not needed.

### What it does

- **Matches passages.** Each translated group is matched to the Arabic entry with the same group key and the same ayahs.
- **One segment per passage.** Each matched entry gets one segment covering its whole Arabic text, for example `ibn-kathir:2:255:seg-001`. An existing segment like that is reused, so other languages share it.
- **Pending translations.** Each passage is registered as version 1 of a translation with no author, status `pending`. It appears in the reader as "Not reviewed yet" and in the review queue for reviewers of that language. The original HTML and the file's SHA-256 are kept in the revision's QA report.

### Options

| Option | Meaning |
|---|---|
| `--language` | Language of the file (`en`, `ha`, `sd`, ...). `ar`, the default, imports an Arabic source as above |
| `--skip-mismatched` | Import the groups that match and skip the rest, instead of stopping |
| `--dry-run` | Validate and report. Nothing is written |

### Checks

The dry run reports all of these before anything is written:

- **Different grouping.** QUL files can group ayahs differently between languages. Groups that don't match an Arabic entry stop the import and are listed. `--skip-mismatched` imports the rest.
- **Already split.** An Arabic entry already split into several segments can't take a whole-passage translation. It is treated like a grouping mismatch.
- **Blank passages.** A blank passage in the translation file, or a passage that is blank in the Arabic, has nothing to translate. It is skipped and counted as `blank`. No segment or review is created for it.
- **Changed text.** If a group already has a translation in that language with different version 1 text, the import is refused. Changes go through review, not re-import. Re-running the same file is a no-op.
- **Unknown language.** Codes must look like `en`, `zh-Hant` or `pt-BR`. A language that isn't active in the admin (**Content › Languages**) is imported with a warning, because the reader won't offer it until it is added there.

The import of a full source (about 1,900 passages) takes under a minute.

## Data notes

- **Surah names.** The bundled names were assembled by hand, and the verse counts come from the Quran JSON. For production metadata, download the official [QUL surah names JSON](https://qul.tarteel.ai/resources/quran-metadata/surah-names?tab=docs) and pass it with `--surahs path/to/quran-metadata-surah-name.json`. Later imports do not overwrite chapter names that already exist.
- **Quran text.** Stored verbatim.
- **Tafsir text.** The readable text is derived from the source HTML. The original HTML is kept unmodified in the entry metadata. Never render that HTML without sanitising it.
- **Source hashes.** The hashes of the source files are stored on each newly created `TafsirSource`.
