from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from datetime import datetime, timezone
import threading

from src.agro.analysis import calculate_deficiency, recommend_fertilizer, LIMITES_SOJA
from src.agro.memory_table import AlertMemoryTable
from src.reports.exporter import export_alerts_json, export_applications_txt

router = APIRouter()

# Estado global (injetado pelo main.py)
_alert_table: AlertMemoryTable | None = None
_mqtt_client = None
# Lock garante exclusão mútua entre requisições concorrentes de /drone/despachar
# (FastAPI pode rodar com múltiplos workers).
_drone_lock = threading.Lock()


def init_routes(alert_table: AlertMemoryTable, mqtt_client):
    global _alert_table, _mqtt_client
    _alert_table = alert_table
    _mqtt_client = mqtt_client


@router.get('/alertas')
def list_alerts():
    return _alert_table.query_all() if _alert_table else []


@router.get('/alertas/{zona}')
def list_alerts_by_zone(zona: str):
    return _alert_table.query_by_zone(zona) if _alert_table else []


@router.get('/recomendacoes/{zona}')
def get_recommendations(zona: str):
    area_ha = 15.0

    # Pegar última leitura da zona em memória
    recent = _alert_table.query_by_zone(zona)[-1:] if _alert_table else []
    if not recent:
        return {'zona': zona, 'mensagem': 'Sem leituras recentes', 'recomendacoes': {}}

    last = recent[0]
    deficiencia = calculate_deficiency(last.get('leituras', {}), LIMITES_SOJA)
    recomendacoes = recommend_fertilizer(deficiencia, area_ha)
    return {'zona': zona, 'recomendacoes': recomendacoes, 'area_ha': area_ha}


class ApplicationBody(BaseModel):
    zona: str
    id_alerta: int | None = None
    id_missao: int | None = None
    produto: str
    quantidade_kg: float
    aplicado_por: str = 'MANUAL'


