"""Word timings and reciters from Quran Foundation (its client mocked): QF's audio and its
timings are served together; other reciters come only from QF; failures fall back to the CDN."""
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings

from apps.content.client import ContentAPIError

from . import recitation

QF = override_settings(QF_CLIENT_ID='id', QF_CLIENT_SECRET='secret', QF_RECITATION_ID=7,
                       QF_AUDIO_BASE='https://verses.quran.com/')
RECITERS = {'recitations': [
    {'id': 7, 'reciter_name': 'Mishari Rashid al-`Afasy', 'style': 'Murattal', 'translated_name': {'name': 'Mishari Rashid al-`Afasy'}},
    {'id': 3, 'reciter_name': 'Abdur-Rahman as-Sudais', 'style': None},
]}


def chapter(recitation_id, fmt):
    files = []
    for n in (1, 2):
        segs = [[0, 0, 0, 400], [1, 1, 400, 900]] if fmt == 4 else [[1, 0, 400], [2, 400, 900]]
        files.append({'verse_key': f'1:{n}', 'url': f'R{recitation_id}/mp3/00100{n}.mp3', 'segments': segs})
    return {'audio_files': files, 'pagination': {'next_page': None}}


def fake_get(fmt=3, fail=()):
    def get(path, params=None):
        if any(f in path for f in fail):
            raise ContentAPIError('refused')
        if path == '/resources/recitations':
            return RECITERS
        return chapter(int(path.split('/')[2]), fmt)
    return get


@QF
@patch('apps.quran.recitation.qul_index', return_value={})
class QuranFoundationRecitationTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_alafasy_from_qf_with_word_timings(self, _qul):
        with patch('apps.content.client.get', side_effect=fake_get()):
            body = self.client.get('/api/v1/quran/surahs/1/recitation', {'from_ayah': 1, 'to_ayah': 2}).json()
        self.assertEqual(body['ayahs'][0], {'verse_key': '1:1', 'url': 'https://verses.quran.com/R7/mp3/001001.mp3',
                                            'segments': [[1, 0, 400], [2, 400, 900]], 'source': 'quran_foundation'})
        self.assertEqual([c['name'] for c in body['credits']], ['Quran Foundation'])

    def test_four_part_timings_counted_from_zero_are_normalised(self, _qul):
        with patch('apps.content.client.get', side_effect=fake_get(fmt=4)):
            body = self.client.get('/api/v1/quran/surahs/1/recitation', {'to_ayah': 1}).json()
        self.assertEqual(body['ayahs'][0]['segments'], [[1, 0, 400], [2, 400, 900]])

    def test_bad_timings_give_none_but_keep_the_audio(self, _qul):
        self.assertEqual(recitation.qf_segments([[1, 500, 100]]), [])      # ends before it starts
        self.assertEqual(recitation.qf_segments([[2, 0, 100]]), [])        # doesn't start at word 1
        self.assertEqual(recitation.qf_segments('x'), [])

    def test_qf_refused_falls_back_to_the_cdn(self, _qul):
        with patch('apps.content.client.get', side_effect=fake_get(fail=('/recitations/',))):
            body = self.client.get('/api/v1/quran/surahs/1/recitation', {'to_ayah': 1}).json()
        self.assertEqual(body['ayahs'][0]['source'], 'alquran_cloud')
        self.assertEqual(body['ayahs'][0]['segments'], [])

    def test_reciters_list_and_choosing_one(self, _qul):
        with patch('apps.content.client.get', side_effect=fake_get()):
            names = self.client.get('/api/v1/quran/reciters').json()
            self.assertEqual([(r['id'], r['style']) for r in names], [(7, 'Murattal'), (3, '')])
            body = self.client.get('/api/v1/quran/surahs/1/recitation', {'to_ayah': 1, 'reciter': 3}).json()
        self.assertEqual((body['reciter'], body['reciter_id'], body['fallback']), ('Abdur-Rahman as-Sudais', 3, False))
        self.assertEqual(body['ayahs'][0]['url'], 'https://verses.quran.com/R3/mp3/001001.mp3')

    def test_unknown_reciter_is_refused(self, _qul):
        with patch('apps.content.client.get', side_effect=fake_get()):
            self.assertEqual(self.client.get('/api/v1/quran/surahs/1/recitation', {'reciter': 999}).status_code, 400)

    def test_chosen_reciter_unavailable_plays_the_default_and_says_so(self, _qul):
        with patch('apps.content.client.get', side_effect=fake_get(fail=('/recitations/3/',))):
            body = self.client.get('/api/v1/quran/surahs/1/recitation', {'to_ayah': 1, 'reciter': 3}).json()
        self.assertTrue(body['fallback'])
        self.assertEqual(body['reciter_id'], 7)

    @override_settings(QF_CLIENT_ID='', QF_CLIENT_SECRET='')
    def test_without_qf_only_the_default_reciter(self, _qul):
        self.assertEqual(self.client.get('/api/v1/quran/reciters').json(),
                         [{'id': 7, 'name': 'Mishary Rashid Alafasy', 'style': 'Murattal'}])
