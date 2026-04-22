"""Testes para src/agro/backend_client.py — parte HTTP (urllib mockado)."""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import urllib.error


def _make_urlopen_ctx(data, status=200):
    """Retorna um context manager fake que .read() devolve os bytes esperados."""
    resp = MagicMock()
    resp.status = status
    resp.read.return_value = json.dumps(data).encode('utf-8')
    cm = MagicMock()
    cm.__enter__.return_value = resp
    cm.__exit__.return_value = False
    return cm


def test_fetch_pivots_ok():
    from src.agro.backend_client import fetch_pivots
    data = [{'id': 'p1', 'lat': -22.5, 'lng': -47.5}]
    with patch('urllib.request.urlopen', return_value=_make_urlopen_ctx(data)):
        result = fetch_pivots()
    assert result == data


def test_fetch_pivots_status_nao_200_retorna_vazio(capsys):
    from src.agro.backend_client import fetch_pivots
    with patch('urllib.request.urlopen', return_value=_make_urlopen_ctx([], status=500)):
        result = fetch_pivots()
    assert result == []
    out = capsys.readouterr().out
    assert 'HTTP 500' in out


def test_fetch_pivots_url_error_retorna_vazio(capsys):
    from src.agro.backend_client import fetch_pivots
    with patch('urllib.request.urlopen', side_effect=urllib.error.URLError('connrefused')):
        result = fetch_pivots()
    assert result == []
    out = capsys.readouterr().out
    assert 'falhou' in out


def test_fetch_pivots_json_nao_lista_retorna_vazio():
    from src.agro.backend_client import fetch_pivots
    with patch('urllib.request.urlopen', return_value=_make_urlopen_ctx({'a': 1})):
        result = fetch_pivots()
    assert result == []


def test_fetch_geo_features_ok():
    from src.agro.backend_client import fetch_geo_features
    data = [{'id': 'rw1', 'kind': 'runway', 'coords': [[0, 0]]}]
    with patch('urllib.request.urlopen', return_value=_make_urlopen_ctx(data)):
        assert fetch_geo_features() == data


def test_fetch_geo_features_timeout_retorna_vazio():
    from src.agro.backend_client import fetch_geo_features
    with patch('urllib.request.urlopen', side_effect=TimeoutError()):
        assert fetch_geo_features() == []


def test_base_url_usa_env(monkeypatch):
    from src.agro import backend_client
    monkeypatch.setenv('BACKEND_URL', 'http://fake-host:1234/')
    assert backend_client._base_url() == 'http://fake-host:1234'
