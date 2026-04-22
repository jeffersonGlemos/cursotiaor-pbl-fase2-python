"""Testes para src/agro/snapshots.py."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from src.agro.snapshots import _bool_to_int, _insert_snapshot, take_snapshot_now


@pytest.mark.parametrize(
    'entrada,esperado',
    [
        (True,  1),
        (False, 0),
        (None,  None),
        (1,     1),
        (0,     0),
    ],
)
def test_bool_to_int(entrada, esperado):
    resultado = _bool_to_int(entrada)
    assert resultado == esperado
    # Preserva None (não colapsa em 0) e colapsa todos os demais para int.
    if entrada is None:
        assert resultado is None
    else:
        assert isinstance(resultado, int)


def test_insert_snapshot_lista_vazia_retorna_zero(oracle_mock):
    assert _insert_snapshot([]) == 0
    oracle_mock.cursor.executemany.assert_not_called()


def test_insert_snapshot_pivos_sem_id_filtrados(oracle_mock):
    pivots = [
        {'humidity': 50},  # sem id — ignorado
        {'id': 'p1', 'humidity': 55.5, 'temp': 28.0, 'ph': 6.5,
         'n': True, 'p': False, 'k': True, 'pumpState': 'ON'},
    ]
    inserted = _insert_snapshot(pivots)
    assert inserted == 1
    oracle_mock.cursor.executemany.assert_called_once()
    # inspeciona rows passadas
    rows_arg = oracle_mock.cursor.executemany.call_args[0][1]
    assert len(rows_arg) == 1
    assert rows_arg[0]['id_pivo'] == 'p1'
    assert rows_arg[0]['n'] == 1
    assert rows_arg[0]['p'] == 0


def test_insert_snapshot_dois_pivos(oracle_mock):
    pivots = [
        {'id': 'p1', 'humidity': 50, 'temp': 25, 'ph': 6, 'n': True,
         'p': True, 'k': False, 'pumpState': 'ON'},
        {'id': 'p2', 'humidity': 60, 'temp': 26, 'ph': 7, 'n': False,
         'p': False, 'k': False, 'pumpState': 'OFF'},
    ]
    assert _insert_snapshot(pivots) == 2


def test_take_snapshot_now_sem_pivos():
    with patch('src.agro.snapshots.fetch_pivots', return_value=[]):
        result = take_snapshot_now()
    assert result['ok'] is False
    assert result['inserted'] == 0
    assert 'backend indisponível' in result['error']


def test_take_snapshot_now_com_pivos_ok(oracle_mock):
    pivots = [
        {'id': 'p1', 'humidity': 50, 'temp': 25, 'ph': 6.5,
         'n': 1, 'p': 0, 'k': 1, 'pumpState': 'ON'}
    ]
    with patch('src.agro.snapshots.fetch_pivots', return_value=pivots):
        result = take_snapshot_now()
    assert result['ok'] is True
    assert result['inserted'] == 1
    assert result['fetched'] == 1


def test_take_snapshot_now_oracle_fora(oracle_mock):
    pivots = [{'id': 'p1', 'humidity': 50}]
    oracle_mock.cursor.executemany.side_effect = RuntimeError('ORA-00001')
    with patch('src.agro.snapshots.fetch_pivots', return_value=pivots):
        result = take_snapshot_now()
    assert result['ok'] is False
    assert 'Erro Oracle' in result['error']
