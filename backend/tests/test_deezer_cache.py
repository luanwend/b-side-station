import requests

from app import deezer


class FakeResponse:
    def __init__(self, data):
        self.data = data
        self.status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return self.data


def test_stale_data_is_served_on_failure(app, monkeypatch):
    app.config["DEEZER_CACHE_TTL_SECONDS"] = -1
    calls = iter([FakeResponse({"data": [{"id": 1}]}), requests.ConnectionError()])

    def get(*args, **kwargs):
        value = next(calls)
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(deezer._session, "get", get)
    with app.test_request_context("/"):
        assert deezer._get("/test")["data"][0]["id"] == 1
        assert deezer._get("/test")["data"][0]["id"] == 1
        from flask import g
        assert g.deezer_cache_status == "stale"


def test_circuit_breaker_stops_new_calls(app, monkeypatch):
    app.config["DEEZER_BREAKER_THRESHOLD"] = 1
    counter = {"calls": 0}

    def fail(*args, **kwargs):
        counter["calls"] += 1
        raise requests.ConnectionError()

    monkeypatch.setattr(deezer._session, "get", fail)
    with app.app_context():
        try:
            deezer._get("/one")
        except deezer.DeezerError:
            pass
        try:
            deezer._get("/two")
        except deezer.DeezerError:
            pass
    assert counter["calls"] == 1


def test_unavailable_route_returns_retryable_503(client, auth, monkeypatch):
    def fail(*args, **kwargs):
        raise requests.ConnectionError()

    monkeypatch.setattr(deezer._session, "get", fail)
    response = client.get("/api/albums/search?q=test", headers=auth)
    assert response.status_code == 503
    assert response.get_json()["code"] == "deezer_unavailable"
    assert response.get_json()["retryable"] is True
    assert response.headers["Retry-After"] == "30"
