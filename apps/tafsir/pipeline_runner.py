"""Adapts prepared Django snapshots to Pocket Flow and converts final chunks
into canonical segment-level QA payloads. No ORM access inside the async graph.
"""
from collections import defaultdict

from pocketflow import AsyncNode

from tafsir_flow.flow import run_pipeline
from tafsir_flow.qul_tafsir import AyahCollection
from tafsir_flow.schemas import Chunk, Passage
from tafsir_flow.store import Store
from tafsir_flow.nodes.export import sense_choices

from verification.errors import InvalidInput
from verification.languages import normalize_language

from .translation_integration import PipelineResult


class PreparedLoader(AsyncNode):
    def __init__(self, entries):
        super().__init__()
        self.entries = entries

    async def prep_async(self, shared):
        return None

    async def exec_async(self, prep):
        return None

    async def post_async(self, shared, prep, result):
        collection = AyahCollection()
        passages = []
        for entry in self.entries:
            keys = tuple(key for key, _ in entry.ayahs)
            collection.add_tafsir(entry.source, entry.arabic, keys, group_key=entry.group_key)
            for key, text in entry.ayahs:
                collection[key].text = text
            passages.append(Passage(
                passage_id=f'{entry.source}:{entry.group_key}', source_name=entry.source,
                group_key=entry.group_key, ayah_keys=keys, text=entry.arabic,
                verses='\n'.join(f'{key}: {text}' for key, text in entry.ayahs)))
        shared[Store.COLLECTION] = collection
        shared[Store.SOURCE_NAME] = self.entries[0].source
        shared[Store.PASSAGES] = passages
        return 'default'


class PreparedChunker(AsyncNode):
    def __init__(self, entries):
        super().__init__()
        self.entries = {e.group_key: e for e in entries}

    async def prep_async(self, shared):
        return None

    async def exec_async(self, prep):
        return None

    async def post_async(self, shared, prep, result):
        chunks = []
        for passage in shared[Store.PASSAGES]:
            for index, segment in enumerate(self.entries[passage.group_key].segments):
                chunks.append(Chunk(chunk_id=segment.segment_id, passage_id=passage.passage_id,
                                    index=index, text=segment.text, context_ref=passage.context_ref,
                                    verses=passage.verses))
        shared[Store.CHUNKS] = chunks
        shared[Store.CHUNKS_BY_ID] = {c.chunk_id: c for c in chunks}
        return 'default'


def collect_results(entries, profile, shared):
    """Collect only completed graph results; keep automated findings separate from human review."""
    summary = shared[Store.RUN_REPORT]
    language = normalize_language(profile['code'])
    if summary['source_name'] != entries[0].source:
        raise InvalidInput('Pipeline reported an unexpected source.')
    chunks = shared[Store.CHUNKS_BY_ID]
    expected = {s.segment_id for entry in entries for s in entry.segments}
    if set(chunks) != expected:
        raise InvalidInput('Unexpected or missing pipeline chunks.')
    problems = defaultdict(list)
    for p in shared[Store.LAST_PROBLEMS]:
        if p.chunk_id not in expected:
            raise InvalidInput('Pipeline reported a problem for an unknown chunk.')
        problems[p.chunk_id].append(p.model_dump(mode='json'))
    by_passage = defaultdict(list)
    for c in chunks.values():
        by_passage[c.passage_id].append(c)
    senses = defaultdict(list)
    for choice in sense_choices(shared[Store.PASSAGES], by_passage, shared[Store.GLOSSARY]):
        senses[choice['chunk_id']].append(choice)
    reports = []
    for entry in entries:
        for segment in entry.segments:
            chunk = chunks[segment.segment_id]
            if chunk.text != segment.text:
                raise InvalidInput('Pipeline altered the canonical chunk source.')
            findings = problems[segment.segment_id]
            uncertainties = [u.model_dump(mode='json') for u in chunk.uncertainties]
            reports.append({
                'segment_id': segment.segment_id, 'source_arabic': segment.text,
                'tafsir_source': entry.source, 'group_key': entry.group_key,
                'ayah_keys': [key for key, _ in entry.ayahs], 'language': language,
                'translation': chunk.translation.strip(),
                'pipeline': 'tafsir-flow', 'qa_schema_version': 1,
                'open_problems': findings, 'uncertainties': uncertainties,
                'sense_choices': senses[segment.segment_id],
                'needs_human_review': bool(findings or uncertainties),
                'review_rounds': summary['review_rounds'],
            })
    return PipelineResult(entries[0].source, language, summary['llm_echo'], tuple(reports))


async def translate_entries(entries, settings, llm, prompts, profile):
    shared = await run_pipeline(settings, llm, prompts, profile,
                                loader=PreparedLoader(entries), chunker=PreparedChunker(entries))
    return collect_results(entries, profile, shared)
