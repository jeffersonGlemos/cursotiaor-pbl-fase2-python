"""Testes para src/api/producao.py — estatisticas() e ProducaoBody."""
from __future__ import annotations

import pytest

from src.api.producao import ProducaoBody, estatisticas


def test_estatisticas_com_tres_linhas(oracle_mock):
    oracle_mock.cursor.fetchall.return_value = [
        (1000.0, 'Alta'),
        (2000.0, 'Média'),
        (3000.0, 'Alta'),
    ]
    stats = estatisticas()
    assert stats['total'] == 3
    p = stats['producao_mil_ton']
    assert p['media'] == 2000.0
    assert p['mediana'] == 2000.0
    assert p['min'] == 1000.0
    assert p['max'] == 3000.0
    assert p['amplitude'] == 2000.0
    assert stats['categoria_produtividade'] == {'Alta': 2, 'Média': 1}


def test_estatisticas_tabela_vazia_retorna_total_zero(oracle_mock):
    oracle_mock.cursor.fetchall.return_value = []
    stats = estatisticas()
    assert stats == {'total': 0}


def test_producao_body_uppercase_estado():
    body = ProducaoBody(
        ano=2024,
        estado='sp',
        regiao='Sudeste',
        producao_mil_ton=1234.5,
        produtividade_kg_ha=3800.0,
        categoria_produtividade='Alta',
    )
    assert body.estado == 'SP'


def test_producao_body_rejeita_regiao_invalida():
    with pytest.raises(Exception):
        ProducaoBody(
            ano=2024,
            estado='sp',
            regiao='Inexistente',  # type: ignore[arg-type]
            producao_mil_ton=1234.5,
            produtividade_kg_ha=3800.0,
            categoria_produtividade='Alta',
        )