@router.post('/aplicacoes')
def register_application(body: ApplicationBody):
    from db.connection import get_oracle_connection
    try:
        with get_oracle_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO aplicacoes_fertilizante
                  (zona, id_alerta, id_missao, produto, quantidade_kg, aplicado_por)
                VALUES
                  (:zona, :id_alerta, :id_missao, :produto, :quantidade_kg, :aplicado_por)
            """, body.model_dump())
            conn.commit()
        return {'ok': True}
    except Exception as e:
        raise HTTPException(500, str(e))


class DroneDispatchBody(BaseModel):
    id_zona: str
    id_alerta: int | None = None
    cargo: str = 'Fertilizante'


@router.post('/drone/despachar')
def dispatch_drone_endpoint(body: DroneDispatchBody, background_tasks: BackgroundTasks):
    # Tentativa atômica de adquirir o lock — se outra requisição ganhou, 409.
    if not _drone_lock.acquire(blocking=False):
        raise HTTPException(409, 'Drone já em missão')

    try:
        from src.drone.simulator import dispatch_drone, plan_mission
        from src.agro.backend_client import (
            fetch_pivots, fetch_geo_features, find_pivot, first_runway,
        )

        pivots = fetch_pivots()
        features = fetch_geo_features()

        pivot = find_pivot(pivots, body.id_zona)
        if pivot is None:
            raise HTTPException(404, f'pivô {body.id_zona!r} não encontrado no backend')

        runway = first_runway(features)
        if runway is None:
            raise HTTPException(412, 'nenhuma pista cadastrada — desenhe uma no mapa primeiro')

        legs = plan_mission(runway['coords'], pivot)

        id_missao = _create_drone_mission(body.id_zona, body.id_alerta, body.cargo)

        def on_complete(mid: int):
            try:
                if mid:
                    _complete_drone_mission(mid, body.id_zona, body.cargo, body.id_alerta)
            finally:
                _drone_lock.release()

        dispatch_drone(legs, body.cargo, id_missao or 0, _mqtt_client, on_complete)
        return {
            'ok': True,
            'id_missao': id_missao,
            'zona': body.id_zona,
            'pista': runway['id'],
            'legs': len(legs),
        }
    except Exception:
        # Se algo explodir antes de entregar o lock ao callback, libera aqui.
        _drone_lock.release()
        raise


@router.get('/drone/status')
def drone_status():
    return {'ativo': _drone_lock.locked()}


def _create_drone_mission(zona: str, id_alerta: int | None, cargo: str) -> int | None:
    """Insere missoes_drone e retorna o id; None se Oracle estiver fora."""
    from db.connection import get_oracle_connection
    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            new_id = cur.var(int)
            cur.execute(
                """INSERT INTO missoes_drone (id_alerta, zona, status, despachado_em, cargo)
                   VALUES (:id_alerta, :zona, 'DESPACHADO', CURRENT_TIMESTAMP, :cargo)
                   RETURNING id INTO :new_id""",
                {'id_alerta': id_alerta, 'zona': zona, 'cargo': cargo, 'new_id': new_id},
            )
            conn.commit()
            return int(new_id.getvalue()[0])
    except Exception as exc:
        print(f'[drone] create_mission falhou: {exc}')
        return None


def _complete_drone_mission(id_missao: int, zona: str, cargo: str, id_alerta: int | None) -> None:
    """Marca missão como POUSADO e registra aplicação de fertilizante rastreável à missão."""
    if not id_missao:
        return
    from db.connection import get_oracle_connection
    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """UPDATE missoes_drone
                      SET status = 'POUSADO', concluido_em = CURRENT_TIMESTAMP
                    WHERE id = :id""",
                {'id': id_missao},
            )
            cur.execute(
                """INSERT INTO aplicacoes_fertilizante
                     (zona, id_alerta, id_missao, produto, quantidade_kg, aplicado_por)
                   VALUES (:zona, :id_alerta, :id_missao, :produto, :qty, 'DRONE')""",
                {
                    'zona': zona,
                    'id_alerta': id_alerta,
                    'id_missao': id_missao,
                    'produto': cargo,
                    'qty': 50.0,
                },
            )
            conn.commit()
    except Exception as exc:
        print(f'[drone] complete_mission falhou: {exc}')


@router.get('/relatorios/exportar')
def export_report():
    alerts = _alert_table.query_all() if _alert_table else []
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')

    json_path = f'reports/alertas_{timestamp}.json'
    txt_path = f'reports/aplicacoes_{timestamp}.txt'

    export_alerts_json(alerts, json_path)
    export_applications_txt([], txt_path)  # Aplicações viriam do Oracle

    return {
        'arquivo_json': json_path,
        'arquivo_txt': txt_path,
        'total_alertas': len(alerts),
    }


# ---------------------------------------------------------------------------
# Router de estatísticas — Tarefa 6.3 (lê direto do Oracle — producao_soja)
# ---------------------------------------------------------------------------

stats_router = APIRouter(prefix='/estatisticas')


@stats_router.get('/resumo')
def stats_summary():
    from db.connection import get_oracle_connection
    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            cur.execute('SELECT producao_mil_ton FROM producao_soja')
            valores = [float(r[0]) for r in cur.fetchall()]
    except Exception:
        return {}

    if not valores:
        return {}

    ordenada = sorted(valores)
    n = len(ordenada)

    def q(p: float) -> float:
        idx = (n - 1) * p
        lo = int(idx)
        hi = min(lo + 1, n - 1)
        return ordenada[lo] + (ordenada[hi] - ordenada[lo]) * (idx - lo)

    media = sum(valores) / n
    variancia = sum((v - media) ** 2 for v in valores) / (n - 1) if n > 1 else 0.0
    desvio = variancia ** 0.5

    return {
        'media':   round(media, 2),
        'mediana': round(q(0.50), 2),
        'desvio':  round(desvio, 2),
        'q1':      round(q(0.25), 2),
        'q3':      round(q(0.75), 2),
        'min':     round(ordenada[0], 2),
        'max':     round(ordenada[-1], 2),
    }


@stats_router.get('/por-estado')
def stats_by_state():
    from db.connection import get_oracle_connection
    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                'SELECT estado, SUM(producao_mil_ton) FROM producao_soja '
                'GROUP BY estado ORDER BY SUM(producao_mil_ton) DESC'
            )
            return [
                {'estado': r[0], 'producao_mil_ton': round(float(r[1]), 2)}
                for r in cur.fetchall()
            ]
    except Exception:
        return []


@stats_router.get('/por-ano')
def stats_by_year():
    from db.connection import get_oracle_connection
    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                'SELECT ano, SUM(producao_mil_ton) FROM producao_soja '
                'GROUP BY ano ORDER BY ano'
            )
            return [
                {'ano': int(r[0]), 'producao_mil_ton': round(float(r[1]), 2)}
                for r in cur.fetchall()
            ]
    except Exception:
        return []


@stats_router.get('/distribuicao-produtividade')
def stats_productivity():
    from db.connection import get_oracle_connection
    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                'SELECT categoria_produtividade, COUNT(*) FROM producao_soja '
                'GROUP BY categoria_produtividade ORDER BY COUNT(*) DESC'
            )
            return [
                {'categoria': r[0], 'contagem': int(r[1])}
                for r in cur.fetchall()
            ]
    except Exception:
        return []
