"""Simulador de telemetria de drone.

Missão realista em 5 fases:

  1. DECOLANDO  — sobe na pista (0 → 80 m)
  2. VOANDO     — cruzeiro até o pivô alvo (80 m)
  3. ENTREGANDO — sobrevoa o pivô em padrão cruz (25 m, 2 passadas N-S + L-O)
  4. RETORNANDO — cruzeiro de volta para a pista (80 m)
  5. POUSADO    — pousa de volta na pista (80 → 0 m)

A função pública `dispatch_drone(legs, cargo, id_missao, mqtt, on_complete)`
recebe uma lista de *legs* `{ estado, pos: (lat, lng, alt_m), dur: seconds }`
e interpola linearmente entre pares consecutivos, publicando em
`farm/drone/telemetry` a cada STEP_INTERVAL segundos.
"""
from __future__ import annotations

import json
import math
import threading
import time
from datetime import datetime, timezone
from typing import Any


STEP_INTERVAL_S = 1.5
TOPIC_TELEMETRY = 'farm/drone/telemetry'
TOPIC_STATUS = 'farm/drone/status'

# Aproximação flat-earth — boa o bastante para distâncias sub-km.
_METERS_PER_DEG_LAT = 111_320


def _offset_latlng(lat: float, lng: float, north_m: float, east_m: float) -> tuple[float, float]:
    dlat = north_m / _METERS_PER_DEG_LAT
    dlng = east_m / (_METERS_PER_DEG_LAT * max(math.cos(math.radians(lat)), 0.01))
    return lat + dlat, lng + dlng


def plan_mission(
    runway_coords: list[list[float]],
    pivot: dict[str, Any],
) -> list[dict[str, Any]]:
    """Constrói as legs da missão a partir de runway + pivô reais.

    runway_coords: lista `[[lng, lat], ...]` da LineString da pista.
    pivot: objeto com `lat`, `lng`, `radiusM`.
    """
    # Usa o primeiro ponto da pista como origem/pouso.
    rw_lng, rw_lat = runway_coords[0][0], runway_coords[0][1]
    p_lat, p_lng = float(pivot['lat']), float(pivot['lng'])
    r = max(80.0, min(float(pivot.get('radiusM', 300)), 1500.0))

    # Padrão cruz: 4 pontas da circunferência + passagem pelo centro.
    north = _offset_latlng(p_lat, p_lng, +r, 0)
    south = _offset_latlng(p_lat, p_lng, -r, 0)
    east = _offset_latlng(p_lat, p_lng, 0, +r)
    west = _offset_latlng(p_lat, p_lng, 0, -r)

    # dur = tempo *para chegar* nesta leg (interpolando a partir da anterior).
    # Missão total ~ 110s para dar tempo de observar cada fase no mapa.
    return [
        {'estado': 'PARADO',     'pos': (rw_lat,   rw_lng,   0.0),  'dur': 0.0},
        {'estado': 'DESPACHADO', 'pos': (rw_lat,   rw_lng,   0.0),  'dur': 3.0},
        {'estado': 'DECOLANDO',  'pos': (rw_lat,   rw_lng,   40.0), 'dur': 6.0},
        {'estado': 'DECOLANDO',  'pos': (rw_lat,   rw_lng,   80.0), 'dur': 6.0},
        {'estado': 'VOANDO',     'pos': (north[0], north[1], 80.0), 'dur': 18.0},
        {'estado': 'ENTREGANDO', 'pos': (p_lat,    p_lng,    25.0), 'dur': 6.0},
        {'estado': 'ENTREGANDO', 'pos': (south[0], south[1], 25.0), 'dur': 6.0},
        {'estado': 'ENTREGANDO', 'pos': (p_lat,    p_lng,    25.0), 'dur': 4.0},
        {'estado': 'ENTREGANDO', 'pos': (east[0],  east[1],  25.0), 'dur': 6.0},
        {'estado': 'ENTREGANDO', 'pos': (p_lat,    p_lng,    25.0), 'dur': 4.0},
        {'estado': 'ENTREGANDO', 'pos': (west[0],  west[1],  25.0), 'dur': 6.0},
        {'estado': 'RETORNANDO', 'pos': (p_lat,    p_lng,    80.0), 'dur': 6.0},
        {'estado': 'RETORNANDO', 'pos': (rw_lat,   rw_lng,   80.0), 'dur': 18.0},
        {'estado': 'POUSANDO',   'pos': (rw_lat,   rw_lng,   20.0), 'dur': 6.0},
        {'estado': 'POUSADO',    'pos': (rw_lat,   rw_lng,   0.0),  'dur': 3.0},
    ]


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _publish_telemetry(
    client,
    lat: float,
    lng: float,
    altitude: float,
    velocidade_kmh: float,
    bateria: float,
    estado: str,
    cargo: str,
    id_missao: int,
) -> None:
    if not client:
        return
    payload = json.dumps({
        'lat': round(lat, 6),
        'lng': round(lng, 6),
        'altitude': round(altitude, 1),
        'velocidade': round(velocidade_kmh, 1),
        'bateria': round(max(bateria, 5.0), 1),
        'estado': estado,
        'cargo': cargo,
        'id_missao': id_missao,
        'momento': datetime.now(timezone.utc).isoformat(),
    })
    client.publish(TOPIC_TELEMETRY, payload, retain=False)


