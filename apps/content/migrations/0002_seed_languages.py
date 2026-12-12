"""Seeds the six languages from the design. Existing rows are kept."""

from django.db import migrations

LANGUAGES = [
    # code, name, native name, direction, ayah translation id
    ("en", "English", "English", "ltr", 20),
    ("ha", "Hausa", "Hausa", "ltr", None),
    ("sd", "Sindhi", "سنڌي", "rtl", None),
    ("sw", "Swahili", "Kiswahili", "ltr", None),
    ("zh", "Chinese", "中文", "ltr", None),
    ("ja", "Japanese", "日本語", "ltr", None),
]


def seed(apps, schema_editor):
    Language = apps.get_model("content", "Language")
    for order, (code, name, native, direction, tid) in enumerate(LANGUAGES):
        Language.objects.get_or_create(
            code=code,
            defaults={
                "name": name,
                "native_name": native,
                "direction": direction,
                "ayah_translation_id": tid,
                "sort_order": order,
            },
        )


class Migration(migrations.Migration):

    dependencies = [("content", "0001_initial")]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
