"""Per-job audit files: preserve run identity, policy and outcomes without secrets."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, payload):
    tmp = path.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    tmp.replace(path)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


class RunAudit:
    def __init__(self, output, *, source, language, config, cfg, group_keys, limit, screening):
        self.run_id = uuid4().hex
        self.path = output / 'runs' / self.run_id
        self.path.mkdir(parents=True, exist_ok=False)
        from .language_gate import POLICY
        self.record = dict(run_id=self.run_id, source=source, language=language,
                           group_keys=group_keys, limit=limit, started_at=now(), status='running',
                           config_sha256=digest(config), llm_config_sha256=digest(cfg.llm.config_path),
                           profile_sha256=digest(cfg.root / 'profiles' / f'{language}.yaml'),
                           prompt_sha256={p.name: digest(p) for p in sorted((cfg.root/'prompts').glob('*.prompt'))},
                           language_policy=POLICY if screening else 'structural-only',
                           checkpoint_fresh=cfg.checkpoint.fresh,
                           max_concurrency=getattr(cfg.llm, 'max_concurrency', None))
        self.save()

    def save(self):
        write_json(self.path/'job.json', self.record)

    def results(self, payload):
        write_json(self.path/'segment_results.json', payload)

    def finish(self, status, **fields):
        self.record.update(status=status, finished_at=now(), **fields)
        self.save()


def quota_failure(exc):
    text = str(exc).lower()
    return any(marker in text for marker in ('ratelimiterror', 'resource_exhausted', 'quota exceeded', 'rate limit', '429'))
