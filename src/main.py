from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import os

from src.api.routes import router, stats_router, init_routes
from src.api.producao import router as producao_router, seed_from_json
from src.api.history import router as history_router
from src.api.roi import router as roi_router
from src.agro.snapshots import start_snapshot_job
from src.mqtt.subscriber import start_mqtt_subscriber, get_alert_table


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        from db.connection import init_schema
        init_schema()
        print('[oracle] schema OK')
    except Exception as exc:
        print(f'[oracle] schema init falhou: {exc}')

    try:
        result = seed_from_json()
        print(f'[oracle] seed producao_soja: {result}')
    except Exception as exc:
        print(f'[oracle] seed pulado: {exc}')

    mqtt_client = start_mqtt_subscriber()
    alert_table = get_alert_table()
    init_routes(alert_table, mqtt_client)

    start_snapshot_job()

    yield


app = FastAPI(title='FarmTech Serviço Agro', lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv('CORS_ORIGIN', 'http://localhost:5173')],
    allow_methods=['*'],
    allow_headers=['*'],
)

app.include_router(router)
app.include_router(stats_router)
app.include_router(producao_router)
app.include_router(history_router)
app.include_router(roi_router)


@app.get('/health')
def health():
    return {'status': 'ok', 'timestamp': datetime.now(timezone.utc).isoformat()}
