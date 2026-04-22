"""Testes para src/main.py — import e endpoint /health."""
from __future__ import annotations

from unittest.mock import patch


def test_import_src_main_nao_crasha():
    # Import em lazy para evitar side-effects no módulo test
    import src.main as m
    assert m.app is not None
    # Endpoint /health é uma função sincrona que retorna {'status': 'ok', ...}
    resp = m.health()
    assert resp['status'] == 'ok'
    assert 'timestamp' in resp


def test_health_via_testclient():
    """Constrói app sem o lifespan real (mock tudo que pode iniciar threads)."""
    from fastapi.testclient import TestClient
    import src.main as m
    # TestClient passa pelo lifespan. Para evitar conectar Oracle/MQTT:
    # mockamos as funções que rodam no lifespan.
    with patch('src.main.init_schema', create=True) as _init, \
         patch('src.main.seed_from_json', return_value={'ok': False, 'skipped': True}), \
         patch('src.main.start_mqtt_subscriber', return_value=None), \
         patch('src.main.get_alert_table') as mock_alert_table, \
         patch('src.main.start_snapshot_job', return_value=None):
        from src.agro.memory_table import AlertMemoryTable
        mock_alert_table.return_value = AlertMemoryTable()
        with TestClient(m.app) as client:
            resp = client.get('/health')
            assert resp.status_code == 200
            data = resp.json()
            assert data['status'] == 'ok'
            assert 'timestamp' in data


def test_main_routers_todos_registrados():
    import src.main as m
    # Soma dos routers do app deve incluir endpoints conhecidos.
    paths = {r.path for r in m.app.routes}
    assert '/health' in paths
    assert '/alertas' in paths
    # stats/producao/history/roi são prefixados
    assert any(p.startswith('/estatisticas') for p in paths)
    assert any(p.startswith('/producao') for p in paths)
    assert any(p.startswith('/historico') for p in paths)
    assert any(p.startswith('/roi') for p in paths)
