import hashlib
import json
import time
from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock, RLock

import requests
from flask import current_app, g, has_app_context, has_request_context
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_URL = "https://api.deezer.com"

_session = requests.Session()
_session.headers.update({"Accept-Language": "en"})
_session.mount(
    "https://",
    HTTPAdapter(
        pool_connections=10,
        pool_maxsize=20,
        max_retries=Retry(
            total=2,
            connect=2,
            read=1,
            backoff_factor=0.25,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET",),
            respect_retry_after_header=True,
        ),
    ),
)


@dataclass
class CacheEntry:
    data: object
    fresh_until: float
    stale_until: float


_cache = OrderedDict()
_cache_lock = RLock()
_key_locks = {}
_breaker_lock = Lock()
_consecutive_failures = 0
_breaker_open_until = 0.0
_redis_connection = None
_redis_url = None
_redis_last_check = 0.0
_redis_unavailable_until = 0.0


class DeezerError(Exception):
    def __init__(self, message, not_found=False):
        super().__init__(message)
        self.not_found = not_found


class RedisKeyLock:
    def __init__(self, lock):
        self.lock = lock

    def __enter__(self):
        if not self.lock.acquire(blocking=True):
            raise DeezerError("Deezer is busy. Please retry shortly.")
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            self.lock.release()
        except Exception as exc:
            if has_app_context():
                current_app.logger.warning(
                    "Could not release the distributed Deezer lock: %s", exc
                )


def _setting(name, default):
    return current_app.config.get(name, default) if has_app_context() else default


def _mark_cache_status(status):
    if not has_request_context():
        return
    priority = {None: 0, "miss": 1, "hit": 2, "stale": 3}
    if priority[status] > priority[getattr(g, "deezer_cache_status", None)]:
        g.deezer_cache_status = status


def _redis():
    global _redis_connection, _redis_url, _redis_last_check, _redis_unavailable_until
    if _setting("DEEZER_CACHE_BACKEND", "memory") != "redis":
        return None
    now = time.time()
    if now < _redis_unavailable_until:
        return None
    url = _setting("REDIS_URL", "")
    if not url:
        return None
    try:
        if _redis_connection is None or _redis_url != url:
            from redis import Redis

            _redis_connection = Redis.from_url(
                url,
                decode_responses=True,
                socket_connect_timeout=1,
                socket_timeout=2,
            )
            _redis_url = url
            _redis_last_check = 0
        if now - _redis_last_check >= 5:
            _redis_connection.ping()
            _redis_last_check = now
    except Exception:
        if has_app_context():
            current_app.logger.exception(
                "Redis is unavailable; Deezer protection is using process-local state."
            )
        _redis_connection = None
        _redis_unavailable_until = now + 5
        return None
    return _redis_connection


def _redis_cache_key(key):
    digest = hashlib.sha256(repr(key).encode()).hexdigest()
    return "bside:deezer:cache:" + digest


def _entry(key):
    connection = _redis()
    if connection is not None:
        cache_key = _redis_cache_key(key)
        raw = connection.get(cache_key)
        if not raw:
            return None
        try:
            value = json.loads(raw)
            connection.zadd("bside:deezer:lru", {cache_key: time.time()})
            return CacheEntry(
                value["data"],
                float(value["fresh_until"]),
                float(value["stale_until"]),
            )
        except (TypeError, ValueError, KeyError, json.JSONDecodeError):
            connection.delete(cache_key)
            connection.zrem("bside:deezer:lru", cache_key)
            return None
    with _cache_lock:
        value = _cache.get(key)
        if value:
            _cache.move_to_end(key)
        return value


def _key_lock(key):
    connection = _redis()
    if connection is not None:
        digest = hashlib.sha256(repr(key).encode()).hexdigest()
        timeout = max(int(_setting("DEEZER_TIMEOUT_SECONDS", 10)) + 10, 15)
        return RedisKeyLock(
            connection.lock(
                "bside:deezer:lock:" + digest,
                timeout=timeout,
                blocking_timeout=timeout,
            )
        )
    with _cache_lock:
        return _key_locks.setdefault(key, Lock())


