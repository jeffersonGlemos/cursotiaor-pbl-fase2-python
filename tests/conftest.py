"""Fixtures comuns para a suíte de testes offline do farmtech-agro.

Objetivo:
- Rodar sem Oracle, sem EMQX e sem rede.
- Substituir `db.connection.get_oracle_connection` por um mock controlado
  por teste via `oracle_mock`.
- Construir um FastAPI `app` apenas com os routers, sem o lifespan real
  (que dispara MQTT subscriber + snapshot thread).
"""
from __future__ import annotations

import sys
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# Garante que o diretório do projeto (python-agro/) esteja no sys.path,
# independente de onde o pytest for invocado.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


@pytest.fixture(autouse=True)
def _isola_estado_global_routes():
    """Garante isolamento entre testes que compartilham o estado global
    do módulo src.api.routes (tabela de alertas + lock de drone).

    Antes do teste:
      - reinstancia _alert_table com uma AlertMemoryTable fresca
      - libera _drone_lock se estiver preso de uma execução anterior
    Depois do teste: libera _drone_lock novamente (try/except) caso um teste
    tenha deixado ele preso e falhado antes do cleanup manual.
    """
    try:
        from src.api import routes as _routes
        from src.agro.memory_table import AlertMemoryTable
    except Exception:
        yield
        return

    _routes._alert_table = AlertMemoryTable()
    if _routes._drone_lock.locked():
        try:
            _routes._drone_lock.release()
        except RuntimeError:
            pass
    yield
    if _routes._drone_lock.locked():
        try:
            _routes._drone_lock.release()
        except RuntimeError:
            pass


@pytest.fixture
def alert_table():
    """Uma instância limpa da tabela de alertas em memória."""
    from src.agro.memory_table import AlertMemoryTable
    return AlertMemoryTable()


@pytest.fixture
def oracle_mock(monkeypatch):
    """Substitui `db.connection.get_oracle_connection` por um mock.

    Uso:
        def test_x(oracle_mock):
            oracle_mock.cursor.fetchall.return_value = [(1,), (2,)]
            ...

    Expõe:
        - .connection : MagicMock da conexão (usada com `with ... as conn`)
        - .cursor     : MagicMock do cursor (conn.cursor())
        - .factory    : callable usada como get_oracle_connection
    """
    cursor = MagicMock(name='oracle_cursor')
    cursor.fetchall.return_value = []
    cursor.fetchone.return_value = None
    cursor.rowcount = 0

    connection = MagicMock(name='oracle_connection')
    connection.cursor.return_value = cursor
    connection.__enter__ = MagicMock(return_value=connection)
    connection.__exit__ = MagicMock(return_value=False)

    def factory():
        return connection

    # Intercepta ambos os módulos que importam get_oracle_connection
    # (routes/producao fazem import local dentro da função).
    import db.connection as dbconn
    monkeypatch.setattr(dbconn, 'get_oracle_connection', factory)

    holder = MagicMock()
    holder.connection = connection
    holder.cursor = cursor
    holder.factory = factory
    return holder


@pytest.fixture
def app_client(oracle_mock):
    """TestClient do FastAPI com um app minimal — só routers, sem lifespan.

    Evita iniciar subscriber MQTT / snapshot thread / CORS real.
    O `oracle_mock` é aplicado antes da construção para garantir que nenhuma
    rota atinja um Oracle real.
    """
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from src.api.routes import router, stats_router, init_routes
    from src.api.producao import router as producao_router
    from src.agro.memory_table import AlertMemoryTable

    app = FastAPI(title='farmtech-agro-tests')
    app.include_router(router)
    app.include_router(stats_router)
    app.include_router(producao_router)

    # Injeta uma alert_table em memória + mqtt_client None
    init_routes(AlertMemoryTable(), None)

    return TestClient(app)
