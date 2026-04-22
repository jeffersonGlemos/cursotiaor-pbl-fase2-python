"""Cliente HTTP para o backend Elysia."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


def _base_url() -> str:
    return os.getenv('BACKEND_URL', 'http://localhost:3000').rstrip('/')


def _get_json(path: str, timeout: float) -> list[dict[str, Any]]:
    url = f'{_base_url()}{path}'
    try:
        req = urllib.request.Request(url, headers={'Accept': 'application/json'})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                print(f'[backend_client] GET {url} -> HTTP {resp.status}')
                return []
            data = json.loads(resp.read().decode('utf-8'))
            return data if isinstance(data, list) else []
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        print(f'[backend_client] GET {url} falhou: {exc}')
        return []


def fetch_pivots(timeout: float = 5.0) -> list[dict[str, Any]]:
    return _get_json('/pivots', timeout)


def fetch_geo_features(timeout: float = 5.0) -> list[dict[str, Any]]:
    return _get_json('/geo-features', timeout)


def find_pivot(pivots: list[dict[str, Any]], id_pivo: str) -> dict[str, Any] | None:
    return next((p for p in pivots if p.get('id') == id_pivo), None)


def first_runway(features: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next((f for f in features if f.get('kind') == 'runway' and f.get('coords')), None)
