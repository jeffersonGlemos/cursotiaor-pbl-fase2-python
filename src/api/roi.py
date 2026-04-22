"""Endpoint /python/roi — agrega aplicações, alertas e saúde do solo por zona.

Junta três tabelas Oracle para dar uma visão de atividade de manejo por pivô:

- `aplicacoes_fertilizante` → kg aplicados e # de aplicações
- `alertas_npk`             → alertas gerados
- `historico_pivo`          → umidade média recente e fração de tempo com bomba ligada

Consumido por `frontend/src/components/Panel/ROICard.tsx`.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix='/roi', tags=['roi'])


@router.get('')
def resumo_roi(days: int = 30) -> list[dict]:
    """Uma linha por zona com aplicações, alertas e saúde recente."""
    from db.connection import get_oracle_connection

    days = max(1, min(days, 365))

    sql_apps = """
        SELECT zona,
               COUNT(*)                  AS n_aplicacoes,
               NVL(SUM(quantidade_kg), 0) AS kg_total
          FROM aplicacoes_fertilizante
         WHERE momento_aplicacao >= CURRENT_TIMESTAMP - NUMTODSINTERVAL(:days, 'DAY')
         GROUP BY zona
    """

    sql_alerts = """
        SELECT zona,
               COUNT(*) AS n_alertas,
               SUM(CASE WHEN status = 'PENDENTE' THEN 1 ELSE 0 END) AS pendentes
          FROM alertas_npk
         WHERE momento_alerta >= CURRENT_TIMESTAMP - NUMTODSINTERVAL(:days, 'DAY')
         GROUP BY zona
    """

    sql_hist = """
        SELECT id_pivo,
               AVG(umidade)     AS umidade_media,
               AVG(temperatura) AS temperatura_media,
               SUM(CASE WHEN estado_bomba = 'ON' THEN 1 ELSE 0 END)
                 / NULLIF(COUNT(estado_bomba), 0) AS fracao_bomba_ligada,
               COUNT(*) AS leituras
          FROM historico_pivo
         WHERE capturado_em >= CURRENT_TIMESTAMP - NUMTODSINTERVAL(:days, 'DAY')
         GROUP BY id_pivo
    """

    aplicacoes: dict[str, dict] = {}
    alertas: dict[str, dict] = {}
    historico: dict[str, dict] = {}

    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            cur.execute(sql_apps, {'days': days})
            for zona, n, kg in cur.fetchall():
                aplicacoes[zona] = {'n_aplicacoes': int(n), 'kg_total': round(float(kg), 2)}
            cur.execute(sql_alerts, {'days': days})
            for zona, n, pend in cur.fetchall():
                alertas[zona] = {'n_alertas': int(n), 'pendentes': int(pend or 0)}
            cur.execute(sql_hist, {'days': days})
            for id_pivo, umid, temp, pump, lei in cur.fetchall():
                historico[id_pivo] = {
                    'umidade_media': round(float(umid), 2) if umid is not None else None,
                    'temperatura_media': round(float(temp), 2) if temp is not None else None,
                    'fracao_bomba_ligada': round(float(pump), 3) if pump is not None else None,
                    'leituras': int(lei),
                }
    except Exception as exc:
        raise HTTPException(500, f'Erro Oracle: {exc}')

    zonas = sorted(set(aplicacoes) | set(alertas) | set(historico))
    return [
        {
            'zona': z,
            'aplicacoes': aplicacoes.get(z, {'n_aplicacoes': 0, 'kg_total': 0.0}),
            'alertas': alertas.get(z, {'n_alertas': 0, 'pendentes': 0}),
            'historico': historico.get(z, {'umidade_media': None, 'temperatura_media': None,
                                           'fracao_bomba_ligada': None, 'leituras': 0}),
        }
        for z in zonas
    ]
