"""Run the offline labelled language benchmark and save diagnostics for calibration."""
import json
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from apps.tafsir.language_evaluation import load_examples, report
from verification.errors import InvalidInput


class Command(BaseCommand):
    help = 'Evaluate the current statistical language gate against labelled JSONL examples (no LLM calls).'
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument('--dataset', type=Path, default=Path(settings.BASE_DIR)/'data/language_eval/seed.jsonl')
        parser.add_argument('--split', choices=['calibration','holdout','all'], default='calibration')
        parser.add_argument('--output', type=Path)
        parser.add_argument('--sweep', action='store_true', help='Explore score and margin thresholds on calibration only.')
        parser.add_argument('--strict', action='store_true', help='Exit nonzero on any false acceptance or rejection.')

    def handle(self, *args, **options):
        split=options['split']
        if options['sweep'] and split!='calibration':
            raise CommandError('--sweep requires --split calibration')
        output=options['output'] or Path(settings.BASE_DIR)/'storage/language_eval'/f'{split}.json'
        try:
            rows=[r for r in load_examples(options['dataset']) if split=='all' or r['split']==split]
            if not rows: raise ValueError('No rows in selected split')
            from apps.tafsir.language_gate import detector
            detector()  # Fail early if the dependency is absent, even on echo-only samples.
            payload=report(rows,sweep=options['sweep'])
            if output.resolve() == options['dataset'].resolve(): raise ValueError('Output cannot overwrite dataset')
            output.parent.mkdir(parents=True,exist_ok=True)
            output.write_text(json.dumps(payload,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
        except (ValueError,OSError,InvalidInput) as exc:
            raise CommandError(str(exc)) from exc
        def show(label,m):
            def pct(x): return 'n/a' if x is None else f'{x:.1%}'
            self.stdout.write(f'{label}: n={m["n"]} TP={m["TP"]} TN={m["TN"]} FP={m["FP"]} FN={m["FN"]} FAR={pct(m["false_accept_rate"])} FRR={pct(m["false_reject_rate"])}')
        show('Overall',payload['overall'])
        for field in ('by_target','by_category','by_split'):
            for key,m in payload[field].items(): show(f'{field}/{key}',m)
        for row in payload['cases']:
            if row['outcome'] in ('FP','FN'):
                self.stdout.write(f'{row["outcome"]}: {row["id"]} ({row["category"]}, target={row["target"]}, detected={row["detected"]}, score={row["score"]}, margin={row["margin"]})')
        self.stdout.write(f'Report: {output}')
        if options['strict'] and (payload['overall']['FP'] or payload['overall']['FN']):
            raise CommandError('Evaluation found mismatches; inspect the saved report.')
