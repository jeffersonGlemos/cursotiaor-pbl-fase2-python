"""Endpoint /python/historico — expõe o histórico de leituras dos pivôs.

- GET /python/historico                           últimos 30 dias, todos os pivôs
- GET /python/historico?pivotId=p1                filtra por pivô
- GET /python/historico?since=2d                  2 dias, ou "7d", "12h", "30m"
- POST /python/historico/snapshot                 força snapshot agora (debug/manual)

O R (Tarefa 3, correlação sensor × produção) lê deste endpoint.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException

from src.agro.snapshots import take_snapshot_now

router = APIRouter(prefix='/historico', tags=['historico'])

_DURATION_RE = re.compile(r'^(\d+)([smhd])$')


def _parse_since(since: str | None) -> timedelta:
    if not since:
        return timedelta(days=30)
    m = _DURATION_RE.match(since.strip().lower())
    if not m:
        raise HTTPException(400, f"since inválido: {since} (use '30m', '12h', '7d')")
    n, unit = int(m.group(1)), m.group(2)
    return {'s': timedelta(seconds=n), 'm': timedelta(minutes=n),
            'h': timedelta(hours=n),   'd': timedelta(days=n)}[unit]


def _row_to_dict(row: tuple) -> dict:
    return {
        'id': int(row[0]),
        'id_pivo': row[1],
        'umidade': float(row[2]) if row[2] is not None else None,
        'temperatura': float(row[3]) if row[3] is not None else None,
        'ph': float(row[4]) if row[4] is not None else None,
        'n': int(row[5]) if row[5] is not None else None,
        'p': int(row[6]) if row[6] is not None else None,
        'k': int(row[7]) if row[7] is not None else None,
        'estado_bomba': row[8],
        'capturado_em': row[9].isoformat() if isinstance(row[9], datetime) else str(row[9]),
    }


@router.get('')
def listar(pivotId: str | None = None, since: str | None = None, limit: int = 5000) -> list[dict]:
    from db.connection import get_oracle_connection

    delta = _parse_since(since)
    cutoff = datetime.now(timezone.utc) - delta

    # FETCH FIRST n ROWS ONLY não aceita bind variable no oracledb — coerço o
    # inteiro aqui (sanitizado pelo max/min, sem risco de injeção).
    limit_safe = max(1, min(int(limit), 50000))

    sql = (
        'SELECT id, id_pivo, umidade, temperatura, ph, n, p, k, estado_bomba, capturado_em '
        'FROM historico_pivo WHERE capturado_em >= :cutoff'
    )
    binds: dict = {'cutoff': cutoff}
    if pivotId:
        sql += ' AND id_pivo = :id_pivo'
        binds['id_pivo'] = pivotId
    sql += f' ORDER BY capturado_em DESC FETCH FIRST {limit_safe} ROWS ONLY'

    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            cur.execute(sql, binds)
            return [_row_to_dict(r) for r in cur.fetchall()]
    except Exception as exc:
        raise HTTPException(500, f'Erro Oracle: {exc}')


@router.post('/snapshot')
def snapshot_agora() -> dict:
    return take_snapshot_now()
