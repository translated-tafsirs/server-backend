# QUL ingestion

Overlay these files onto the existing server-backend project. No existing models, API files or migrations are replaced. Keep the original `qul_tafsir.py` at the project root for compatibility with existing feature code.

Place the two supplied JSON datasets in a local `data/` directory at the repository root. Do not commit the source datasets unless their redistribution permissions have been verified.

From the activated virtual environment:

    python manage.py check
    python manage.py test apps.quran.test_ingestion
    python manage.py import_qul --quran data/imlaei-script-ayah-by-ayah.json --tafsir data/tafsir-al-baghawi.json --source al-baghawi --name "Tafsir Al-Baghawi" --author "Al-Baghawi" --dry-run

Remove `--dry-run` to write the validated data to PostgreSQL. Run again to check that no duplicate records are created. Do not run parallel imports. Changed source snapshots are rejected rather than silently overwriting existing content.

The bundled Surah names are manually assembled development metadata; verse counts were derived from the supplied Quran JSON. For independent verification and production metadata, download the official QUL Surah names JSON (https://qul.tarteel.ai/resources/quran-metadata/surah-names?tab=docs) and provide it via `--surahs path/to/quran-metadata-surah-name.json`. Existing chapter names are not overwritten by subsequent imports.

The Quran text is retained verbatim; Tafsir readable text is derived from HTML, which is also stored unmodified in entry metadata. Do not render original HTML without sanitisation. The source file hashes are stored on a newly created TafsirSource. The loader currently validates the ayah-by-ayah Quran format and object/pointer Tafsir format supplied in this project, not every QUL export variant.
