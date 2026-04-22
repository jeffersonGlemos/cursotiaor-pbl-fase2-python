"""Testes para src/agro/backend_client.py — find_pivot e first_runway puros."""
from __future__ import annotations

from src.agro.backend_client import find_pivot, first_runway


def test_find_pivot_encontra_por_id():
    pivots = [
        {'id': 'p1', 'lat': 1.0},
        {'id': 'p2', 'lat': 2.0},
    ]
    p = find_pivot(pivots, 'p2')
    assert p is not None
    assert p['lat'] == 2.0


def test_find_pivot_retorna_none_se_lista_vazia():
    assert find_pivot([], 'p1') is None


def test_find_pivot_retorna_none_se_sem_match():
    pivots = [{'id': 'p1'}, {'id': 'p2'}]
    assert find_pivot(pivots, 'p99') is None


def test_first_runway_escolhe_primeira_linestring_com_coords():
    features = [
        {'id': 'f1', 'kind': 'zone', 'coords': [[0, 0], [1, 1]]},
        {'id': 'f2', 'kind': 'runway', 'coords': [[0, 0], [1, 1]]},
        {'id': 'f3', 'kind': 'runway', 'coords': [[2, 2], [3, 3]]},
    ]
    assert first_runway(features)['id'] == 'f2'


def test_first_runway_ignora_sem_coords_ou_tipo_diferente():
    features = [
        {'id': 'zone1', 'kind': 'zone', 'coords': [[0, 0]]},
        {'id': 'rw-empty', 'kind': 'runway'},  # sem coords
        {'id': 'rw-null-coords', 'kind': 'runway', 'coords': None},
    ]
    assert first_runway(features) is None
