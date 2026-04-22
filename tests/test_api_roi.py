"""Testes para src/api/roi.py — /roi."""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.roi import router


def _client():
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_roi_combinando_3_consultas(oracle_mock):
    # 3 execute() calls devem retornar listas distintas em sequência:
    fetchall_seq = [
        [('a', 3, 150.0), ('b', 2, 100.0)],   # aplicações
        [('a', 5, 2)],                        # alertas (só zona a)
        [('a', 55.0, 28.0, 0.75, 120)],       # histórico (só pivô a)
    ]
    oracle_mock.cursor.fetchall.side_effect = fetchall_seq

    resp = _client().get('/roi')
    assert resp.status_code == 200
    data = resp.json()
    # zonas uniq sorted: a, b
    assert [d['zona'] for d in data] == ['a', 'b']
    a = next(d for d in data if d['zona'] == 'a')
    assert a['aplicacoes'] == {'n_aplicacoes': 3, 'kg_total': 150.0}
    assert a['alertas'] == {'n_alertas': 5, 'pendentes': 2}
    assert a['historico']['umidade_media'] == 55.0
    assert a['historico']['fracao_bomba_ligada'] == 0.75
    assert a['historico']['leituras'] == 120

    b = next(d for d in data if d['zona'] == 'b')
    # Zona b sem alertas/histórico — defaults
    assert b['alertas'] == {'n_alertas': 0, 'pendentes': 0}
    assert b['historico']['leituras'] == 0
    assert b['historico']['umidade_media'] is None


def test_roi_vazio(oracle_mock):
    oracle_mock.cursor.fetchall.return_value = []
    resp = _client().get('/roi')
    assert resp.status_code == 200
    assert resp.json() == []


def test_roi_oracle_fora(oracle_mock):
    oracle_mock.cursor.execute.side_effect = RuntimeError('ORA-00942')
    resp = _client().get('/roi')
    assert resp.status_code == 500


@pytest.mark.parametrize(
    'days_entrada,days_esperado',
    [
        (9999, 365),   # clamp superior
        (1000, 365),   # clamp superior
        (365,  365),   # borda alta
        (30,   30),    # default (identidade)
        (1,    1),     # borda baixa
        (0,    1),     # clamp inferior (max(1, min(0, 365)))
        (-10,  1),     # clamp inferior
    ],
)
def test_roi_days_clampado(oracle_mock, days_entrada, days_esperado):
    oracle_mock.cursor.fetchall.return_value = []
    resp = _client().get('/roi', params={'days': days_entrada})
    assert resp.status_code == 200

    # Verifica que TODOS os execute() recebem o days clampado como bind
    assert oracle_mock.cursor.execute.call_count >= 1
    for call in oracle_mock.cursor.execute.call_args_list:
        binds = call[0][1]
        assert binds == {'days': days_esperado}


def test_roi_pendentes_null_vira_zero(oracle_mock):
    oracle_mock.cursor.fetchall.side_effect = [
        [],
        [('a', 5, None)],
        [],
    ]
    resp = _client().get('/roi')
    data = resp.json()
    a = next(d for d in data if d['zona'] == 'a')
    assert a['alertas']['pendentes'] == 0
