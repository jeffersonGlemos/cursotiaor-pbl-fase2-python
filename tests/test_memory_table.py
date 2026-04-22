"""Testes para src/agro/memory_table.py — AlertMemoryTable."""
from __future__ import annotations

from src.agro.memory_table import AlertMemoryTable


def test_insert_um_registro_aparece_em_query_all_com_timestamp(alert_table):
    alert_table.insert({'id': '1', 'zona': 'a'})
    todos = alert_table.query_all()
    assert len(todos) == 1
    assert todos[0]['id'] == '1'
    assert '_inserido_em' in todos[0]


def test_buffer_circular_mantem_apenas_ultimos_n():
    tabela = AlertMemoryTable(max_size=3)
    for i in range(10):
        tabela.insert({'id': str(i), 'zona': 'a'})
    ids = [r['id'] for r in tabela.query_all()]
    assert ids == ['7', '8', '9']


def test_query_by_zone_filtra_corretamente(alert_table):
    alert_table.insert({'id': '1', 'zona': 'a'})
    alert_table.insert({'id': '2', 'zona': 'b'})
    alert_table.insert({'id': '3', 'zona': 'a'})

    zona_a = alert_table.query_by_zone('a')
    assert [r['id'] for r in zona_a] == ['1', '3']
    assert all(r['zona'] == 'a' for r in zona_a)


def test_alerta_sem_zona_nao_aparece_em_query_by_zone(alert_table):
    alert_table.insert({'id': '1'})  # sem `zona`
    alert_table.insert({'id': '2', 'zona': 'a'})
    assert [r['id'] for r in alert_table.query_by_zone('a')] == ['2']


def test_multiplas_insercoes_mantem_ordem(alert_table):
    for i in range(5):
        alert_table.insert({'id': f'r{i}', 'zona': 'a'})
    ids = [r['id'] for r in alert_table.query_all()]
    assert ids == ['r0', 'r1', 'r2', 'r3', 'r4']
