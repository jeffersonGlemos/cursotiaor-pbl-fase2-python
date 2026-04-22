"""Snapshot periódico de leituras dos pivôs -> Oracle (historico_pivo)."""
from __future__ import annotations

import os
import threading
import time
from typing import Any

from src.agro.backend_client import fetch_pivots

_SNAPSHOT_THREAD: threading.Thread | None = None


def _bool_to_int(v: bool | int | None) -> int | None:
    if v is None:
        return None
    return 1 if v else 0


def _insert_snapshot(pivots: list[dict[str, Any]]) -> int:
    from db.connection import get_oracle_connection

    # NOTA: as chaves lidas de `pivots` ficam em camelCase/inglês porque vêm
    # do backend Elysia (GET /pivots), que mantém esse contrato.
    rows = [
        {
            'id_pivo': p.get('id'),
            'umidade': p.get('humidity'),
            'temperatura': p.get('temp'),
            'ph': p.get('ph'),
            'n': _bool_to_int(p.get('n')),
            'p': _bool_to_int(p.get('p')),
            'k': _bool_to_int(p.get('k')),
            'estado_bomba': p.get('pumpState'),
        }
        for p in pivots
        if p.get('id')
    ]
    if not rows:
        return 0

    with get_oracle_connection() as conn:
        cur = conn.cursor()
        cur.executemany(
            """INSERT INTO historico_pivo
                 (id_pivo, umidade, temperatura, ph, n, p, k, estado_bomba)
               VALUES
                 (:id_pivo, :umidade, :temperatura, :ph, :n, :p, :k, :estado_bomba)""",
            rows,
        )
        conn.commit()
    return len(rows)


def take_snapshot_now() -> dict[str, Any]:
    pivots = fetch_pivots()
    if not pivots:
        return {'ok': False, 'inserted': 0, 'error': 'backend indisponível ou sem pivôs'}
    try:
        inserted = _insert_snapshot(pivots)
        return {'ok': True, 'inserted': inserted, 'fetched': len(pivots)}
    except Exception as exc:
        return {'ok': False, 'inserted': 0, 'error': f'Erro Oracle: {exc}'}


def start_snapshot_job() -> threading.Thread | None:
    global _SNAPSHOT_THREAD
    if os.getenv('SNAPSHOT_ENABLED', '1') == '0':
        print('[snapshot] desabilitado (SNAPSHOT_ENABLED=0)')
        return None
    if _SNAPSHOT_THREAD is not None and _SNAPSHOT_THREAD.is_alive():
        return _SNAPSHOT_THREAD

    interval = int(os.getenv('SNAPSHOT_INTERVAL_SEC', '300'))
    startup_delay = int(os.getenv('SNAPSHOT_STARTUP_DELAY_SEC', '10'))

    def _loop():
        time.sleep(startup_delay)
        print(f'[snapshot] iniciando loop — intervalo {interval}s')
        while True:
            result = take_snapshot_now()
            if result['ok']:
                print(f"[snapshot] +{result['inserted']} linhas em historico_pivo")
            else:
                print(f"[snapshot] falhou: {result.get('error')}")
            time.sleep(interval)

    _SNAPSHOT_THREAD = threading.Thread(target=_loop, name='pivot-snapshot', daemon=True)
    _SNAPSHOT_THREAD.start()
    return _SNAPSHOT_THREAD
