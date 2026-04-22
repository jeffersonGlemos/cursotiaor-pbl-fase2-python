"""Testes para src/api/history.py — /historico e /historico/snapshot."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from src.api.history import _parse_since, _row_to_dict, listar


@pytest.mark.parametrize(
    'entrada,esperado_segundos',
    [
        (None,    30 * 86400),   # default 30 dias
        ('30m',   1800),
        ('12h',   43200),
        ('2d',    172800),
        ('45s',   45),
        ('0d',    0),             # zero é válido (limite inferior)
        ('999d',  999 * 86400),   # sem overflow em int grande
        ('1S',    1),             # case-insensitive (regex usa .lower())
        ('10H',   36000),
    ],
)
def test_parse_since_valido(entrada, esperado_segundos):
    td = _parse_since(entrada)
    assert isinstance(td, timedelta)
    assert td == timedelta(seconds=esperado_segundos)
    assert int(td.total_seconds()) == esperado_segundos


def test_parse_since_invalido_lanca_400():
    with pytest.raises(HTTPException) as exc_info:
        _parse_since('xyz')
    assert exc_info.value.status_code == 400


def test_row_to_dict_com_datetime():
    ts = datetime(2024, 1, 15, 10, 30, tzinfo=timezone.utc)
    row = (1, 'p1', 55.5, 28.3, 6.5, 1, 0, 1, 'ON', ts)
    d = _row_to_dict(row)
    assert d == {
        'id': 1,
        'id_pivo': 'p1',
        'umidade': 55.5,
        'temperatura': 28.3,
        'ph': 6.5,
        'n': 1,
        'p': 0,
        'k': 1,
        'estado_bomba': 'ON',
        'capturado_em': ts.isoformat(),
    }


def test_row_to_dict_com_nulos():
    row = (2, 'p2', None, None, None, None, None, None, 'OFF', '2024-01-01')
    d = _row_to_dict(row)
    assert d['umidade'] is None
    assert d['n'] is None
    assert d['capturado_em'] == '2024-01-01'


def test_get_historico_retorna_lista(app_client, oracle_mock):
    ts = datetime(2024, 1, 1, 12, 0, tzinfo=timezone.utc)
    oracle_mock.cursor.fetchall.return_value = [
        (1, 'p1', 55.5, 28.3, 6.5, 1, 0, 1, 'ON', ts),
        (2, 'p2', 60.0, 29.0, 6.8, 0, 1, 0, 'OFF', ts),
    ]
    # Aplicar o router manualmente via TestClient
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from src.api.history import router
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    resp = client.get('/historico')
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    assert data[0]['id_pivo'] == 'p1'
    assert data[0]['umidade'] == 55.5


def test_get_historico_com_pivot_id_filter(oracle_mock):
    oracle_mock.cursor.fetchall.return_value = []
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from src.api.history import router
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    resp = client.get('/historico', params={'pivotId': 'p1', 'since': '7d'})
    assert resp.status_code == 200
    assert resp.json() == []
    # confere bind id_pivo presente
    sql, binds = oracle_mock.cursor.execute.call_args[0]
    assert 'id_pivo = :id_pivo' in sql
    assert binds['id_pivo'] == 'p1'


def test_get_historico_oracle_fora(oracle_mock):
    oracle_mock.cursor.execute.side_effect = RuntimeError('ORA')
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from src.api.history import router
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    resp = client.get('/historico')
    assert resp.status_code == 500


def test_get_historico_since_invalido(oracle_mock):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from src.api.history import router
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    resp = client.get('/historico', params={'since': 'abc'})
    assert resp.status_code == 400


def test_post_historico_snapshot(oracle_mock):
    fake_result = {'ok': True, 'inserted': 3, 'fetched': 3}
    with patch('src.api.history.take_snapshot_now', return_value=fake_result):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from src.api.history import router
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)

        resp = client.post('/historico/snapshot')
        assert resp.status_code == 200
        assert resp.json() == fake_result
