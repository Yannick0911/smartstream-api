"""ARQ queue wiring shared by the API and the worker.

Jobs are serialized as JSON instead of ARQ's default pickle: anyone able to write to
Redis could otherwise make the worker unpickle arbitrary objects (remote code execution).
"""

import json
from typing import Any

from arq.connections import RedisSettings

from src.core.config import settings


def serialize(data: dict[str, Any]) -> bytes:
    return json.dumps(data, default=str).encode()


deserialize = json.loads
redis_settings = RedisSettings.from_dsn(settings.redis_url)
