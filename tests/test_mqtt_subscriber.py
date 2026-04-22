"""Testes para src/mqtt/subscriber.py — handler _on_message."""
from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest


@pytest.fixture(autouse=True)
def _limpa_alert_table():
    """Zera a alert_table global entre testes."""
    from src.mqtt import subscriber
    subscriber.alert_table._records.clear()
    yield
    subscriber.alert_table._records.clear()


def _make_msg(topic: str, payload: dict):
    msg = MagicMock()
    msg.topic = topic
    msg.payload = json.dumps(payload).encode()
    return msg


def test_on_message_payload_npk_deficiente_gera_alerta(capsys):
    from src.mqtt.subscriber import _on_message, alert_table
    client = MagicMock()
    msg = _make_msg('farm/sensors/npk/a', {'n': 10, 'p': 20, 'k': 100})
    _on_message(client, None, msg)
    todos = alert_table.query_all()
    assert len(todos) == 1
    registro = todos[0]
    assert registro['zona'] == 'a'
    # publish chamado em farm/alerts/npk/a
    client.publish.assert_called_once()
    topic, payload = client.publish.call_args[0][0], client.publish.call_args[0][1]
    assert topic == 'farm/alerts/npk/a'

    # Fortificação: payload é JSON válido com chaves PT-BR esperadas
    decoded = json.loads(payload)
    chaves_esperadas = {
        'zona', 'momento', 'leituras', 'deficiencia',
        'tipo_deficiencia', 'severidade', 'status', 'id',
    }
    assert chaves_esperadas.issubset(decoded.keys())
    # Severidade publicada bate com a severidade em memória
    assert decoded['severidade'] == registro['severidade']
    # status inicial é sempre PENDENTE
    assert decoded['status'] == 'PENDENTE'
    # tipo_deficiencia contém N (N=10 abaixo do min_ideal=20)
    assert 'N' in decoded['tipo_deficiencia']
    # leituras preservam os valores enviados (mapeadas para chaves canônicas)
    assert decoded['leituras'] == {'N': 10, 'P': 20, 'K': 100}


def test_on_message_sem_deficiencia_nao_gera_alerta():
    from src.mqtt.subscriber import _on_message, alert_table
    client = MagicMock()
    msg = _make_msg('farm/sensors/npk/b', {'n': 30, 'p': 20, 'k': 100})
    _on_message(client, None, msg)
    assert alert_table.query_all() == []
    client.publish.assert_not_called()


def test_on_message_ph_so(capsys):
    from src.mqtt.subscriber import _on_message, alert_table
    client = MagicMock()
    # pH alto (>6.8) → EXCESSO
    msg = _make_msg('farm/sensors/ph/c', {'ph': 8.0})
    _on_message(client, None, msg)
    todos = alert_table.query_all()
    assert len(todos) == 1
    assert todos[0]['zona'] == 'c'


def test_on_message_payload_vazio_ignora():
    from src.mqtt.subscriber import _on_message, alert_table
    client = MagicMock()
    msg = _make_msg('farm/sensors/npk/a', {})
    _on_message(client, None, msg)
    assert alert_table.query_all() == []


def test_on_message_topico_irrelevante_ignorado():
    from src.mqtt.subscriber import _on_message, alert_table
    client = MagicMock()
    msg = _make_msg('farm/outros/xxx/a', {'n': 10})
    _on_message(client, None, msg)
    assert alert_table.query_all() == []
    client.publish.assert_not_called()


def test_on_message_json_invalido_catch_exception(capsys):
    from src.mqtt.subscriber import _on_message
    client = MagicMock()
    msg = MagicMock()
    msg.topic = 'farm/sensors/npk/a'
    msg.payload = b'{NAO EH JSON'
    # Não deve propagar — erro é capturado
    _on_message(client, None, msg)
    out = capsys.readouterr().out
    assert 'Erro processando' in out


def test_start_mqtt_subscriber_cria_cliente_e_thread(monkeypatch):
    """Testa que start_mqtt_subscriber cria um cliente mqtt e sobe thread."""
    from src.mqtt import subscriber

    fake_client = MagicMock()
    created = {}

    class FakeClient:
        def __init__(self, client_id=None):
            created['client_id'] = client_id
            for attr in ('username_pw_set', 'connect', 'subscribe', 'loop_forever'):
                setattr(self, attr, MagicMock())
            self.on_message = None

        def username_pw_set(self, *a, **k):
            fake_client.username_pw_set(*a, **k)

        def connect(self, *a, **k):
            fake_client.connect(*a, **k)

        def subscribe(self, *a, **k):
            fake_client.subscribe(*a, **k)

        def loop_forever(self):
            fake_client.loop_forever()

    monkeypatch.setattr(subscriber.mqtt, 'Client', FakeClient)

    # Thread daemon roda conexão em background — substituímos Thread.start
    # para executar inline e esperar finalizar
    import threading
    original_thread = threading.Thread
    captured_threads = []

    class InlineThread(original_thread):
        def start(self):
            captured_threads.append(self)
            # não roda — só queremos garantir que foi agendada

    monkeypatch.setattr(subscriber.threading, 'Thread', InlineThread)

    client = subscriber.start_mqtt_subscriber()
    assert client is not None
    assert len(captured_threads) == 1


def test_get_alert_table_retorna_mesma_instancia():
    from src.mqtt.subscriber import get_alert_table, alert_table
    assert get_alert_table() is alert_table
