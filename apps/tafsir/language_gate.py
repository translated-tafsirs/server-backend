"""Offline language screening for generated prose; never confers human verification."""
from functools import lru_cache
import re
import unicodedata
from verification.errors import InvalidInput

SUPPORTED = {'en', 'tr', 'hi', 'ur'}
# Initial conservative thresholds, to be calibrated using reviewed Tafsir samples.
MIN_LETTERS = 20
MIN_SCORE = 0.70
MIN_MARGIN = 0.20
POLICY = 'experimental-v3'
LOCAL_MIN_LETTERS = 20
LOCAL_MIN_SCORE = 0.85
LOCAL_MIN_MARGIN = 0.40
COPY_MIN_WORDS = 6
COPY_MIN_LETTERS = 25


def normalized_echo(text):
    text = unicodedata.normalize('NFKC', text).casefold()
    return ''.join(c for c in text if c.isalnum() and c != 'ـ')


def prose_for_detection(text):
    # Remove only explicitly delimited Quran quotations and honorific glyphs.
    # Do not erase arbitrary Arabic words or whole unmarked paragraphs.
    return re.sub(r'﴿[^﴾]*﴾|ﷺ|ﷻ', ' ', text)


def arabic_tokens(text):
    """Comparison only: normalize Arabic diacritics, retain word boundaries."""
    text = unicodedata.normalize('NFKC', text)
    text = ''.join(c for c in text if not unicodedata.category(c).startswith('M') and c != 'ـ')
    return re.findall(r'[\u0621-\u063a\u0641-\u064a\u066e-\u06d3\u06fa-\u06ff]+', text)


def has_copied_fragment(source, prose):
    # Tokenize all words, retaining non-Arabic words as boundaries. Never
    # concatenate separated Arabic words into a fictitious matching span.
    def words(text):
        text = unicodedata.normalize('NFKC', text)
        text = ''.join(c for c in text if not unicodedata.category(c).startswith('M') and c != 'ـ')
        return re.findall(r'[^\W\d_]+', text, flags=re.UNICODE)
    def spans(text):
        tokens = words(text)
        for i in range(len(tokens) - COPY_MIN_WORDS + 1):
            window = tokens[i:i+COPY_MIN_WORDS]
            if all(arabic_tokens(w) == [w] for w in window) and sum(map(len,window)) >= COPY_MIN_LETTERS:
                yield tuple(window)
    return bool(set(spans(source)).intersection(spans(prose)))


def local_units(prose):
    """Check independent sentences/lines, including those within a paragraph."""
    seen = {prose.strip()}
    for part in re.split(r'\n+|(?<=[.!?؟۔؛;])\s+', prose):
        part = part.strip()
        if part not in seen and sum(c.isalpha() for c in part) >= LOCAL_MIN_LETTERS:
            seen.add(part)
            yield part


@lru_cache(maxsize=1)
def detector():
    try:
        from lingua import LanguageDetectorBuilder
    except ImportError as exc:
        raise InvalidInput('Install requirements-language.txt to use language identification.') from exc
    return LanguageDetectorBuilder.from_all_languages().build()


def score_languages(text):
    return [(item.language.iso_code_639_1.name.lower(), item.value)
            for item in detector().compute_language_confidence_values(text)]


def assess_language(source, translation, target, *, scorer=score_languages, quote_verifier=None):
    """Return a JSON-safe report or raise on wrong/ambiguous language.

    Scores are relative model scores, not calibrated probabilities. Short
    passages are deliberately held for inspection rather than guessed.
    """
    if target not in SUPPORTED:
        raise InvalidInput(f'Language gate does not support {target}.')
    if normalized_echo(source) == normalized_echo(translation):
        raise InvalidInput('Language gate: normalized source echo.')
    # Delimiters are not proof of a Quran quotation. Fail closed on invalid
    # or unmatched delimiters, even if the surrounding prose is correct.
    from .quotation_validation import offline_verifier
    quotes = re.findall(r'﴿([^﴿﴾]*)﴾', translation)
    if translation.count('﴿') != len(quotes) or translation.count('﴾') != len(quotes):
        raise InvalidInput('Language gate: unmatched Quran quotation delimiters.')
    if quotes:
        verify = quote_verifier or offline_verifier()
        if any(not verify(q) for q in quotes):
            raise InvalidInput('Language gate: unrecognized Quran quotation. No import.')
    prose = prose_for_detection(translation)
    if sum(c.isalpha() for c in prose) < MIN_LETTERS:
        raise InvalidInput('Language gate: insufficient prose for reliable identification.')
    if has_copied_fragment(prose_for_detection(source), prose):
        raise InvalidInput('Language gate: copied Arabic source fragment. No import.')
    ranked = sorted(scorer(prose), key=lambda pair: pair[1], reverse=True)
    if not ranked:
        raise InvalidInput('Language gate: no language identified.')
    best, score = ranked[0]
    margin = score - (ranked[1][1] if len(ranked) > 1 else 0)
    # Run local checks before the global confidence threshold so the evaluator
    # can never reinterpret a hard local block as a threshold-only rejection.
    for index, unit in enumerate(local_units(prose), 1):
        local = sorted(scorer(unit), key=lambda pair: pair[1], reverse=True)
        if not local:
            raise InvalidInput('Language gate: no language identified in local prose.')
        language, confidence = local[0]
        lead = confidence - (local[1][1] if len(local) > 1 else 0)
        if language != target and confidence >= LOCAL_MIN_SCORE and lead >= LOCAL_MIN_MARGIN:
            raise InvalidInput(f'Language gate: local prose {index} detected {language}, '
                               f'expected {target}; score={confidence:.3f}, margin={lead:.3f}. No import.')
    if best != target or score < MIN_SCORE or margin < MIN_MARGIN:
        raise InvalidInput(f'Language gate: expected {target}, detected {best}; '
                           f'score={score:.3f}, margin={margin:.3f}. No import.')
    return {'detector': 'lingua', 'target': target, 'detected': best,
            'score': round(score, 6), 'margin': round(margin, 6),
            'policy': POLICY, 'status': 'passed'}
