"""Testes CRUD para src/api/producao.py — endpoints POST/GET/DELETE + seed."""
from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest


def _setup_id_var(oracle_mock, new_id: int):
    var = MagicMock()
    var.getvalue.return_value = [new_id]
    oracle_mock.cursor.var.return_value = var


def test_post_producao_sucesso(app_client, oracle_mock):
    _setup_id_var(oracle_mock, 77)
    body = {
        'ano': 2024,
        'estado': 'sp',
        'regiao': 'Sudeste',
        'producao_mil_ton': 1000.5,
        'produtividade_kg_ha': 3500.0,
        'categoria_produtividade': 'Alta',
    }
    resp = app_client.post('/producao', json=body)
    assert resp.status_code == 201
    data = resp.json()
    assert data['id'] == 77
    assert data['estado'] == 'SP'


def test_post_producao_oracle_falha(app_client, oracle_mock):
    oracle_mock.cursor.execute.side_effect = RuntimeError('ORA-00001')
    body = {
        'ano': 2024,
        'estado': 'sp',
        'regiao': 'Sudeste',
        'producao_mil_ton': 1000.5,
        'produtividade_kg_ha': 3500.0,
        'categoria_produtividade': 'Alta',
    }
    resp = app_client.post('/producao', json=body)
    assert resp.status_code == 500


def test_get_producao_lista(app_client, oracle_mock):
    oracle_mock.cursor.fetchall.return_value = [
        (1, 2020, 'MT', 'Centro-Oeste', 30000.0, 3800.0, 'Alta'),
        (2, 2021, 'PR', 'Sul', 20000.0, 3500.0, 'Média'),
    ]
    resp = app_client.get('/producao')
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    assert data[0]['estado'] == 'MT'


def test_get_producao_filtro_estado_e_ano(app_client, oracle_mock):
    oracle_mock.cursor.fetchall.return_value = [
        (5, 2023, 'SP', 'Sudeste', 5000.0, 3200.0, 'Alta'),
    ]
    resp = app_client.get('/producao', params={'estado': 'sp', 'ano': 2023})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    # Confere que a SQL foi montada com bind estado
    call_args = oracle_mock.cursor.execute.call_args
    sql = call_args[0][0]
    binds = call_args[0][1]
    assert 'estado = :estado' in sql
    assert 'ano = :ano' in sql
    assert binds == {'estado': 'SP', 'ano': 2023}


def test_get_producao_by_id_encontrado(app_client, oracle_mock):
    oracle_mock.cursor.fetchone.return_value = (
        10, 2022, 'RS', 'Sul', 15000.0, 3400.0, 'Média',
    )
    resp = app_client.get('/producao/10')
    assert resp.status_code == 200
    data = resp.json()
    assert data['id'] == 10
    assert data['estado'] == 'RS'


def test_get_producao_by_id_nao_encontrado(app_client, oracle_mock):
    oracle_mock.cursor.fetchone.return_value = None
    resp = app_client.get('/producao/9999')
    assert resp.status_code == 404


def test_get_producao_by_id_oracle_fora(app_client, oracle_mock):
    oracle_mock.cursor.execute.side_effect = RuntimeError('ORA')
    resp = app_client.get('/producao/1')
    assert resp.status_code == 500


def test_delete_producao_sucesso(app_client, oracle_mock):
    oracle_mock.cursor.rowcount = 1
    resp = app_client.delete('/producao/5')
    assert resp.status_code == 204


def test_delete_producao_nao_encontrado(app_client, oracle_mock):
    oracle_mock.cursor.rowcount = 0
    resp = app_client.delete('/producao/999')
    assert resp.status_code == 404


def test_delete_producao_oracle_fora(app_client, oracle_mock):
    oracle_mock.cursor.execute.side_effect = RuntimeError('ORA')
    resp = app_client.delete('/producao/1')
    assert resp.status_code == 500


def test_get_producao_oracle_fora(app_client, oracle_mock):
    oracle_mock.cursor.execute.side_effect = RuntimeError('ORA-00942')
    resp = app_client.get('/producao')
    assert resp.status_code == 500


def test_seed_from_json_arquivo_ausente(monkeypatch):
    from src.api.producao import seed_from_json
    monkeypatch.setenv('SOJA_DATA_PATH', '/tmp/inexistente_xyz_12345.json')
    result = seed_from_json()
    assert result['ok'] is False
    assert 'não encontrado' in result['error']


