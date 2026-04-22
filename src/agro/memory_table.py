"""Tabela de memória em buffer circular para alertas NPK."""
from collections import deque
from datetime import datetime, timezone


class AlertMemoryTable:
    def __init__(self, max_size: int = 100):
        self._records: deque[dict] = deque(maxlen=max_size)

    def insert(self, alert: dict) -> None:
        self._records.append({**alert, '_inserido_em': datetime.now(timezone.utc).isoformat()})

    def query_all(self) -> list[dict]:
        return list(self._records)

    def query_by_zone(self, zona: str) -> list[dict]:
        return [r for r in self._records if r.get('zona') == zona]
