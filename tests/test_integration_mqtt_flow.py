"""Testes de integração end-to-end do fluxo MQTT → alerta → endpoint.

Monta um mini-broker em processo (`FakeBroker`) com semântica MQTT simplificada
(wildcards `+` e `#`) que encaminha publicações aos inscritos. Usa o handler
real `src.mqtt.subscriber._on_message`, a `AlertMemoryTable` real e os
endpoints reais do FastAPI — só o broker e o Oracle são fakes.

Cobre:
    A. sensor publica NPK deficiente → alerta criado → publicado em
       farm/alerts/npk/<zona> → recuperável via GET /alertas e /alertas/<zona>.
    B. sensor publica leituras OK → nenhum alerta gerado, nada publicado
       em farm/alerts/npk/+, GET /alertas retorna [].
    C. alerta injetado → GET /recomendacoes/<zona> → POST /aplicacoes →
       binds do INSERT no Oracle conferem (produto, zona, quantidade).
"""
from __future__ import annotations

import json
import re
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


# ─────────────────────────────────────────────────────────────
# FakeBroker — match de wildcards + e # do MQTT, em memória.
# ─────────────────────────────────────────────────────────────
def _mqtt_topic_match(pattern: str, topic: str) -> bool:
    """Implementação simplificada de matching MQTT para + e #.

    + casa exatamente um nível ; # casa zero ou mais níveis (só no final).
    """
    p_parts = pattern.split('/')
    t_parts = topic.split('/')
    for i, p in enumerate(p_parts):
        if p == '#':
            return True
        if i >= len(t_parts):
            return False
        if p == '+':
            continue
        if p != t_parts[i]:
            return False
    return len(p_parts) == len(t_parts)


class FakeMsg:
    def __init__(self, topic: str, payload):
        self.topic = topic
        if isinstance(payload, (bytes, bytearray)):
            self.payload = bytes(payload)
        elif isinstance(payload, str):
            self.payload = payload.encode()
        else:
            self.payload = json.dumps(payload).encode()


class FakeBroker:
    """Broker em memória — apenas o suficiente para testar _on_message."""

    def __init__(self):
        self._subscribers: list[tuple[str, callable]] = []
        self.published: list[tuple[str, str]] = []

    def subscribe(self, pattern: str, callback) -> None:
        self._subscribers.append((pattern, callback))

    def publish(self, topic: str, payload, retain: bool = False) -> None:
        """Simula um PUBLISH: registra e entrega a cada inscrito que casa.

        O handler real invoca `client.publish(...)` quando gera alerta; isso
        chega aqui como re-entrada e é registrado (mas não re-entregue a
        subscribers de sensors/* porque o tópico farm/alerts/... não casa).
        """
        payload_str = payload if isinstance(payload, str) else (
            payload.decode() if isinstance(payload, (bytes, bytearray))
            else json.dumps(payload)
        )
        self.published.append((topic, payload_str))
        for pattern, cb in self._subscribers:
            if _mqtt_topic_match(pattern, topic):
                cb(self, None, FakeMsg(topic, payload))


# ─────────────────────────────────────────────────────────────
# Fixtures locais
# ─────────────────────────────────────────────────────────────
@pytest.fixture
def fake_broker():
    return FakeBroker()


@pytest.fixture
def integration_app(fake_broker):
    """App FastAPI com router principal apontando para alert_table fresca
    e `fake_broker` como mqtt_client. Não inclui stats/producao/history
    porque os testes aqui focam no fluxo alerta."""
    from src.api.routes import router, init_routes
    from src.agro.memory_table import AlertMemoryTable

    app = FastAPI(title='integration-mqtt-flow')
    app.include_router(router)

    alert_table = AlertMemoryTable()
    init_routes(alert_table, fake_broker)

    # Registra o handler real como subscriber nos tópicos de sensor
    from src.mqtt.subscriber import _on_message
    fake_broker.subscribe('farm/sensors/npk/+', _on_message)
    fake_broker.subscribe('farm/sensors/ph/+', _on_message)

    # Também precisamos apontar a tabela do subscriber para a mesma instância
    # (o _on_message grava em subscriber.alert_table). Patchamos esse módulo.
    from src.mqtt import subscriber as sub_mod
    original_table = sub_mod.alert_table
    sub_mod.alert_table = alert_table

    client = TestClient(app)
    try:
        yield client, alert_table, fake_broker
    finally:
        sub_mod.alert_table = original_table


