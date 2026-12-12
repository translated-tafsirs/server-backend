"""Operator-only entry point for generating and registering Tafsir translations.
Runs the LLM pipeline outside HTTP requests and isolates dry-run artifacts.
"""
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.conf import settings as django_settings
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_slug
from django.core.exceptions import ValidationError

from apps.tafsir.translation_integration import prepare_entries, persist_results
from verification.languages import normalize_language
from apps.tafsir.run_audit import RunAudit, quota_failure


class Command(BaseCommand):
    help = 'Generate Tafsir translations from canonical Django entries and register pending revisions.'

    def add_arguments(self, parser):
        parser.add_argument('--source', required=True, help='Imported Arabic Tafsir source slug')
        parser.add_argument('--profile', default='en', help='Target language profile (en, tr, hi or ur supplied)')
        parser.add_argument('--group-key', action='append', help='Select specific QUL group; repeatable')
        parser.add_argument('--limit', type=int, help='First N entries in Quran order')
        parser.add_argument('--config', type=Path, help='Pipeline YAML (defaults to bundled pipeline.yaml)')
        parser.add_argument('--dry-run', action='store_true', help='Echo pipeline; never write DB or real cache')
        parser.add_argument('--check-language', action='store_true', help='Enable experimental offline language gate (mandatory for hi/ur live runs)')
        parser.add_argument('--llm-config', type=Path, help='Explicit alternate provider routing YAML; may incur charges.')
        parser.add_argument('--max-concurrency', type=int, help='Limit simultaneous provider calls.')
        parser.add_argument('--fresh', action='store_true', help='Ignore existing model checkpoints without deleting them.')
        parser.add_argument('--allow-open-major', action='store_true', help='Explicitly register results with unresolved major findings')

    def handle(self, *args, **options):
        try:
            from filelock import FileLock, Timeout
            from tafsir_flow.chunking import DocumentChunker
            from tafsir_flow.llm import EchoLLM, LLMService
            from tafsir_flow.prompts import PromptLibrary
            from tafsir_flow.settings import TafsirFlowSettings, load_profile
            from apps.tafsir.pipeline_runner import translate_entries
        except ImportError as exc:
            raise CommandError('Install requirements-translation.txt before running this command.') from exc

        try:
            source = options['source']
            validate_slug(source)
            language = normalize_language(options['profile'])
            config = options['config'] or (django_settings.BASE_DIR / 'translation_pipeline/config/pipeline.yaml')
            cfg = TafsirFlowSettings.load(config)
            if options['llm_config']:
                cfg.llm.config_path = options['llm_config'].resolve()
            if options['max_concurrency'] is not None:
                if options['max_concurrency'] < 1:
                    raise ValueError('Max concurrency must be positive.')
                cfg.llm.max_concurrency = options['max_concurrency']
            profile = load_profile(cfg.root / 'profiles', language)
            if normalize_language(profile['code']) != language:
                raise ValueError('Target profile code does not match --profile.')
            check_language = not options['dry_run'] and (options['check_language'] or language in ('hi', 'ur'))
            if check_language:
                from apps.tafsir.language_gate import detector, SUPPORTED
                if language not in SUPPORTED:
                    raise ValueError(f'Language gate does not support {language}.')
                detector()  # fail before API usage if unavailable
            if options['fresh']:
                cfg.checkpoint.fresh = True
            cfg.profile = language
            cfg.output.translated_source_name = f'{source}_{language}'
            prompts = PromptLibrary(cfg.root / 'prompts')
            chunker = DocumentChunker(cfg.chunker)

            def run(output_dir, echo, audit=None):
                cfg.output.dir = output_dir
                cfg.glossary.path = output_dir / 'glossary' / f'{language}.json'
                if echo:
                    cfg.checkpoint.enabled = False
                entries = prepare_entries(source=source, split=chunker.split,
                                          chunk_chars=cfg.chunker.chunk_chars,
                                          group_keys=options['group_key'], limit=options['limit'])
                self.stdout.write(f'Prepared {len(entries)} entries and {sum(len(e.segments) for e in entries)} segments.')
                llm = EchoLLM() if echo else LLMService.from_config(cfg.llm.config_path)
                result = asyncio.run(translate_entries(entries, cfg, llm, prompts, profile))
                if echo:
                    self.stdout.write(self.style.SUCCESS('Dry run complete; no database or real cache writes.'))
                    return
                from apps.tafsir.run_audit import write_json
                graph_report = output_dir / 'run_report.json'
                if graph_report.exists():
                    write_json(audit.path / 'run_report.json', json.loads(graph_report.read_text(encoding='utf-8')))
                for report in result.reports:
                    report['generation_run_id'] = audit.run_id
                major = sum(p['severity'] == 'major' for r in result.reports for p in r['open_problems'])
                # Preserve the exact segment outputs even if the import gate rejects them.
                manifest = output_dir / 'segment_results.json'
                temp_manifest = manifest.with_suffix('.json.tmp')
                temp_manifest.write_text(json.dumps({
                    'source': result.source, 'language': result.language, 'echo': result.echo,
                    'segments': result.reports,
                }, ensure_ascii=False, indent=2), encoding='utf-8')
                temp_manifest.replace(manifest)
                audit.results(json.loads(manifest.read_text(encoding='utf-8')))
                self.stdout.write(f'Pipeline artifacts: {output_dir}; unresolved major findings: {major}.')
                if check_language:
                    from apps.tafsir.language_gate import assess_language, POLICY
                    from verification.errors import InvalidInput
                    from apps.tafsir.quotation_validation import database_verifier
                    verify_quote = database_verifier()
                    failures = []
                    for report in result.reports:
                        try:
                            report['language_identification'] = assess_language(
                                report['source_arabic'], report['translation'], language, quote_verifier=verify_quote)
                        except InvalidInput as exc:
                            report['language_identification'] = {
                                'detector': 'lingua', 'target': language,
                                'policy': POLICY, 'status': 'blocked', 'reason': str(exc),
                            }
                            failures.append(report['segment_id'])
                    temp_manifest.write_text(json.dumps({
                        'source': result.source, 'language': result.language, 'echo': result.echo,
                        'segments': result.reports,
                    }, ensure_ascii=False, indent=2), encoding='utf-8')
                    temp_manifest.replace(manifest)
                    audit.results(json.loads(manifest.read_text(encoding='utf-8')))
                    if failures:
                        raise InvalidInput(f'Language gate blocked {len(failures)} segment(s); '
                                           f'first: {failures[0]}. Inspect segment_results.json. No import.')
                counts = persist_results(entries, result, allow_open_major=options['allow_open_major'])
                self.stdout.write(self.style.SUCCESS(f'Registered pending revisions: {counts}.'))
                try:
                    audit.finish('completed', registration=counts, unresolved_major=major)
                except OSError:
                    self.stderr.write('Database registration succeeded, but final audit status could not be written. Inspect stored revisions.')
                if counts['different_existing']:
                    self.stdout.write(self.style.WARNING('Existing v1 differs from the generated result; preserved unchanged.'))

            if options['dry_run']:
                with TemporaryDirectory(prefix='tafsir-echo-') as temp:
                    run(Path(temp), True)
            else:
                output = django_settings.BASE_DIR / 'storage' / 'translation_pipeline' / source / language
                output.mkdir(parents=True, exist_ok=True)
                with FileLock(str(output / '.run.lock'), timeout=0):
                    audit = RunAudit(output, source=source, language=language, config=config,
                                     cfg=cfg, group_keys=options['group_key'], limit=options['limit'],
                                     screening=check_language)
                    self.stdout.write(f'Run audit: {audit.path}')
                    try:
                        run(output, False, audit)
                    except Exception as exc:
                        if quota_failure(exc):
                            audit.finish('quota_blocked', error_type=type(exc).__name__)
                            raise CommandError('Provider quota/rate limit reached. No failed batch imported. '
                                               'Resume the same command after quota resets; checkpoints retained.') from None
                        audit.finish('failed', error_type=type(exc).__name__)
                        raise
        except Timeout as exc:
            raise CommandError('Another translation job is using this source/language output directory.') from exc
        except (ValueError, OSError, RuntimeError, ValidationError) as exc:
            raise CommandError(str(exc)) from exc
