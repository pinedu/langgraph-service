from __future__ import annotations

import atexit
import json
import logging
from collections import OrderedDict
from functools import lru_cache
from uuid import uuid4

import psycopg

from ..settings import get_settings


MAX_HEAVY_STATE_ITEMS = 256
_HEAVY_STATE: "OrderedDict[str, object]" = OrderedDict()
_LOGGER = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _get_redis_client():
    settings = get_settings()
    if not settings.redis_url:
        return None
    try:
        from redis import Redis

        return Redis.from_url(settings.redis_url, decode_responses=True)
    except Exception as exc:
        _LOGGER.warning("Redis heavy-payload cache unavailable: %s", exc)
        return None


def _serialize_payload(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False)


def _deserialize_payload(payload: str) -> object | None:
    try:
        return json.loads(payload)
    except Exception:
        return None


def _evict_if_needed() -> None:
    while len(_HEAVY_STATE) > MAX_HEAVY_STATE_ITEMS:
        _HEAVY_STATE.popitem(last=False)


def put_heavy_payload(prefix: str, payload: object) -> str:
    settings = get_settings()
    key = f"{prefix}:{uuid4().hex}"
    _HEAVY_STATE[key] = payload
    _evict_if_needed()
    redis_client = _get_redis_client()
    if redis_client is not None:
        try:
            redis_client.setex(key, settings.heavy_payload_ttl_seconds, _serialize_payload(payload))
        except Exception as exc:
            _LOGGER.warning("Redis heavy-payload write unavailable: %s", exc)
    if settings.heavy_payload_enable_postgres:
        try:
            with psycopg.connect(settings.postgres_checkpointer_dsn) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO public.heavy_payload_store (payload_key, payload_type, payload_json)
                        VALUES (%s, %s, %s::jsonb)
                        ON CONFLICT (payload_key)
                        DO UPDATE SET payload_type = EXCLUDED.payload_type,
                                      payload_json = EXCLUDED.payload_json,
                                      updated_at = NOW()
                        """,
                        (key, prefix, _serialize_payload(payload)),
                    )
                conn.commit()
        except Exception as exc:
            _LOGGER.warning("PostgreSQL heavy-payload persistence unavailable: %s", exc)
    return key


def get_heavy_payload(key: str | None) -> object | None:
    if not key:
        return None
    payload = _HEAVY_STATE.get(key)
    if payload is not None:
        _HEAVY_STATE.move_to_end(key)
        return payload
    redis_client = _get_redis_client()
    if redis_client is not None:
        try:
            payload_json = redis_client.get(key)
            if payload_json:
                payload = _deserialize_payload(payload_json)
                if payload is not None:
                    _HEAVY_STATE[key] = payload
                    _evict_if_needed()
                    return payload
        except Exception as exc:
            _LOGGER.warning("Redis heavy-payload read unavailable: %s", exc)
    settings = get_settings()
    if settings.heavy_payload_enable_postgres:
        try:
            with psycopg.connect(settings.postgres_checkpointer_dsn) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT payload_json::text FROM public.heavy_payload_store WHERE payload_key = %s",
                        (key,),
                    )
                    row = cur.fetchone()
                    if row:
                        payload = _deserialize_payload(row[0])
                        if payload is not None:
                            _HEAVY_STATE[key] = payload
                            _evict_if_needed()
                            return payload
        except Exception as exc:
            _LOGGER.warning("PostgreSQL heavy-payload lookup unavailable: %s", exc)
    return None


def clear_all_heavy_payloads() -> None:
    _HEAVY_STATE.clear()


atexit.register(clear_all_heavy_payloads)