def _publish_status(client, estado: str, bateria: float, id_missao: int) -> None:
    if not client:
        return
    payload = json.dumps({
        'estado': estado,
        'bateria': round(bateria, 1),
        'id_missao': id_missao,
        'momento': datetime.now(timezone.utc).isoformat(),
    })
    client.publish(TOPIC_STATUS, payload, retain=False)


def _haversine_km(a_lat: float, a_lng: float, b_lat: float, b_lng: float) -> float:
    R = 6371.0
    dlat = math.radians(b_lat - a_lat)
    dlng = math.radians(b_lng - a_lng)
    h = (math.sin(dlat / 2) ** 2
         + math.cos(math.radians(a_lat)) * math.cos(math.radians(b_lat))
         * math.sin(dlng / 2) ** 2)
    return 2 * R * math.asin(math.sqrt(h))


def dispatch_drone(
    legs: list[dict[str, Any]],
    cargo: str,
    id_missao: int,
    mqtt_client,
    on_complete=None,
) -> threading.Thread:
    """Sobe uma thread daemon que cumpre a missão publicando telemetria MQTT."""
    if len(legs) < 2:
        raise ValueError('missão precisa de ao menos 2 legs')

    def run() -> None:
        bateria = 100.0
        for i in range(len(legs) - 1):
            a = legs[i]
            b = legs[i + 1]
            steps = max(1, int(round(b['dur'] / STEP_INTERVAL_S)))
            a_lat, a_lng, a_alt = a['pos']
            b_lat, b_lng, b_alt = b['pos']
            dist_km = _haversine_km(a_lat, a_lng, b_lat, b_lng)
            velocidade_kmh = (dist_km / max(b['dur'], 0.1)) * 3600.0

            for s in range(1, steps + 1):
                t = s / steps
                lat = _lerp(a_lat, b_lat, t)
                lng = _lerp(a_lng, b_lng, t)
                alt = _lerp(a_alt, b_alt, t)
                # Bateria cai mais rápido em subida/voo alto; pousar não drena muito.
                drain = 0.3 if b['estado'] in ('POUSADO', 'POUSANDO') else 0.8
                bateria = max(5.0, bateria - drain)
                _publish_telemetry(mqtt_client, lat, lng, alt, velocidade_kmh,
                                   bateria, b['estado'], cargo, id_missao)
                time.sleep(STEP_INTERVAL_S)

        _publish_status(mqtt_client, 'POUSADO', bateria, id_missao)

        if on_complete:
            on_complete(id_missao)

    thread = threading.Thread(target=run, daemon=True, name=f'drone-mission-{id_missao}')
    thread.start()
    return thread
