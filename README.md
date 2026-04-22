# FarmTech Agro — Serviço Python

> **JeffersonGonçalvesLemos_RM572399_fase2_cap7**
> Fase 2 · Capítulo 7 · FIAP — Inteligência Artificial para o Agro

Microserviço FastAPI responsável pelo monitoramento agronômico de soja via sensores NPK/pH, alertas em memória, simulação de drone e integração com Oracle XE. Compõe a stack **FarmTech Monitor** junto com o backend Elysia/Bun, frontend React e broker EMQX.

---

## Screenshots do sistema

**Mapa com pivôs de irrigação em operação normal**

![Mapa com pivôs](img.png)

**Pivôs com irrigação ativa e simulação de chuva ligada**

![Pivôs irrigando com chuva](img_1.png)

Os pivôs são círculos giratórios animados sobre imagem de satélite (Esri World Imagery). O painel lateral mostra sensores ESP32, controle de irrigação em tempo real via MQTT e regras automáticas baseadas em leituras NPK/pH.

---

## Arquitetura

```
EMQX (MQTT)
  │
  ├─ farm/sensors/npk/{zona}  ←── sensores ESP32 publicam N, P, K
  ├─ farm/sensors/ph/{zona}   ←── sensores ESP32 publicam pH
  │
  └─▶ subscriber.py           → calcula deficiências → AlertMemoryTable (deque)
                              → publica farm/alerts/npk/{zona}
                              → Elysia repassa via WebSocket ao frontend

FastAPI (uvicorn :8000)
  ├─ /alertas                 → lista todos os alertas em memória
  ├─ /alertas/{zona}          → alertas por zona
  ├─ /recomendacoes/{zona}    → NPK recomendado por zona
  ├─ /aplicacoes              → registra aplicação de fertilizante (Oracle)
  ├─ /drone/despachar         → inicia missão do drone (background task)
  ├─ /drone/status            → estado atual da missão
  ├─ /relatorios/exportar     → exporta JSON + TXT dos alertas
  ├─ /historico/*             → histórico de leituras dos pivôs (Oracle)
  ├─ /roi/{zona}              → relatório ROI por zona
  └─ /estatisticas/*          → análise estatística produção soja (Oracle)

Oracle XE (XEPDB1)
  ├─ historico_pivo           → snapshots periódicos de leituras dos pivôs
  ├─ alertas_npk              → alertas persistidos
  ├─ aplicacoes_fertilizante  → registro de insumos aplicados
  ├─ missoes_drone            → log de cada missão
  └─ producao_soja            → dataset CONAB 2018-2024 (70 registros)
```

---

## Tópicos MQTT

| Tópico | Direção | Payload |
|--------|---------|---------|
| `farm/sensors/npk/{zona}` | sensores → broker | `{"n": float, "p": float, "k": float}` |
| `farm/sensors/ph/{zona}` | sensores → broker | `{"ph": float}` |
| `farm/alerts/npk/{zona}` | python → broker | alerta completo (ver abaixo) |
| `farm/drone/telemetry` | python → broker | telemetria da missão |
| `farm/drone/status` | python → broker | estado atual do drone |

**Payload de alerta NPK:**
```json
{
  "id": "uuid",
  "zona": "a",
  "momento": "2026-04-21T23:00:00+00:00",
  "leituras": {"N": 10.0, "P": 20.0, "K": 100.0},
  "deficiencia": {"N": 10.0},
  "tipo_deficiencia": "N",
  "severidade": "CRITICA",
  "status": "PENDENTE"
}
```

**Payload de telemetria do drone:**
```json
{
  "lat": -12.447,
  "lng": -55.570,
  "altitude": 80.0,
  "velocidade": 12.5,
  "bateria": 95,
  "estado": "VOANDO",
  "cargo": "Fertilizante NPK",
  "id_missao": "uuid",
  "momento": "2026-04-21T23:01:00+00:00"
}
```

---

## Pivôs de irrigação

O conceito de **pivô** representa um sistema de irrigação circular com braço giratório (pivot central). Cada pivô tem:

- Coordenadas `lat/lng` do centro
- `radiusM` — raio em metros (40–2000 m)
- `group` — `norte` ou `sul` (agrupa por região da fazenda)
- `startDeg` — ângulo inicial do braço (0–360°)
- `speedDegPerSec` — velocidade de rotação (°/s), animada no mapa

Os 7 pivôs da fazenda ficam em Mato Grosso (região de Querência), cobrindo ~2.700 ha de soja. O frontend exibe a rotação em tempo real via WebSocket; o backend Elysia atualiza `humidity`, `temp`, `ph`, `n`, `p`, `k` e `pumpState` conforme os sensores publicam no EMQX.

**Zonas dos pivôs:** cada pivô corresponde a uma zona de sensor (`a`, `b`, `c` ...). Quando o sensor da zona publica valores fora dos limites ideais, o serviço Python gera um alerta e o frontend acende o indicador de status do pivô.

---

## Limites ideais para soja (`LIMITES_SOJA`)

