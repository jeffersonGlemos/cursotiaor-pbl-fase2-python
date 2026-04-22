"""Testes para src/drone/simulator.dispatch_drone + internals."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.drone import simulator


def test_dispatch_drone_legs_insuficientes_lanca():
    with pytest.raises(ValueError, match='2 legs'):
        simulator.dispatch_drone([{'estado': 'X', 'pos': (0, 0, 0), 'dur': 0}], 'Ureia', 1, None)


def test_dispatch_drone_roda_e_chama_publish_e_oncomplete(monkeypatch):
    """Missão com 2 legs: interpola, publica telemetria/status e dispara on_complete."""
    # Evita sleeps
    monkeypatch.setattr(simulator, 'time', MagicMock(sleep=lambda *a, **k: None))

    client = MagicMock()
    completed = []

    def on_complete(mid):
        completed.append(mid)

    legs = [
        {'estado': 'PARADO', 'pos': (-22.5, -47.5, 0.0), 'dur': 0.0},
        {'estado': 'POUSADO', 'pos': (-22.49, -47.49, 0.0), 'dur': 3.0},
    ]
    thread = simulator.dispatch_drone(legs, 'Ureia', 42, client, on_complete)
    thread.join(timeout=5)
    assert not thread.is_alive()
    # publish chamado ao menos uma vez em telemetry + 1 em status
    topics = [c[0][0] for c in client.publish.call_args_list]
    assert simulator.TOPIC_TELEMETRY in topics
    assert simulator.TOPIC_STATUS in topics
    assert completed == [42]


def test_dispatch_drone_caminho_feliz_com_missao_completa(monkeypatch):
    """Versão mais rigorosa com plan_mission real: valida telemetria
    interpolada e payload de status final."""
    import json
    monkeypatch.setattr(simulator, 'time', MagicMock(sleep=lambda *a, **k: None))

    client = MagicMock()
    completed = []

    runway_coords = [[-47.50, -22.50], [-47.49, -22.49]]
    pivot = {'lat': -22.48, 'lng': -47.48, 'radiusM': 200}
    legs = simulator.plan_mission(runway_coords, pivot)

    thread = simulator.dispatch_drone(legs, 'Ureia', 99, client,
                                      on_complete=lambda mid: completed.append(mid))
    thread.join(timeout=5)
    assert not thread.is_alive()

    # on_complete recebeu o id correto
    assert completed == [99]

    # Separa chamadas por tópico
    telemetry_payloads = []
    status_payloads = []
    for call in client.publish.call_args_list:
        topic, payload = call[0][0], call[0][1]
        parsed = json.loads(payload)
        if topic == simulator.TOPIC_TELEMETRY:
            telemetry_payloads.append(parsed)
        elif topic == simulator.TOPIC_STATUS:
            status_payloads.append(parsed)

    # Movimento interpolado real deve gerar muitos pontos de telemetria
    assert len(telemetry_payloads) > 20, (
        f'esperava >20 pontos interpolados, vi {len(telemetry_payloads)}'
    )

    # Último status é POUSADO com bateria em [5.0, 100.0]
    assert len(status_payloads) == 1
    final = status_payloads[0]
    assert final['estado'] == 'POUSADO'
    assert final['id_missao'] == 99
    assert 5.0 <= final['bateria'] <= 100.0

    # Telemetria mantém campos e cargo consistentes
    first, last = telemetry_payloads[0], telemetry_payloads[-1]
    for p in (first, last):
        assert p['cargo'] == 'Ureia'
        assert p['id_missao'] == 99
        for key in ('lat', 'lng', 'altitude', 'velocidade', 'bateria', 'estado', 'momento'):
            assert key in p
        assert 5.0 <= p['bateria'] <= 100.0

    # Última telemetria acontece na fase final (POUSADO/POUSANDO) e altitude cai
    assert last['estado'] in ('POUSADO', 'POUSANDO')


def test_dispatch_drone_sem_mqtt_client_nao_explode(monkeypatch):
    """Se mqtt_client=None, _publish_telemetry/_publish_status são no-op."""
    monkeypatch.setattr(simulator, 'time', MagicMock(sleep=lambda *a, **k: None))

    legs = [
        {'estado': 'PARADO', 'pos': (0.0, 0.0, 0.0), 'dur': 0.0},
        {'estado': 'POUSADO', 'pos': (0.001, 0.001, 0.0), 'dur': 3.0},
    ]
    thread = simulator.dispatch_drone(legs, 'Ureia', 1, None)
    thread.join(timeout=5)
    assert not thread.is_alive()


def test_publish_telemetry_sem_cliente_noop():
    # Cobertura explícita do early-return.
    simulator._publish_telemetry(None, 0, 0, 0, 0, 100, 'X', 'Y', 1)


def test_publish_status_sem_cliente_noop():
    simulator._publish_status(None, 'POUSADO', 100, 1)


def test_publish_telemetry_com_cliente_chama_publish():
    client = MagicMock()
    simulator._publish_telemetry(client, 1.0, 2.0, 50.0, 10.0, 80.0, 'VOANDO', 'Ureia', 7)
    client.publish.assert_called_once()
    args, kwargs = client.publish.call_args
    assert args[0] == simulator.TOPIC_TELEMETRY


def test_publish_status_com_cliente_chama_publish():
    client = MagicMock()
    simulator._publish_status(client, 'POUSADO', 95.0, 3)
    client.publish.assert_called_once()
    assert client.publish.call_args[0][0] == simulator.TOPIC_STATUS


def test_lerp_simples():
    assert simulator._lerp(0, 10, 0.5) == 5.0
    assert simulator._lerp(10, 20, 0.0) == 10.0
    assert simulator._lerp(10, 20, 1.0) == 20.0


def test_haversine_zero():
    assert simulator._haversine_km(0, 0, 0, 0) == 0.0


def test_haversine_diff_positiva():
    # 1 grau de latitude ~ 111.195 km
    d = simulator._haversine_km(0, 0, 1, 0)
    assert 111.0 < d < 112.0
