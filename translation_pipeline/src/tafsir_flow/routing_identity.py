"""Pure deterministic cache identity for model routing configuration."""
import json
from hashlib import sha256

def routing_fingerprint(config: dict) -> str:
    """Invalidate generated checkpoints on changes to routing or generation config.

    Only a digest enters cache keys; omit common credential fields. Changes to
    retries/timeouts also invalidate conservatively rather than reuse an unknown route.
    """
    def scrub(value):
        if isinstance(value, dict):
            return {k: scrub(v) for k, v in value.items()
                    if not any(part in k.lower() for part in ('api_key', 'password', 'secret', 'credential', 'access_token'))}
        if isinstance(value, list):
            return [scrub(v) for v in value]
        return value
    return sha256(json.dumps(scrub(config), sort_keys=True, default=str).encode('utf-8')).hexdigest()