# ─────────────────────────────────────────────────────────────
# Teste A — fluxo completo: sensor NPK → alerta → endpoint
# ─────────────────────────────────────────────────────────────
def test_A_npk_deficiente_gera_alerta_publica_e_retorna_no_endpoint(integration_app):
    client, alert_table, broker = integration_app

    # N=10 (abaixo de 20 mas deficit=10, não >10 → MODERADA pela regra atual).
    # P=20 e K=100 estão no ideal, pH não é enviado → deficiência só em N.
    broker.publish('farm/sensors/npk/a', json.dumps({'n': 10, 'p': 20, 'k': 100}))

    # 1. Exatamente 1 alerta
    todos = alert_table.query_all()
    assert len(todos) == 1
    alerta = todos[0]

    # 2. Zona correta, severidade válida, tipo contém N
    assert alerta['zona'] == 'a'
    assert alerta['severidade'] in {'CRITICA', 'MODERADA'}
    assert 'N' in alerta['tipo_deficiencia']

    # 3. P/K/pH NÃO aparecem em tipo_deficiencia (estavam ideais ou ausentes)
    assert 'P' not in alerta['tipo_deficiencia']
    assert 'K' not in alerta['tipo_deficiencia']
    assert 'pH' not in alerta['tipo_deficiencia']

    # 4. broker.publish registrou um publish em farm/alerts/npk/a com JSON válido
    alert_publishes = [(t, p) for t, p in broker.published
                       if t.startswith('farm/alerts/npk/')]
    assert len(alert_publishes) == 1
    alert_topic, alert_payload_str = alert_publishes[0]
    assert alert_topic == 'farm/alerts/npk/a'

    decoded = json.loads(alert_payload_str)
    assert decoded['id'] == alerta['id']
    assert decoded['leituras'] == alerta['leituras'] == {'N': 10, 'P': 20, 'K': 100}
    # payload também carrega chaves PT-BR
    for k in ('zona', 'momento', 'deficiencia', 'tipo_deficiencia', 'severidade', 'status'):
        assert k in decoded

    # 5. GET /alertas retorna a mesma lista (comparação por id)
    resp = client.get('/alertas')
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]['id'] == alerta['id']
    assert data[0]['zona'] == 'a'

    # 6. GET /alertas/a retorna 1 ; /alertas/b retorna 0
    resp_a = client.get('/alertas/a')
    resp_b = client.get('/alertas/b')
    assert resp_a.status_code == 200 and resp_b.status_code == 200
    assert len(resp_a.json()) == 1
    assert resp_a.json()[0]['id'] == alerta['id']
    assert resp_b.json() == []


# ─────────────────────────────────────────────────────────────
# Teste B — leituras OK não devem gerar alerta
# ─────────────────────────────────────────────────────────────
def test_B_leituras_ok_nao_geram_alerta_nem_publicam(integration_app):
    client, alert_table, broker = integration_app

    broker.publish(
        'farm/sensors/npk/a',
        json.dumps({'n': 30, 'p': 25, 'k': 120, 'ph': 6.0}),
    )

    # 1. alert_table segue vazia
    assert alert_table.query_all() == []

    # 2. Nenhum publish em farm/alerts/npk/+ (apenas o próprio sensor ecoa)
    alert_publishes = [t for t, _ in broker.published
                       if t.startswith('farm/alerts/npk/')]
    assert alert_publishes == []

    # 3. GET /alertas retorna []
    resp = client.get('/alertas')
    assert resp.status_code == 200
    assert resp.json() == []


# ─────────────────────────────────────────────────────────────
# Teste C — alerta → recomendação → aplicação no Oracle
# ─────────────────────────────────────────────────────────────
def test_C_alerta_recomendacao_aplicacao_oracle(integration_app, oracle_mock):
    client, alert_table, broker = integration_app

    # Injeta alerta com N deficiente (N=5, demais ideais)
    alert_table.insert({
        'id': 'ALERT-TEST-C',
        'zona': 'a',
        'leituras': {'N': 5, 'P': 20, 'K': 100, 'pH': 6.0},
        'severidade': 'CRITICA',
        'tipo_deficiencia': 'N',
        'status': 'PENDENTE',
    })

    # 1. GET /recomendacoes/a → Ureia 45% > 0 kg
    resp = client.get('/recomendacoes/a')
    assert resp.status_code == 200
    body = resp.json()
    assert body['zona'] == 'a'
    assert body['area_ha'] == 15.0
    assert 'N' in body['recomendacoes']
    rec_n = body['recomendacoes']['N']
    assert rec_n['produto'] == 'Ureia 45%'
    assert rec_n['quantidade_kg'] > 0
    assert rec_n['severidade'] in {'CRITICA', 'MODERADA'}

    quantidade_kg_recomendada = float(rec_n['quantidade_kg'])

    # 2. POST /aplicacoes — Oracle mockado pelo fixture oracle_mock
    payload = {
        'zona': 'a',
        'id_alerta': 1,
        'produto': rec_n['produto'],
        'quantidade_kg': quantidade_kg_recomendada,
        'aplicado_por': 'DRONE',
    }
    resp = client.post('/aplicacoes', json=payload)
    assert resp.status_code == 200
    assert resp.json() == {'ok': True}

    # 3. Verifica a chamada ao Oracle — SQL correto + binds corretos
    oracle_mock.cursor.execute.assert_called()
    sql_arg, binds_arg = oracle_mock.cursor.execute.call_args[0]
    assert 'INSERT INTO aplicacoes_fertilizante' in sql_arg
    # binds contêm todos os campos do body + id_missao=None
    assert binds_arg['produto'] == 'Ureia 45%'
    assert binds_arg['zona'] == 'a'
    assert binds_arg['quantidade_kg'] > 0
    assert binds_arg['quantidade_kg'] == pytest.approx(quantidade_kg_recomendada)
    assert binds_arg['aplicado_por'] == 'DRONE'
    assert binds_arg['id_alerta'] == 1
    assert 'id_missao' in binds_arg  # presente mesmo se None