def _store(key, data, now):
    fresh_ttl = _setting("DEEZER_CACHE_TTL_SECONDS", 900)
    stale_ttl = _setting("DEEZER_STALE_TTL_SECONDS", 86400)
    maximum = _setting("DEEZER_CACHE_MAX_ENTRIES", 1000)
    connection = _redis()
    if connection is not None:
        cache_key = _redis_cache_key(key)
        stale_until = now + stale_ttl
        value = json.dumps(
            {
                "data": data,
                "fresh_until": now + fresh_ttl,
                "stale_until": stale_until,
            },
            separators=(",", ":"),
        )
        pipeline = connection.pipeline()
        pipeline.setex(cache_key, max(int(stale_ttl), 1), value)
        pipeline.zadd("bside:deezer:lru", {cache_key: now})
        pipeline.execute()
        excess = connection.zcard("bside:deezer:lru") - maximum
        if excess > 0:
            discarded = connection.zpopmin("bside:deezer:lru", excess)
            if discarded:
                connection.delete(*(item[0] for item in discarded))
        return
    with _cache_lock:
        _cache[key] = CacheEntry(data, now + fresh_ttl, now + stale_ttl)
        _cache.move_to_end(key)
        while len(_cache) > maximum:
            discarded, _ = _cache.popitem(last=False)
            _key_locks.pop(discarded, None)


def _breaker_is_open(now):
    connection = _redis()
    if connection is not None:
        value = connection.get("bside:deezer:breaker:open_until")
        return bool(value and now < float(value))
    with _breaker_lock:
        return now < _breaker_open_until


def _record_success():
    global _consecutive_failures, _breaker_open_until
    connection = _redis()
    if connection is not None:
        connection.delete(
            "bside:deezer:breaker:failures",
            "bside:deezer:breaker:open_until",
        )
        return
    with _breaker_lock:
        _consecutive_failures = 0
        _breaker_open_until = 0.0


def _record_failure(now):
    global _consecutive_failures, _breaker_open_until
    connection = _redis()
    if connection is not None:
        failure_key = "bside:deezer:breaker:failures"
        count = connection.incr(failure_key)
        connection.expire(failure_key, max(_setting("DEEZER_BREAKER_SECONDS", 30) * 2, 60))
        if count >= _setting("DEEZER_BREAKER_THRESHOLD", 3):
            seconds = _setting("DEEZER_BREAKER_SECONDS", 30)
            connection.setex(
                "bside:deezer:breaker:open_until",
                seconds,
                str(now + seconds),
            )
        return
    with _breaker_lock:
        _consecutive_failures += 1
        if _consecutive_failures >= _setting("DEEZER_BREAKER_THRESHOLD", 3):
            _breaker_open_until = now + _setting("DEEZER_BREAKER_SECONDS", 30)


def reset_runtime_state():
    """Clear process-local state. Intended for tests and development tooling."""
    global _consecutive_failures, _breaker_open_until
    with _cache_lock:
        _cache.clear()
        _key_locks.clear()
    with _breaker_lock:
        _consecutive_failures = 0
        _breaker_open_until = 0.0
    connection = _redis()
    if connection is not None:
        keys = list(connection.scan_iter("bside:deezer:*"))
        if keys:
            connection.delete(*keys)


def health_status():
    now = time.time()
    return {
        "status": "degraded" if _breaker_is_open(now) else "available",
        "cache_backend": "redis" if _redis() is not None else "memory",
        "circuit_open": _breaker_is_open(now),
    }


def _fetch(path, params):
    try:
        response = _session.get(
            BASE_URL + path,
            params=params,
            timeout=_setting("DEEZER_TIMEOUT_SECONDS", 10),
        )
        if response.status_code == 404:
            raise DeezerError("Not found on Deezer.", not_found=True)
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise DeezerError("Deezer is temporarily unavailable.") from exc

    if isinstance(data, dict) and "error" in data:
        error = data["error"]
        not_found = error.get("code") == 800
        message = "Not found on Deezer." if not_found else error.get("message", "Deezer API error.")
        raise DeezerError(message, not_found=not_found)
    return data


