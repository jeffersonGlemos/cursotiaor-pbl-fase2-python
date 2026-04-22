"""Testes dos endpoints principais em src/api/routes.py (router principal).

Cobre: /alertas, /alertas/{zona}, /recomendacoes/{zona}, /aplicacoes,
/drone/despachar, /drone/status, /relatorios/exportar.
"""
from __future__ import annotations

from unittest.mock import patch

import pytest


def test_get_alertas_vazio(app_client):
    resp = app_client.get('/alertas')
    assert resp.status_code == 200
    assert resp.json() == []


def test_get_alertas_com_dois_alertas(app_client):
    from src.api import routes as routes_mod
    # Injeta alertas direto na tabela em memória
    routes_mod._alert_table.insert({'id': '1', 'zona': 'a'})
    routes_mod._alert_table.insert({'id': '2', 'zona': 'b'})
    resp = app_client.get('/alertas')
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2


def test_get_alertas_por_zona(app_client):
    from src.api import routes as routes_mod
    routes_mod._alert_table.insert({'id': '1', 'zona': 'a'})
    routes_mod._alert_table.insert({'id': '2', 'zona': 'b'})
    routes_mod._alert_table.insert({'id': '3', 'zona': 'a'})
    resp = app_client.get('/alertas/a')
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    assert all(a['zona'] == 'a' for a in data)


def test_get_recomendacoes_sem_leituras(app_client):
    resp = app_client.get('/recomendacoes/a')
    assert resp.status_code == 200
    data = resp.json()
    assert 'Sem leituras recentes' in data['mensagem']
    assert data['recomendacoes'] == {}


def test_get_recomendacoes_com_leitura_deficiente(app_client):
    from src.api import routes as routes_mod
    routes_mod._alert_table.insert({
        'id': '1', 'zona': 'a',
        'leituras': {'N': 5, 'P': 20, 'K': 100, 'pH': 6.0},
    })
    resp = app_client.get('/recomendacoes/a')
    assert resp.status_code == 200
    data = resp.json()
    assert 'N' in data['recomendacoes']
    assert data['area_ha'] == 15.0


def test_post_aplicacoes_sucesso(app_client, oracle_mock):
    body = {
        'zona': 'a',
        'produto': 'Ureia 45%',
        'quantidade_kg': 50.0,
        'aplicado_por': 'DRONE',
    }
    resp = app_client.post('/aplicacoes', json=body)
    assert resp.status_code == 200
    assert resp.json() == {'ok': True}


def test_post_aplicacoes_oracle_falha(app_client, oracle_mock):
    oracle_mock.cursor.execute.side_effect = RuntimeError('ORA-00001')
    body = {
        'zona': 'a',
        'produto': 'Ureia 45%',
        'quantidade_kg': 50.0,
    }
    resp = app_client.post('/aplicacoes', json=body)
    assert resp.status_code == 500


def test_drone_status_inicio_nao_ativo(app_client):
    resp = app_client.get('/drone/status')
    assert resp.status_code == 200
    assert resp.json() == {'ativo': False}


def test_drone_despachar_sem_pista(app_client, oracle_mock):
    with patch('src.agro.backend_client.fetch_pivots',
               return_value=[{'id': 'p1', 'lat': -22.5, 'lng': -47.5, 'radiusM': 300}]), \
         patch('src.agro.backend_client.fetch_geo_features', return_value=[]):
        resp = app_client.post('/drone/despachar', json={'id_zona': 'p1'})
        assert resp.status_code == 412


def test_drone_despachar_pivo_inexistente(app_client, oracle_mock):
    with patch('src.agro.backend_client.fetch_pivots', return_value=[]), \
         patch('src.agro.backend_client.fetch_geo_features', return_value=[
             {'id': 'rw1', 'kind': 'runway', 'coords': [[-47.5, -22.5]]},
         ]):
        resp = app_client.post('/drone/despachar', json={'id_zona': 'inexistente'})
        assert resp.status_code == 404