| Nutriente | Unidade | Mín ideal | Máx ideal | Produto corretivo | Taxa (kg/ha/unidade) |
|-----------|---------|-----------|-----------|-------------------|----------------------|
| N | mg/kg | 20.0 | 50.0 | Ureia 45% | 2,5 |
| P | mg/kg | 15.0 | 35.0 | Superfosfato Simples | 3,0 |
| K | mg/kg | 80.0 | 150.0 | Cloreto de Potássio | 1,8 |
| pH | pH | 5,5 | 6,8 | Calcário Dolomítico | 500,0 |

Severidade:
- **MODERADA** — déficit < 50% do valor mínimo
- **CRITICA** — déficit ≥ 50% do valor mínimo
- **EXCESSO** — valor acima do máximo ideal

---

## Simulação do drone

O drone percorre uma missão em 15 legs com estado evoluindo em:

```
PARADO → DESPACHADO → DECOLANDO → VOANDO → ENTREGANDO → RETORNANDO → POUSANDO → POUSADO
```

A função `plan_mission(runway_coords, pivot)` calcula automaticamente as legs a partir das coordenadas reais da pista (GeoJSON `LineString`) e do pivô alvo. A fase **ENTREGANDO** sobrevoa o pivô em padrão cruz (N-S + L-O) a 25 m de altitude para simular aplicação de fertilizante.

Telemetria publicada a cada 1,5 s em `farm/drone/telemetry`. Missão total ~110 s.

Para despachar via API:
```bash
curl -X POST http://localhost/python/drone/despachar \
  -H "Content-Type: application/json" \
  -d '{"id_zona": "p1", "cargo": "Fertilizante NPK"}'
```

---

## Dados simulados

Os sensores são simulados via MQTT com `paho-mqtt`. Exemplo de publicação:

```python
import paho.mqtt.publish as publish

# Sensor NPK da zona A — déficit crítico de N
publish.single(
    'farm/sensors/npk/a',
    payload='{"n": 10, "p": 20, "k": 100}',
    hostname='localhost', port=1883,
    auth={'username': 'farmtech', 'password': 'farmtech123'}
)

# Sensor pH da zona A
publish.single(
    'farm/sensors/ph/a',
    payload='{"ph": 5.0}',
    hostname='localhost', port=1883,
    auth={'username': 'farmtech', 'password': 'farmtech123'}
)
```

O serviço Python detecta as deficiências, gera alertas em memória (`AlertMemoryTable` — `deque` circular com máx. 100 entradas por zona) e republica em `farm/alerts/npk/{zona}` para o frontend.

---

## Schema Oracle (PT-BR)

```sql
-- Histórico de leituras dos pivôs
CREATE TABLE historico_pivo (
  id           NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  id_pivo      VARCHAR2(50),
  umidade      NUMBER(5,2),
  temperatura  NUMBER(5,2),
  ph           NUMBER(4,2),
  n            NUMBER(6,2),
  p            NUMBER(6,2),
  k            NUMBER(6,2),
  estado_bomba VARCHAR2(10) CHECK (estado_bomba IN ('ON','OFF')),
  capturado_em TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP
);

-- Alertas NPK gerados pelo serviço Python
CREATE TABLE alertas_npk (
  id_alerta       NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  zona            VARCHAR2(50),
  tipo_deficiencia VARCHAR2(100),
  severidade      VARCHAR2(20),
  momento_alerta  TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP
);

-- Aplicações de fertilizante registradas manualmente ou via drone
CREATE TABLE aplicacoes_fertilizante (
  id            NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  zona          VARCHAR2(50),
  id_alerta     NUMBER,
  id_missao     NUMBER,
  produto       VARCHAR2(100),
  quantidade_kg NUMBER(10,2),
  aplicado_por  VARCHAR2(50) DEFAULT 'MANUAL',
  momento_aplicacao TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP
);

-- Log de missões do drone
CREATE TABLE missoes_drone (
  id_missao   NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  zona        VARCHAR2(50),
  estado      VARCHAR2(20) CHECK (estado IN (
                'PARADO','DESPACHADO','DECOLANDO','VOANDO',
                'ENTREGANDO','RETORNANDO','POUSANDO','POUSADO')),
  despachado_em TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP,
  concluido_em  TIMESTAMP WITH TIME ZONE
);

-- Dataset CONAB produção soja 2018-2024
CREATE TABLE producao_soja (
  id         NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  estado     VARCHAR2(50),
  safra      VARCHAR2(10),
  area_ha    NUMBER(12,2),
  producao_t NUMBER(12,2),
  produtividade_kg_ha NUMBER(10,2)
);
```

---

## API — Endpoints principais

