import time
from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock, RLock

import requests
from flask import current_app, g, has_app_context, has_request_context

BASE_URL = "https://api.deezer.com"

_session = requests.Session()
_session.headers.update({"Accept-Language": "en"})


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


class DeezerError(Exception):
    def __init__(self, message, not_found=False):
        super().__init__(message)
        self.not_found = not_found


def _setting(name, default):
    return current_app.config.get(name, default) if has_app_context() else default


def _mark_cache_status(status):
    if not has_request_context():
        return
    priority = {None: 0, "miss": 1, "hit": 2, "stale": 3}
    if priority[status] > priority[getattr(g, "deezer_cache_status", None)]:
        g.deezer_cache_status = status


def _entry(key):
    with _cache_lock:
        value = _cache.get(key)
        if value:
            _cache.move_to_end(key)
        return value


def _key_lock(key):
    with _cache_lock:
        return _key_locks.setdefault(key, Lock())


def _store(key, data, now):
    fresh_ttl = _setting("DEEZER_CACHE_TTL_SECONDS", 900)
    stale_ttl = _setting("DEEZER_STALE_TTL_SECONDS", 86400)
    maximum = _setting("DEEZER_CACHE_MAX_ENTRIES", 1000)
    with _cache_lock:
        _cache[key] = CacheEntry(data, now + fresh_ttl, now + stale_ttl)
        _cache.move_to_end(key)
        while len(_cache) > maximum:
            discarded, _ = _cache.popitem(last=False)
            _key_locks.pop(discarded, None)


def _breaker_is_open(now):
    with _breaker_lock:
        return now < _breaker_open_until


def _record_success():
    global _consecutive_failures, _breaker_open_until
    with _breaker_lock:
        _consecutive_failures = 0
        _breaker_open_until = 0.0


def _record_failure(now):
    global _consecutive_failures, _breaker_open_until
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


def _fetch(path, params):
    try:
        response = _session.get(
            BASE_URL + path,
            params=params,
            timeout=_setting("DEEZER_TIMEOUT_SECONDS", 10),
        )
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
