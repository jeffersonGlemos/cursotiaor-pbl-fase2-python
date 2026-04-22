"""Testes para src/agro/analysis.py — lógica agronômica pura."""
from __future__ import annotations

import re
import uuid

import pytest

from src.agro.analysis import (
    LIMITES_SOJA,
    build_alert,
    calculate_deficiency,
    recommend_fertilizer,
)


ISO_RE = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}')


def test_leitura_dentro_da_faixa_nao_gera_deficiencia():
    leituras = {'N': 30, 'P': 20, 'K': 100, 'pH': 6.0}
    assert calculate_deficiency(leituras, LIMITES_SOJA) == {}


@pytest.mark.parametrize(
    'n_val,esperado_severidade,esperado_deficit',
    [
        # N_min=20.0 ; CRITICA quando deficit > min*0.5 (i.e., > 10)
        (0.0,  'CRITICA',  20.0),   # valor 0 → déficit máximo
        (5.0,  'CRITICA',  15.0),   # deficit=15, min*0.5=10 → 15 > 10 → CRITICA
        (9.0,  'CRITICA',  11.0),   # deficit=11 > 10 → CRITICA
        (10.0, 'MODERADA', 10.0),   # BORDA: deficit==10, 10 > 10 é False → MODERADA
                                    #        (se src usasse >=, seria CRITICA — ver nota)
        (11.0, 'MODERADA', 9.0),    # deficit=9 < 10 → MODERADA
        (18.0, 'MODERADA', 2.0),
        (19.9, 'MODERADA', 0.1),
        (20.0, None,       None),   # na fronteira: 20 < 20 False → sem deficiência
    ],
)
def test_severidade_n_cobre_bordas(n_val, esperado_severidade, esperado_deficit):
    leituras = {'N': n_val}
    deficiencia = calculate_deficiency(leituras, LIMITES_SOJA)
    if esperado_severidade is None:
        assert 'N' not in deficiencia
        return
    assert deficiencia['N']['severidade'] == esperado_severidade
    assert deficiencia['N']['deficit'] == pytest.approx(esperado_deficit, abs=0.01)
    assert deficiencia['N']['produto'] == 'Ureia 45%'
    assert deficiencia['N']['min_ideal'] == 20.0


def test_ph_acima_do_maximo_gera_excesso_sem_produto():
    # pH max=6.8 → pH=7.5 → EXCESSO
    leituras = {'pH': 7.5}
    deficiencia = calculate_deficiency(leituras, LIMITES_SOJA)
    assert deficiencia['pH']['severidade'] == 'EXCESSO'
    assert deficiencia['pH']['produto'] is None
    assert deficiencia['pH']['excesso'] == pytest.approx(0.7, abs=0.01)


def test_recommend_fertilizer_uma_entrada_por_nutriente_faltante():
    # 3 nutrientes em deficit (N, P, K)
    leituras = {'N': 5, 'P': 5, 'K': 30, 'pH': 6.0}
    deficiencia = calculate_deficiency(leituras, LIMITES_SOJA)
    recomendacoes = recommend_fertilizer(deficiencia, area_zona_ha=10.0)
    assert set(recomendacoes.keys()) == {'N', 'P', 'K'}
    for nut, rec in recomendacoes.items():
        assert rec['produto']
        assert rec['quantidade_kg'] > 0
        assert rec['area_ha'] == 10.0


def test_recommend_fertilizer_ignora_excesso():
    # N deficiente + pH em excesso → só N aparece na recomendação
    leituras = {'N': 5, 'pH': 7.5}
    deficiencia = calculate_deficiency(leituras, LIMITES_SOJA)
    recomendacoes = recommend_fertilizer(deficiencia, area_zona_ha=5.0)
    assert 'N' in recomendacoes
    assert 'pH' not in recomendacoes


def test_build_alert_severidade_geral_pior_dentre_as_presentes():
    # Mistura: N CRITICA, pH EXCESSO → EXCESSO vence (per _overall_severity)
    leituras = {'N': 5, 'pH': 7.5}
    deficiencia = calculate_deficiency(leituras, LIMITES_SOJA)
    alerta = build_alert('a', leituras, deficiencia)
    assert alerta['severidade'] == 'EXCESSO'

    # Só CRITICA → CRITICA
    leituras2 = {'N': 5}
    alerta2 = build_alert('a', leituras2, calculate_deficiency(leituras2, LIMITES_SOJA))
    assert alerta2['severidade'] == 'CRITICA'


def test_build_alert_preenche_campos_estruturais():
    leituras = {'N': 5}
    deficiencia = calculate_deficiency(leituras, LIMITES_SOJA)
    alerta = build_alert('b', leituras, deficiencia)

    # id é uuid válido
    uuid.UUID(alerta['id'])

    # momento é ISO-8601
    assert ISO_RE.match(alerta['momento'])

    assert alerta['status'] == 'PENDENTE'
    assert alerta['zona'] == 'b'
    assert alerta['tipo_deficiencia'] == 'N'
    # leituras repassadas intactas
    assert alerta['leituras'] == leituras


def test_calculate_deficiency_realistas_so_n_aparece():
    # Com leituras quase-ideais exceto N=10 (abaixo de 20)
    leituras = {'N': 10, 'P': 20, 'K': 100, 'pH': 6.0}
    deficiencia = calculate_deficiency(leituras, LIMITES_SOJA)
    assert list(deficiencia.keys()) == ['N']
    assert deficiencia['N']['unit'] == 'mg/kg'
    assert deficiencia['N']['min_ideal'] == 20.0


def test_calculate_deficiency_ignora_nutriente_ausente():
    # Nada nas leituras → nenhuma deficiência (nem sequer KeyError)
    assert calculate_deficiency({}, LIMITES_SOJA) == {}
