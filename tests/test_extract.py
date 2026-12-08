import json
import os

import pytest
import requests

import extract


class FakeResponse:
    def __init__(self, status_code=200, payload=None, headers=None, bad_json=False):
        self.status_code = status_code
        self._payload = payload or {}
        self.headers = headers or {}
        self._bad_json = bad_json

    def json(self):
        if self._bad_json:
            raise requests.exceptions.JSONDecodeError("bad", "", 0)
        return self._payload


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    extract.weather_data.clear()
    monkeypatch.setenv('API_KEY', 'test-key')
    monkeypatch.setattr(extract.time, 'sleep', lambda s: None)
    yield
    extract.weather_data.clear()


def patch_get(monkeypatch, responses):
    """Each call to requests.get pops the next item (response or exception)."""
    queue = list(responses)
    calls = []

    def fake_get(url, params=None, timeout=None):
        calls.append(params)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(extract.requests, 'get', fake_get)
    return calls


def test_success_stores_data(monkeypatch):
    calls = patch_get(monkeypatch, [FakeResponse(200, {'name': 'Cairo'})])
    assert extract._fetch_weather_data('Cairo') is True
    assert extract.weather_data['Cairo'] == {'name': 'Cairo'}
    assert calls[0]['q'] == 'Cairo,EG'


def test_permanent_error_stops_pipeline(monkeypatch):
    patch_get(monkeypatch, [FakeResponse(401)])
    with pytest.raises(SystemExit):
        extract._fetch_weather_data('Cairo')


def test_retryable_error_then_success(monkeypatch):
    calls = patch_get(monkeypatch, [FakeResponse(503), FakeResponse(200, {'ok': 1})])
    assert extract._fetch_weather_data('Giza') is True
    assert len(calls) == 2


def test_retries_exhausted_returns_false(monkeypatch):
    patch_get(monkeypatch, [FakeResponse(500)] * 4)
    assert extract._fetch_weather_data('Giza') is False
    assert 'Giza' not in extract.weather_data


def test_429_respects_retry_after(monkeypatch):
    sleeps = []
    monkeypatch.setattr(extract.time, 'sleep', sleeps.append)
    patch_get(monkeypatch, [
        FakeResponse(429, headers={'Retry-After': '5'}),
        FakeResponse(200, {'ok': 1}),
    ])
    assert extract._fetch_weather_data('Tanta') is True
    assert sleeps == [5.0]


def test_429_retry_after_is_capped(monkeypatch):
    sleeps = []
    monkeypatch.setattr(extract.time, 'sleep', sleeps.append)
    patch_get(monkeypatch, [
        FakeResponse(429, headers={'Retry-After': '9999'}),
        FakeResponse(200, {'ok': 1}),
    ])
    extract._fetch_weather_data('Tanta')
    assert sleeps == [extract.MAX_RETRY_AFTER]


def test_connection_error_then_success(monkeypatch):
    patch_get(monkeypatch, [requests.exceptions.ConnectionError(), FakeResponse(200, {'ok': 1})])
    assert extract._fetch_weather_data('Mansoura') is True


def test_connection_errors_exhausted(monkeypatch):
    patch_get(monkeypatch, [requests.exceptions.Timeout()] * 4)
    assert extract._fetch_weather_data('Mansoura') is False


def test_invalid_json_returns_false(monkeypatch):
    patch_get(monkeypatch, [FakeResponse(200, bad_json=True)])
    assert extract._fetch_weather_data('Cairo') is False


def test_unexpected_status_returns_false(monkeypatch):
    patch_get(monkeypatch, [FakeResponse(418)])
    assert extract._fetch_weather_data('Cairo') is False


def test_fetch_all_writes_json_and_returns_count(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    os.makedirs('data')
    patch_get(monkeypatch, [FakeResponse(200, {'name': 'A'}), FakeResponse(200, {'name': 'B'})])
    assert extract.fetch_all_weather_data(['A', 'B']) == 2
    with open('data/raw_weather_data.json', encoding='utf-8') as f:
        assert set(json.load(f)) == {'A', 'B'}


def test_fetch_all_raises_when_nothing_extracted(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    os.makedirs('data')
    patch_get(monkeypatch, [FakeResponse(500)] * 4)
    with pytest.raises(RuntimeError):
        extract.fetch_all_weather_data(['Cairo'])