def test_drone_despachar_caminho_feliz(app_client, oracle_mock):
    # Oracle retorna id via `cur.var(int).getvalue()`
    # MagicMock já retorna outro MagicMock quando chamamos .var(int),
    # e .getvalue() retorna MagicMock; precisamos ajustar.
    from unittest.mock import MagicMock
    id_var = MagicMock()
    id_var.getvalue.return_value = [42]
    oracle_mock.cursor.var.return_value = id_var

    with patch('src.agro.backend_client.fetch_pivots',
               return_value=[{'id': 'p1', 'lat': -22.5, 'lng': -47.5, 'radiusM': 300}]), \
         patch('src.agro.backend_client.fetch_geo_features', return_value=[
             {'id': 'rw1', 'kind': 'runway', 'coords': [[-47.5, -22.5], [-47.49, -22.49]]},
         ]), \
         patch('src.drone.simulator.dispatch_drone') as mock_dispatch:
        mock_dispatch.return_value = MagicMock()
        resp = app_client.post('/drone/despachar', json={'id_zona': 'p1', 'cargo': 'Ureia'})
        assert resp.status_code == 200
        data = resp.json()
        assert data['ok'] is True
        assert data['zona'] == 'p1'
        assert data['pista'] == 'rw1'
        assert data['legs'] > 0

    # limpa lock para não afetar próximos testes
    from src.api import routes as routes_mod
    if routes_mod._drone_lock.locked():
        routes_mod._drone_lock.release()


def test_drone_despachar_lock_tomado(app_client, oracle_mock):
    from src.api import routes as routes_mod
    routes_mod._drone_lock.acquire(blocking=False)
    try:
        resp = app_client.post('/drone/despachar', json={'id_zona': 'p1'})
        assert resp.status_code == 409
    finally:
        routes_mod._drone_lock.release()


def test_get_relatorios_exportar(app_client, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from src.api import routes as routes_mod
    routes_mod._alert_table.insert({'id': '1', 'zona': 'a'})

    resp = app_client.get('/relatorios/exportar')
    assert resp.status_code == 200
    data = resp.json()
    assert data['total_alertas'] >= 1
    assert data['arquivo_json'].startswith('reports/alertas_')
    assert data['arquivo_txt'].startswith('reports/aplicacoes_')
    # arquivos devem existir
    assert (tmp_path / data['arquivo_json']).exists()
    assert (tmp_path / data['arquivo_txt']).exists()


def test_create_drone_mission_oracle_fora_retorna_none(oracle_mock):
    from src.api.routes import _create_drone_mission
    oracle_mock.cursor.execute.side_effect = RuntimeError('ORA')
    assert _create_drone_mission('a', None, 'Ureia') is None


def test_complete_drone_mission_id_zero_noop(oracle_mock):
    from src.api.routes import _complete_drone_mission
    # Com id_missao falsy não executa nada
    _complete_drone_mission(0, 'a', 'Ureia', None)
    # Não deve ter chamado execute
    oracle_mock.cursor.execute.assert_not_called()


def test_complete_drone_mission_oracle_fora_silencioso(oracle_mock):
    from src.api.routes import _complete_drone_mission
    oracle_mock.cursor.execute.side_effect = RuntimeError('ORA')
    # Não deve propagar
    _complete_drone_mission(1, 'a', 'Ureia', None)


def test_create_drone_mission_oracle_ok(oracle_mock):
    from unittest.mock import MagicMock
    from src.api.routes import _create_drone_mission
    id_var = MagicMock()
    id_var.getvalue.return_value = [99]
    oracle_mock.cursor.var.return_value = id_var
    assert _create_drone_mission('a', None, 'Ureia') == 99


def test_complete_drone_mission_ok(oracle_mock):
    from src.api.routes import _complete_drone_mission
    _complete_drone_mission(1, 'a', 'Ureia', 42)
    # executa duas queries (UPDATE + INSERT)
    assert oracle_mock.cursor.execute.call_count == 2

    calls = oracle_mock.cursor.execute.call_args_list
    # 1ª chamada — UPDATE missoes_drone SET status='POUSADO' WHERE id=:id
    sql1, binds1 = calls[0][0]
    assert 'UPDATE missoes_drone' in sql1
    assert "status = 'POUSADO'" in sql1
    assert 'WHERE id = :id' in sql1
    assert binds1 == {'id': 1}

    # 2ª chamada — INSERT INTO aplicacoes_fertilizante
    sql2, binds2 = calls[1][0]
    assert 'INSERT INTO aplicacoes_fertilizante' in sql2
    assert "'DRONE'" in sql2  # aplicado_por vem hardcoded na query
    assert binds2 == {
        'zona': 'a',
        'id_alerta': 42,
        'id_missao': 1,
        'produto': 'Ureia',
        'qty': 50.0,
    }
    # commit chamado
    oracle_mock.connection.commit.assert_called()
