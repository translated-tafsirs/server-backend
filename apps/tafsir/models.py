"""Defines canonical Tafsir sources, Arabic entries, Ayah relationships and
stable translation segments.

Provides the authoritative source content referenced by all multilingual
translations and their associated review histories.
"""

from django.db import models

# Create your models here.
from django.db import models


class TafsirSource(models.Model):
    slug = models.SlugField(max_length=150, unique=True)
    name = models.CharField(max_length=255)
    author = models.CharField(max_length=255, blank=True)
    language = models.CharField(max_length=35, default="ar")
    source_url = models.URLField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class TafsirEntry(models.Model):
    source = models.ForeignKey(
        TafsirSource,
        on_delete=models.PROTECT,
        related_name="entries",
    )

    group_key = models.CharField(max_length=150)
    source_arabic = models.TextField()

    ayahs = models.ManyToManyField(
        "quran.Ayah",
        through="TafsirEntryAyah",
        related_name="tafsir_entries",
    )

    metadata = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Tafsir entries"
        constraints = [
            models.UniqueConstraint(
                fields=["source", "group_key"],
                name="unique_tafsir_source_group",
            ),
        ]

    def __str__(self):
        return f"{self.source.slug}:{self.group_key}"

    @property
    def source_html(self):
        # QUL's original HTML, kept at import; the page formats it safely
        return (self.metadata or {}).get("source_html", "")


class TafsirEntryAyah(models.Model):
    entry = models.ForeignKey(
        TafsirEntry,
        on_delete=models.CASCADE,
        related_name="ayah_links",
    )

    ayah = models.ForeignKey(
        "quran.Ayah",
        on_delete=models.PROTECT,
        related_name="tafsir_links",
    )

    position = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["entry", "ayah"],
                name="unique_tafsir_entry_ayah",
            ),
            models.UniqueConstraint(
                fields=["entry", "position"],
                name="unique_tafsir_ayah_position",
            ),
            models.CheckConstraint(
                condition=models.Q(position__gte=1),
                name="positive_tafsir_ayah_position",
            ),
        ]

    def __str__(self):
        return f"{self.entry} -> {self.ayah}"

class TafsirSegment(models.Model):

    entry = models.ForeignKey(
        TafsirEntry,
        on_delete=models.PROTECT,
        related_name="segments",
    )

    segment_id = models.CharField(
        max_length=350,
        unique=True,
    )

    segment_order = models.PositiveIntegerField()

    segment_kind = models.CharField(
        max_length=50,
        default="prose",
    )

    source_arabic = models.TextField()

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:

        ordering = ["entry_id", "segment_order"]

        constraints = [
            models.UniqueConstraint(
                fields=["entry", "segment_order"],
                name="unique_tafsir_segment_order",
            ),
            models.CheckConstraint(
                condition=models.Q(segment_order__gte=1),
                name="positive_tafsir_segment_order",
            ),
        ]

    def __str__(self):
        return self.segment_id

    @property
    def source_html(self):
        # the entry's original HTML, only when this segment is the whole entry;
        # a part of an entry has no HTML of its own
        if self.source_arabic != self.entry.source_arabic:
            return ""
        return self.entry.source_html
