"""Testes para src/drone/simulator.py — plan_mission + _offset_latlng."""
from __future__ import annotations

from src.drone.simulator import _METERS_PER_DEG_LAT, _offset_latlng, plan_mission


def test_plan_mission_retorna_15_legs_comecando_parado_terminando_pousado():
    runway_coords = [[-47.5, -22.5]]  # [lng, lat]
    pivot = {'lat': -22.49, 'lng': -47.49, 'radiusM': 500}

    legs = plan_mission(runway_coords, pivot)

    assert len(legs) == 15
    assert legs[0]['estado'] == 'PARADO'
    assert legs[-1]['estado'] == 'POUSADO'
    # leg 0 tem dur=0 (ponto inicial); todas as outras devem ter dur > 0
    for leg in legs[1:]:
        assert leg['dur'] > 0
    # sanity: altura inicial é zero, final também (pousado)
    assert legs[0]['pos'][2] == 0.0
    assert legs[-1]['pos'][2] == 0.0


def test_offset_latlng_norte_aumenta_lat_em_aproximadamente_um_grau():
    # 111_320 m ao norte ≈ 1 grau de latitude (aproximação flat-earth)
    lat_orig, lng_orig = 0.0, 0.0
    lat_novo, lng_novo = _offset_latlng(lat_orig, lng_orig, _METERS_PER_DEG_LAT, 0)
    assert lat_novo == 1.0
    # deslocamento leste é zero → lng inalterado
    assert lng_novo == 0.0