| Método | Rota | Descrição |
|--------|------|-----------|
| GET | `/alertas` | Lista todos os alertas em memória |
| GET | `/alertas/{zona}` | Alertas filtrados por zona |
| GET | `/recomendacoes/{zona}` | Recomendação de fertilizante |
| POST | `/aplicacoes` | Registra aplicação no Oracle |
| POST | `/drone/despachar` | Despacha drone para missão |
| GET | `/drone/status` | Estado atual da missão |
| GET | `/relatorios/exportar` | Exporta alertas em JSON + TXT |
| GET | `/historico` | Histórico de leituras dos pivôs |
| GET | `/roi/{zona}` | ROI por zona |
| GET | `/estatisticas/resumo` | Estatísticas gerais produção soja |
| GET | `/estatisticas/por-estado` | Produção agregada por estado |
| GET | `/estatisticas/por-ano` | Série histórica por safra |
| GET | `/estatisticas/distribuicao-produtividade` | Distribuição de produtividade |
| GET | `/health` | Health check |

---

## Testes

**186 testes · 95% cobertura de linhas · 94% cobertura de branches**

```
src/agro/analysis.py            100%
src/agro/memory_table.py        100%
src/drone/simulator.py          100%
src/agro/backend_client.py      100%
src/api/history.py              100%
src/api/roi.py                  100%
src/reports/exporter.py         100%
src/api/routes.py                97%
src/api/producao.py              98%
src/cli.py                       95%
src/mqtt/subscriber.py           88%
src/main.py                      92%
─────────────────────────────────────
TOTAL (880 linhas)               95%
```

Destaques da suíte:

- **`test_integration_mqtt_flow.py`** — `FakeBroker` simula o EMQX completo: publica sensor → verifica alerta gerado → verifica GET `/alertas`; também valida caso sem deficiência (sem alerta).
- **`test_analysis.py`** — 8 casos parametrizados cobrindo fronteiras de severidade (N=10 documenta comportamento `>` vs `>=`).
- **`test_drone_simulator_dispatch.py`** — valida >20 publicações de telemetria, estado final `POUSADO`, bateria em [5, 100].
- **`test_api_roi.py`** — 7 casos para clamping de dias com assertiva exata dos binds Oracle.

```bash
# Rodar todos os testes
cd python-agro
python -m pytest

# Com cobertura
python -m pytest --cov=src --cov-report=term-missing
```

---

## Como executar

### Com Docker Compose (recomendado)

```bash
cd 1-semestre/Cap-2
docker compose up
```

Serviços disponíveis:
- `http://localhost` → frontend React
- `http://localhost/api/*` → backend Elysia
- `http://localhost/python/*` → este serviço FastAPI
- `http://localhost:8080` → Traefik dashboard
- `http://localhost:18083` → EMQX dashboard (admin/public)

### Apenas o serviço Python local

```bash
cd python-agro
pip install -e ".[dev]"

EMQX_HOST=localhost \
ORACLE_DSN=localhost:1521/XEPDB1 \
uvicorn src.main:app --reload --port 8000
```

---

## Estrutura de pastas

```
python-agro/
├── db/
│   ├── connection.py       # Conexão Oracle XE via python-oracledb
│   └── schema.sql          # DDL PT-BR (tabelas: historico_pivo, alertas_npk, ...)
├── src/
│   ├── main.py             # FastAPI app + lifespan (schema, seed, MQTT, snapshot)
│   ├── agro/
│   │   ├── analysis.py     # LIMITES_SOJA, calculate_deficiency, build_alert
│   │   ├── memory_table.py # AlertMemoryTable (deque circular, maxlen=100)
│   │   ├── backend_client.py # Busca pivôs e geo-features do backend Elysia
│   │   └── snapshots.py    # Job periódico: snapshot das leituras → Oracle
│   ├── api/
│   │   ├── routes.py       # /alertas, /recomendacoes, /aplicacoes, /drone/*
│   │   ├── history.py      # /historico — histórico dos pivôs
│   │   ├── producao.py     # /producao — CRUD dataset soja CONAB
│   │   └── roi.py          # /roi — retorno sobre investimento por zona
│   ├── drone/
│   │   └── simulator.py    # plan_mission + dispatch_drone (15 legs, ~110s)
│   ├── mqtt/
│   │   └── subscriber.py   # Escuta farm/sensors/npk/+ e farm/sensors/ph/+
│   ├── reports/
│   │   └── exporter.py     # Exporta alertas em JSON e TXT
│   └── cli.py              # CLI interativa (menu de alertas, drone, exportação)
├── tests/                  # 186 testes, 95% cobertura
│   ├── conftest.py
│   ├── test_integration_mqtt_flow.py
│   ├── test_analysis.py
│   ├── test_drone_simulator_dispatch.py
│   └── ...
├── Dockerfile
└── pyproject.toml
```

---

## Stack

| Componente | Tecnologia |
|------------|-----------|
| Framework | FastAPI + uvicorn |
| Runtime | Python 3.12 |
| Banco de dados | Oracle XE 21c (python-oracledb) |
| Broker MQTT | EMQX 5 (paho-mqtt) |
| Containerização | Docker + Docker Compose |
| Testes | pytest 8 + pytest-asyncio + httpx |
| Análise estatística | R 4.x (script `r/analise_soja.R`) |

---

## Autor

**Jefferson Gonçalves Lemos** · RM: 572399 · Fase 2 · Capítulo 7  
FIAP — Inteligência Artificial para o Agro  
`JeffersonGonçalvesLemos_RM572399_fase2_cap7`
