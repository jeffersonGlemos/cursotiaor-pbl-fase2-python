import json
import os
import threading
import paho.mqtt.client as mqtt
from src.agro.analysis import calculate_deficiency, build_alert, LIMITES_SOJA
from src.agro.memory_table import AlertMemoryTable

alert_table = AlertMemoryTable()
_mqtt_client = None


def get_alert_table() -> AlertMemoryTable:
    return alert_table


def _on_message(client, userdata, msg):
    try:
        topic = msg.topic
        payload = json.loads(msg.payload.decode())
        parts = topic.split('/')

        if topic.startswith('farm/sensors/npk/') or topic.startswith('farm/sensors/ph/'):
            zona = parts[3]
            # Montar leituras combinando NPK e pH
            leituras = {}
            if 'n' in payload: leituras['N'] = payload['n']
            if 'p' in payload: leituras['P'] = payload['p']
            if 'k' in payload: leituras['K'] = payload['k']
            if 'ph' in payload: leituras['pH'] = payload['ph']

            if not leituras:
                return

            deficiencia = calculate_deficiency(leituras, LIMITES_SOJA)
            if not deficiencia:
                return  # Sem deficiência, sem alerta

            alert = build_alert(zona, leituras, deficiencia)
            alert_table.insert(alert)

            # Publicar alerta no EMQX para o Elysia repassar ao frontend
            alert_payload = json.dumps(alert)
            client.publish(f'farm/alerts/npk/{zona}', alert_payload, retain=False)

    except Exception as e:
        print(f'[mqtt] Erro processando mensagem em {msg.topic}: {e}')


def start_mqtt_subscriber():
    global _mqtt_client
    host = os.getenv('EMQX_HOST', 'localhost')
    port = int(os.getenv('EMQX_PORT', '1883'))
    username = os.getenv('MQTT_USERNAME', 'farmtech')
    password = os.getenv('MQTT_PASSWORD', 'farmtech')

    _mqtt_client = mqtt.Client(client_id=f'farmtech-agro-{os.getpid()}')
    _mqtt_client.username_pw_set(username, password)
    _mqtt_client.on_message = _on_message

    def connect():
        try:
            _mqtt_client.connect(host, port, keepalive=60)
            _mqtt_client.subscribe([
                ('farm/sensors/npk/+', 0),
                ('farm/sensors/ph/+', 0),
            ])
            _mqtt_client.loop_forever()
        except Exception as e:
            print(f'[mqtt] Conexão falhou: {e}')

    thread = threading.Thread(target=connect, daemon=True)
    thread.start()
    return _mqtt_client
