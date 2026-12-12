"""Conservative Quran quotation exemptions using canonical Imlaei verse text.
Offline evaluation uses the supplied QUL snapshot; live jobs use Django Ayahs.
No normalization ever changes persisted text.
"""
from functools import lru_cache
from pathlib import Path
import re
import unicodedata
from verification.errors import InvalidInput


def words(text):
    text = unicodedata.normalize('NFKC', text).translate(str.maketrans('أإآٱى', 'ااااي'))
    text = ''.join(c for c in text if not unicodedata.category(c).startswith('M') and c != 'ـ')
    return tuple(re.findall(r'[\u0621-\u063a\u0641-\u064a]+', text))


def quotation_index(verses):
    """Allow complete verses or exact contiguous excerpts of four or more words.
    Reject text containing foreign-script letters; do not strip them to match.
    """
    sequences = tuple(filter(None, map(words, verses)))
    whole = set(sequences)
    def verify(text):
        if any(c.isalpha() and not ('ARABIC' in unicodedata.name(c, '')) for c in text):
            return False
        # Reject unrecognized alphabetic characters rather than ignoring them.
        norm = unicodedata.normalize('NFKC', text).translate(str.maketrans('أإآٱى', 'ااااي'))
        if any(c.isalpha() and c != 'ـ' and not re.fullmatch(r'[\u0621-\u063a\u0641-\u064a]', c) for c in norm):
            return False
        q = words(text)
        if q in whole:
            return True
        if len(q) < 4:
            return False
        return any(any(v[i:i+len(q)] == q for i in range(len(v)-len(q)+1)) for v in sequences)
    return verify


@lru_cache(maxsize=1)
def offline_verifier():
    from apps.quran.qul_import import read_json
    path = Path(__file__).resolve().parents[2] / 'data/imlaei-script-ayah-by-ayah.json'
    try:
        rows = read_json(path)
        if len(rows) != 6236:
            raise ValueError('Incomplete Quran snapshot')
        return quotation_index(row['text'] for row in rows.values())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise InvalidInput('Canonical Quran snapshot unavailable for quotation validation.') from exc


def database_verifier():
    """Build once per job, lazily if a delimited quotation is encountered."""
    from apps.quran.models import Ayah
    verify = None
    def check(text):
        nonlocal verify
        if verify is None:
            verify = quotation_index(Ayah.objects.values_list('arabic_text', flat=True).iterator())
        return verify(text)
    return check