def test_seed_from_json_tabela_ja_populada_sem_force(tmp_path, monkeypatch, oracle_mock):
    from src.api.producao import seed_from_json
    arquivo = tmp_path / 'soja.json'
    arquivo.write_text(json.dumps([
        {'ano': 2020, 'estado': 'MT', 'regiao': 'Centro-Oeste',
         'producao_mil_ton': 1000, 'produtividade_kg_ha': 3500,
         'categoria_produtividade': 'Alta'}
    ]), encoding='utf-8')
    monkeypatch.setenv('SOJA_DATA_PATH', str(arquivo))
    oracle_mock.cursor.fetchone.return_value = (5,)  # 5 registros existem

    result = seed_from_json(force=False)
    assert result['ok'] is True
    assert result['skipped'] is True
    assert result['existing'] == 5


def test_seed_from_json_tabela_vazia_insere(tmp_path, monkeypatch, oracle_mock):
    from src.api.producao import seed_from_json
    arquivo = tmp_path / 'soja.json'
    registros = [
        {'ano': 2020, 'estado': 'MT', 'regiao': 'Centro-Oeste',
         'producao_mil_ton': 1000, 'produtividade_kg_ha': 3500,
         'categoria_produtividade': 'Alta'},
        {'ano': 2021, 'estado': 'PR', 'regiao': 'Sul',
         'producao_mil_ton': 900, 'produtividade_kg_ha': 3300,
         'categoria_produtividade': 'Média'},
    ]
    arquivo.write_text(json.dumps(registros), encoding='utf-8')
    monkeypatch.setenv('SOJA_DATA_PATH', str(arquivo))
    oracle_mock.cursor.fetchone.return_value = (0,)  # tabela vazia

    result = seed_from_json()
    assert result['ok'] is True
    assert result['inserted'] == 2
    oracle_mock.cursor.executemany.assert_called_once()

    # Fortificação: confere EXATAMENTE o SQL e a lista de dicts passada.
    sql_arg, rows_arg = oracle_mock.cursor.executemany.call_args[0]
    assert 'INSERT INTO producao_soja' in sql_arg
    # seis campos explícitos no VALUES
    assert ':ano' in sql_arg and ':estado' in sql_arg and ':regiao' in sql_arg
    assert ':producao_mil_ton' in sql_arg and ':produtividade_kg_ha' in sql_arg
    assert ':categoria_produtividade' in sql_arg
    # Lista de dicts recebida bate campo a campo
    assert rows_arg == [
        {'ano': 2020, 'estado': 'MT', 'regiao': 'Centro-Oeste',
         'producao_mil_ton': 1000.0, 'produtividade_kg_ha': 3500.0,
         'categoria_produtividade': 'Alta'},
        {'ano': 2021, 'estado': 'PR', 'regiao': 'Sul',
         'producao_mil_ton': 900.0, 'produtividade_kg_ha': 3300.0,
         'categoria_produtividade': 'Média'},
    ]
    # Todo valor numérico é float (a seed coage) — proteção contra regressão
    for row in rows_arg:
        assert isinstance(row['producao_mil_ton'], float)
        assert isinstance(row['produtividade_kg_ha'], float)
        assert isinstance(row['ano'], int)


def test_seed_from_json_force_deleta_antes(tmp_path, monkeypatch, oracle_mock):
    from src.api.producao import seed_from_json
    arquivo = tmp_path / 'soja.json'
    arquivo.write_text(json.dumps([
        {'ano': 2020, 'estado': 'MT', 'regiao': 'Centro-Oeste',
         'producao_mil_ton': 1000, 'produtividade_kg_ha': 3500,
         'categoria_produtividade': 'Alta'}
    ]), encoding='utf-8')
    monkeypatch.setenv('SOJA_DATA_PATH', str(arquivo))
    oracle_mock.cursor.fetchone.return_value = (3,)  # tabela tinha dados

    result = seed_from_json(force=True)
    assert result['ok'] is True
    # Deve ter executado DELETE + executemany
    calls = [c[0][0] for c in oracle_mock.cursor.execute.call_args_list]
    assert any('DELETE' in c for c in calls)


def test_endpoint_seed_chama_seed_from_json(app_client, tmp_path, monkeypatch, oracle_mock):
    arquivo = tmp_path / 'soja.json'
    arquivo.write_text(json.dumps([
        {'ano': 2020, 'estado': 'MT', 'regiao': 'Centro-Oeste',
         'producao_mil_ton': 1000, 'produtividade_kg_ha': 3500,
         'categoria_produtividade': 'Alta'}
    ]), encoding='utf-8')
    monkeypatch.setenv('SOJA_DATA_PATH', str(arquivo))
    oracle_mock.cursor.fetchone.return_value = (0,)

    resp = app_client.post('/producao/seed')
    assert resp.status_code == 200
    assert resp.json()['ok'] is True
