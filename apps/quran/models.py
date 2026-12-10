"""Defines the relational models for Quranic Surahs and Ayahs.

Provides the canonical Quranic reference structure used by Tafsir entries
and their associated multilingual content.
"""

from django.db import models

# Create your models here.
class Surah(models.Model):
    number = models.PositiveSmallIntegerField(primary_key=True)
    name_arabic = models.CharField(max_length=100)
    name_english = models.CharField(max_length=100, blank=True)
    ayah_count = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["number"]
        verbose_name_plural = "Surahs"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(number__gte=1, number__lte=114),
                name="valid_surah_number",
            ),
            models.CheckConstraint(
                condition=models.Q(ayah_count__gte=1),
                name="positive_ayah_count",
            ),
        ]

    def __str__(self):
        return f"{self.number} - {self.name_arabic}"

class Ayah(models.Model):
    surah = models.ForeignKey(
        Surah,
        on_delete=models.PROTECT,
        related_name="ayahs",
    )

    number = models.PositiveSmallIntegerField()
    arabic_text = models.TextField()

    class Meta:
        ordering = ["surah_id", "number"]
        verbose_name_plural = "Ayahs"
        constraints = [
            models.UniqueConstraint(
                fields=["surah", "number"],
                name="unique_ayah_per_surah",
            ),
            models.CheckConstraint(
                condition=models.Q(number__gte=1),
                name="positive_ayah_number",
            ),
        ]

    @property
    def verse_key(self):
        return f"{self.surah_id}:{self.number}"

    def __str__(self):
        return self.verse_key