"""Languages the site offers for reading and reviewing.

Edited in Django admin. The frontend reads them from /api/v1/languages,
so adding a language needs no code change.
"""

from django.core.exceptions import ValidationError
from django.db import models

from verification.errors import InvalidInput
from verification.languages import normalize_language


class Language(models.Model):

    class Direction(models.TextChoices):
        LTR = "ltr", "Left to right"
        RTL = "rtl", "Right to left"

    code = models.CharField(
        max_length=35,
        unique=True,
        help_text="BCP 47 tag, e.g. en, ha or zh-Hans.",
    )
    name = models.CharField(
        max_length=100,
        help_text="English name, e.g. Hausa.",
    )
    native_name = models.CharField(
        max_length=100,
        blank=True,
        help_text="Name in the language itself, e.g. سنڌي.",
    )
    direction = models.CharField(
        max_length=3,
        choices=Direction.choices,
        default=Direction.LTR,
    )
    ayah_translation_id = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text=(
            "Quran Foundation translation resource ID used for ayahs "
            "(e.g. 20 for Saheeh International). Leave empty to pick "
            "the first Content API translation in this language."
        ),
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Inactive languages are hidden from the site.",
    )
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return f"{self.name} ({self.code})"

    def clean(self):
        try:
            self.code = normalize_language(self.code)
        except InvalidInput as exc:
            raise ValidationError({"code": str(exc)}) from exc

    def save(self, *args, **kwargs):
        self.code = normalize_language(self.code)
        super().save(*args, **kwargs)
