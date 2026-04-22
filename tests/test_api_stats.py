"""Testes para o stats_router em src/api/routes.py.

Usa o fixture `oracle_mock` para substituir `get_oracle_connection` por um
MagicMock e o `app_client` (TestClient FastAPI sem lifespan) para bater nos
endpoints /estatisticas/*.
"""
from __future__ import annotations


def test_resumo_com_cinco_valores_media_mediana_min_max(app_client, oracle_mock):
    # 5 valores -> media=30, mediana=30, min=10, max=50
    oracle_mock.cursor.fetchall.return_value = [
        (10,), (20,), (30,), (40,), (50,)
    ]
    resp = app_client.get('/estatisticas/resumo')
    assert resp.status_code == 200
    data = resp.json()
    assert data['media'] == 30.0
    assert data['mediana'] == 30.0
    assert data['min'] == 10.0
    assert data['max'] == 50.0
    # sanity: q1 < mediana < q3
    assert data['q1'] <= data['mediana'] <= data['q3']


def test_por_estado_retorna_lista_ordenada_desc(app_client, oracle_mock):
    # A query SQL já faz ORDER BY SUM(...) DESC — aqui só precisamos que o
    # endpoint traduza corretamente os tuples para dicts.
    oracle_mock.cursor.fetchall.return_value = [
        ('MT', 10000.0),
        ('PR', 8000.0),
        ('RS', 6000.0),
    ]
    resp = app_client.get('/estatisticas/por-estado')
    assert resp.status_code == 200
    data = resp.json()
    assert data == [
        {'estado': 'MT', 'producao_mil_ton': 10000.0},
        {'estado': 'PR', 'producao_mil_ton': 8000.0},
        {'estado': 'RS', 'producao_mil_ton': 6000.0},
    ]


def test_por_ano_retorna_lista_em_ordem_de_ano(app_client, oracle_mock):
    oracle_mock.cursor.fetchall.return_value = [
        (2020, 1000.5),
        (2021, 1200.0),
        (2022, 1100.25),
    ]
    resp = app_client.get('/estatisticas/por-ano')
    assert resp.status_code == 200
    data = resp.json()
    assert [item['ano'] for item in data] == [2020, 2021, 2022]
    assert data[0]['producao_mil_ton'] == 1000.5


def test_distribuicao_produtividade_retorna_categorias_com_contagem(app_client, oracle_mock):
    oracle_mock.cursor.fetchall.return_value = [
        ('Alta', 25),
        ('Média', 18),
        ('Muito Alta', 12),
        ('Baixa', 5),
    ]
    resp = app_client.get('/estatisticas/distribuicao-produtividade')
    assert resp.status_code == 200
    data = resp.json()
    assert {d['categoria'] for d in data} == {'Alta', 'Média', 'Muito Alta', 'Baixa'}
    total = sum(d['contagem'] for d in data)
    assert total == 60


def test_oracle_fora_retorna_vazio(app_client, oracle_mock):
    # Simula erro em qualquer query: o endpoint cai no except Exception e
    # devolve {} para /resumo e [] para os demais.
    oracle_mock.cursor.execute.side_effect = RuntimeError('ORA-00942: table or view does not exist')

    assert app_client.get('/estatisticas/resumo').json() == {}
    assert app_client.get('/estatisticas/por-estado').json() == []
    assert app_client.get('/estatisticas/por-ano').json() == []
    assert app_client.get('/estatisticas/distribuicao-produtividade').json() == []
