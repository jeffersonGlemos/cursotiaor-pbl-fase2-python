"""Análise agronômica para monitoramento de soja (Glycine max)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

# (nutriente, unidade, min_ideal, max_ideal, produto, kg_por_ha_por_unidade)
LIMITES_SOJA: tuple = (
    ('N',  'mg/kg', 20.0,  50.0,  'Ureia 45%',            2.5),
    ('P',  'mg/kg', 15.0,  35.0,  'Superfosfato Simples', 3.0),
    ('K',  'mg/kg', 80.0, 150.0,  'Cloreto de Potássio',  1.8),
    ('pH', 'pH',     5.5,   6.8,  'Calcário Dolomítico',  500.0),
)


def calculate_deficiency(leituras: dict, limites: tuple) -> dict:
    deficiencias: dict = {}

    for nutriente, unit, min_val, max_val, produto, taxa_por_ha in limites:
        value = leituras.get(nutriente)
        if value is None:
            continue

        if value < min_val:
            deficit = min_val - value
            severidade = 'CRITICA' if deficit > min_val * 0.5 else 'MODERADA'
            deficiencias[nutriente] = {
                'value': value,
                'min_ideal': min_val,
                'max_ideal': max_val,
                'deficit': round(deficit, 2),
                'severidade': severidade,
                'unit': unit,
                'produto': produto,
                'taxa_por_ha': taxa_por_ha,
            }
        elif value > max_val:
            deficiencias[nutriente] = {
                'value': value,
                'min_ideal': min_val,
                'max_ideal': max_val,
                'excesso': round(value - max_val, 2),
                'severidade': 'EXCESSO',
                'unit': unit,
                'produto': None,
                'taxa_por_ha': 0,
            }

    return deficiencias


def recommend_fertilizer(deficiencia: dict, area_zona_ha: float) -> dict:
    recomendacoes: dict = {}

    for nutriente, info in deficiencia.items():
        if info.get('severidade') == 'EXCESSO' or info.get('produto') is None:
            continue

        total_kg = round(info['taxa_por_ha'] * area_zona_ha * (info['deficit'] / info['min_ideal']), 2)
        recomendacoes[nutriente] = {
            'produto': info['produto'],
            'quantidade_kg': total_kg,
            'area_ha': area_zona_ha,
            'severidade': info['severidade'],
        }

    return recomendacoes


def _overall_severity(deficiencia: dict) -> str:
    severidades = {d.get('severidade') for d in deficiencia.values()}
    if 'EXCESSO' in severidades:
        return 'EXCESSO'
    if 'CRITICA' in severidades:
        return 'CRITICA'
    return 'MODERADA'


def build_alert(zona: str, leituras: dict, deficiencia: dict) -> dict:
    return {
        'id': str(uuid.uuid4()),
        'zona': zona,
        'momento': datetime.now(timezone.utc).isoformat(),
        'leituras': leituras,
        'deficiencia': {k: v.get('deficit', v.get('excesso', 0)) for k, v in deficiencia.items()},
        'tipo_deficiencia': ','.join(deficiencia.keys()),
        'severidade': _overall_severity(deficiencia),
        'status': 'PENDENTE',
    }
