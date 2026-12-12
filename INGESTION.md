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
| `--quran` | yes | Path to the Quran JSON |
| `--tafsir` | yes | Path to the Tafsir JSON |
| `--source` | yes | Stable slug for the Tafsir source, used in the API (`?source=`) |
| `--name` | yes | Display name of the Tafsir |
| `--author` | no | Author name |
| `--source-url` | no | Link to the original source |
| `--surahs` | no | Surah names JSON. Defaults to `apps/quran/data/surahs.json` |
| `--dry-run` | no | Validate only. Nothing is written |

## Behaviour

- **Idempotent.** Re-running the same import creates no duplicates.
- **Changes are refused.** A changed snapshot of an existing source is rejected rather than silently overwriting content.
- **One at a time.** Do not run imports in parallel.
- **Supported formats.** The loader validates the ayah-by-ayah Quran format and the object/pointer Tafsir format used by the files above. It does not cover every QUL export variant.

## Data notes

- **Surah names.** The bundled names were assembled by hand, and the verse counts come from the Quran JSON. For production metadata, download the official [QUL surah names JSON](https://qul.tarteel.ai/resources/quran-metadata/surah-names?tab=docs) and pass it with `--surahs path/to/quran-metadata-surah-name.json`. Later imports do not overwrite chapter names that already exist.
- **Quran text.** Stored verbatim.
- **Tafsir text.** The readable text is derived from the source HTML. The original HTML is kept unmodified in the entry metadata. Never render that HTML without sanitising it.
- **Source hashes.** The hashes of the source files are stored on each newly created `TafsirSource`.