def _get(path, **params):
    key = (path, tuple(sorted(params.items())))
    now = time.time()
    cached = _entry(key)
    if cached and cached.fresh_until > now:
        _mark_cache_status("hit")
        return cached.data

    if _breaker_is_open(now):
        if cached and cached.stale_until > now:
            _mark_cache_status("stale")
            return cached.data
        raise DeezerError("Deezer is temporarily unavailable.")

    with _key_lock(key):
        now = time.time()
        cached = _entry(key)
        if cached and cached.fresh_until > now:
            _mark_cache_status("hit")
            return cached.data
        try:
            data = _fetch(path, params)
        except DeezerError as exc:
            if exc.not_found:
                raise
            _record_failure(now)
            if cached and cached.stale_until > now:
                _mark_cache_status("stale")
                return cached.data
            raise

        _record_success()
        _store(key, data, now)
        _mark_cache_status("miss")
        return data


def _image(url):
    return url if url and "//" not in url.split("://", 1)[-1] else None


def album_summary(raw, artist=None):
    artist = raw.get("artist") or artist or {}
    return {
        "id": raw["id"],
        "title": raw.get("title"),
        "cover": _image(raw.get("cover_big")),
        "artist": {"id": artist.get("id"), "name": artist.get("name")},
        "release_date": raw.get("release_date"),
        "record_type": raw.get("record_type"),
    }


def artist_summary(raw):
    return {
        "id": raw["id"],
        "name": raw.get("name"),
        "picture": _image(raw.get("picture_medium")),
        "fans": raw.get("nb_fan"),
    }


def search_albums(query, limit=24, index=0):
    data = _get("/search/album", q=query, limit=limit, index=index)
    return [album_summary(album) for album in data.get("data", [])]


def search_artists(query, limit=12, index=0):
    data = _get("/search/artist", q=query, limit=limit, index=index)
    return [artist_summary(artist) for artist in data.get("data", [])]


def get_album(album_id):
    raw = _get(f"/album/{album_id}")
    genres = raw.get("genres", {}).get("data", [])
    return {
        **album_summary(raw),
        "cover_xl": _image(raw.get("cover_xl")),
        "label": raw.get("label"),
        "duration": raw.get("duration"),
        "nb_tracks": raw.get("nb_tracks"),
        "genres": [{"id": genre["id"], "name": genre["name"]} for genre in genres],
    }


def get_album_tracks(album_id):
    data = _get(f"/album/{album_id}/tracks", limit=100)
    return [
        {
            "id": track["id"],
            "title": track.get("title"),
            "duration": track.get("duration"),
            "position": track.get("track_position"),
            "disk": track.get("disk_number"),
        }
        for track in data.get("data", [])
    ]


def get_artist(artist_id):
    raw = _get(f"/artist/{artist_id}")
    return {**artist_summary(raw), "nb_album": raw.get("nb_album")}


def get_artist_albums(artist_id, artist, limit=100, index=0):
    data = _get(f"/artist/{artist_id}/albums", limit=limit, index=index)
    albums = sorted(data.get("data", []), key=lambda album: album.get("fans", 0), reverse=True)
    return [album_summary(album, artist) for album in albums]


def get_related_artists(artist_id, limit=3):
    data = _get(f"/artist/{artist_id}/related", limit=limit)
    return [artist_summary(artist) for artist in data.get("data", [])]


def get_genres():
    data = _get("/genre")
    return [
        {"id": genre["id"], "name": genre["name"], "picture": genre.get("picture_medium")}
        for genre in data.get("data", [])
        if genre["id"] != 0
    ]


def get_chart_albums(genre_id=0, limit=25):
    data = _get(f"/chart/{genre_id}/albums", limit=limit)
    return [album_summary(album) for album in data.get("data", [])]
