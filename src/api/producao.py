"""
CRUD de Produção de Soja — microserviço para Tarefas 2 e 3.

- POST   /producao          cadastra novo registro (frontend envia aqui)
- GET    /producao          lista registros (R lê daqui para análise)
- GET    /producao/{id}     busca um registro
- DELETE /producao/{id}     remove
- GET    /producao/stats    estatísticas descritivas (fallback/consulta rápida)
- POST   /producao/seed     (idempotente) popula tabela a partir do JSON local
"""
from __future__ import annotations

import json
import os
import statistics
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

router = APIRouter(prefix='/producao', tags=['producao'])


class ProducaoBody(BaseModel):
    ano: int = Field(ge=1970, le=2100)
    estado: str = Field(min_length=2, max_length=2)
    regiao: Literal['Norte', 'Nordeste', 'Centro-Oeste', 'Sudeste', 'Sul']
    producao_mil_ton: float = Field(gt=0)
    produtividade_kg_ha: float = Field(gt=0)
    categoria_produtividade: Literal['Baixa', 'Média', 'Alta', 'Muito Alta']

    @field_validator('estado')
    @classmethod
    def uppercase_estado(cls, v: str) -> str:
        return v.upper()


class ProducaoRecord(ProducaoBody):
    id: int


def _row_to_dict(row: tuple) -> dict:
    return {
        'id': int(row[0]),
        'ano': int(row[1]),
        'estado': row[2],
        'regiao': row[3],
        'producao_mil_ton': float(row[4]),
        'produtividade_kg_ha': float(row[5]),
        'categoria_produtividade': row[6],
    }


@router.post('', status_code=201)
def cadastrar(body: ProducaoBody) -> ProducaoRecord:
    from db.connection import get_oracle_connection
    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            new_id = cur.var(int)
            cur.execute(
                """INSERT INTO producao_soja
                   (ano, estado, regiao, producao_mil_ton, produtividade_kg_ha, categoria_produtividade)
                   VALUES (:ano, :estado, :regiao, :producao_mil_ton, :produtividade_kg_ha, :categoria_produtividade)
                   RETURNING id INTO :new_id""",
                {**body.model_dump(), 'new_id': new_id},
            )
            conn.commit()
            return ProducaoRecord(id=int(new_id.getvalue()[0]), **body.model_dump())
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, f'Erro Oracle: {exc}')


@router.get('')
def listar(estado: str | None = None, ano: int | None = None) -> list[dict]:
    from db.connection import get_oracle_connection
    sql = (
        "SELECT id, ano, estado, regiao, producao_mil_ton, produtividade_kg_ha, "
        "categoria_produtividade FROM producao_soja"
    )
    filtros: list[str] = []
    binds: dict = {}
    if estado:
        filtros.append('estado = :estado')
        binds['estado'] = estado.upper()
    if ano is not None:
        filtros.append('ano = :ano')
        binds['ano'] = ano
    if filtros:
        sql += ' WHERE ' + ' AND '.join(filtros)
    sql += ' ORDER BY ano, estado'

    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            cur.execute(sql, binds)
            return [_row_to_dict(r) for r in cur.fetchall()]
    except Exception as exc:
        raise HTTPException(500, f'Erro Oracle: {exc}')


@router.get('/stats')
def estatisticas() -> dict:
    """Resumo descritivo calculado em Python (espelho do que o R computa)."""
    from db.connection import get_oracle_connection
    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            cur.execute('SELECT producao_mil_ton, categoria_produtividade FROM producao_soja')
            linhas = cur.fetchall()
    except Exception as exc:
        raise HTTPException(500, f'Erro Oracle: {exc}')

    if not linhas:
        return {'total': 0}

    producao = [float(r[0]) for r in linhas]
    categorias = [r[1] for r in linhas]

    ordenada = sorted(producao)
    def q(p: float) -> float:
        idx = (len(ordenada) - 1) * p
        lo = int(idx)
        hi = min(lo + 1, len(ordenada) - 1)
        return ordenada[lo] + (ordenada[hi] - ordenada[lo]) * (idx - lo)

    cat_freq: dict = {}
    for c in categorias:
        cat_freq[c] = cat_freq.get(c, 0) + 1

    return {
        'total': len(producao),
        'producao_mil_ton': {
            'media': round(statistics.mean(producao), 2),
            'mediana': round(statistics.median(producao), 2),
            'moda': round(statistics.mode(producao), 2) if producao else None,
            'desvio_padrao': round(statistics.stdev(producao), 2) if len(producao) > 1 else 0.0,
            'variancia': round(statistics.variance(producao), 2) if len(producao) > 1 else 0.0,
            'amplitude': round(max(producao) - min(producao), 2),
            'min': round(min(producao), 2),
            'max': round(max(producao), 2),
            'q1': round(q(0.25), 2),
            'q2': round(q(0.50), 2),
            'q3': round(q(0.75), 2),
        },
        'categoria_produtividade': cat_freq,
    }


@router.get('/{record_id}')
def obter(record_id: int) -> dict:
    from db.connection import get_oracle_connection
    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                'SELECT id, ano, estado, regiao, producao_mil_ton, produtividade_kg_ha, '
                'categoria_produtividade FROM producao_soja WHERE id = :id',
                {'id': record_id},
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(404, f'registro {record_id} não encontrado')
            return _row_to_dict(row)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, f'Erro Oracle: {exc}')


@router.delete('/{record_id}', status_code=204)
def remover(record_id: int) -> None:
    from db.connection import get_oracle_connection
    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            cur.execute('DELETE FROM producao_soja WHERE id = :id', {'id': record_id})
            if cur.rowcount == 0:
                raise HTTPException(404, f'registro {record_id} não encontrado')
            conn.commit()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, f'Erro Oracle: {exc}')


def seed_from_json(force: bool = False) -> dict:
    """Popula a tabela a partir de producao_soja.json — idempotente."""
    from db.connection import get_oracle_connection

    caminho = Path(os.getenv('SOJA_DATA_PATH', '/app/data/producao_soja.json'))
    if not caminho.exists():
        return {'ok': False, 'error': f'arquivo não encontrado: {caminho}'}

    registros = json.loads(caminho.read_text(encoding='utf-8'))

    with get_oracle_connection() as conn:
        cur = conn.cursor()
        cur.execute('SELECT COUNT(*) FROM producao_soja')
        existing = cur.fetchone()[0]

        if existing > 0 and not force:
            return {'ok': True, 'skipped': True, 'existing': existing}

        if force:
            cur.execute('DELETE FROM producao_soja')

        cur.executemany(
            """INSERT INTO producao_soja
               (ano, estado, regiao, producao_mil_ton, produtividade_kg_ha, categoria_produtividade)
               VALUES (:ano, :estado, :regiao, :producao_mil_ton, :produtividade_kg_ha, :categoria_produtividade)""",
            [
                {
                    'ano': int(r['ano']),
                    'estado': r['estado'],
                    'regiao': r['regiao'],
                    'producao_mil_ton': float(r['producao_mil_ton']),
                    'produtividade_kg_ha': float(r['produtividade_kg_ha']),
                    'categoria_produtividade': r['categoria_produtividade'],
                }
                for r in registros
            ],
        )
        conn.commit()
        return {'ok': True, 'inserted': len(registros)}


@router.post('/seed')
def endpoint_seed(force: bool = False) -> dict:
    return seed_from_json(force=force)
