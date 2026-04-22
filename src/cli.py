"""
CLI interativo FarmTech Agro — Tarefa 2 (FIAP, Fase 1, Capítulo 3).

Requisitos acadêmicos atendidos:
  - Subalgoritmos: funções com passagem de parâmetros (reusa src/agro/analysis.py)
  - Estruturas: tuple (LIMITES_SOJA), list (menu, regiões), dict (leituras, resultados)
  - Arquivos: leitura de JSON (producao_soja.json) + gravação de relatório TXT
  - Banco Oracle: consulta e inserção em alertas_npk e aplicacoes_fertilizante
  - Validação de entrada: todos os prompts tratam tipos indesejados

Uso:
  python -m src.cli
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from src.agro.analysis import (
    LIMITES_SOJA,
    build_alert,
    calculate_deficiency,
    recommend_fertilizer,
)


# ─────────────────────────────────────────────────────────────
# Utilidades de entrada validada
# ─────────────────────────────────────────────────────────────
def ler_float(label: str, minimo: float | None = None, maximo: float | None = None) -> float:
    while True:
        bruto = input(f"  {label}: ").strip().replace(",", ".")
        try:
            valor = float(bruto)
        except ValueError:
            print("  ✗ valor inválido — digite um número (ex: 15.3)")
            continue
        if minimo is not None and valor < minimo:
            print(f"  ✗ valor deve ser ≥ {minimo}")
            continue
        if maximo is not None and valor > maximo:
            print(f"  ✗ valor deve ser ≤ {maximo}")
            continue
        return valor


def ler_int(label: str, minimo: int | None = None, maximo: int | None = None) -> int:
    while True:
        bruto = input(f"  {label}: ").strip()
        if not bruto.lstrip("-").isdigit():
            print("  ✗ valor inválido — digite um inteiro")
            continue
        valor = int(bruto)
        if minimo is not None and valor < minimo:
            print(f"  ✗ valor deve ser ≥ {minimo}")
            continue
        if maximo is not None and valor > maximo:
            print(f"  ✗ valor deve ser ≤ {maximo}")
            continue
        return valor


def ler_zona() -> str:
    zonas_validas = ["a", "b", "c"]
    while True:
        z = input("  Zona (a/b/c): ").strip().lower()
        if z in zonas_validas:
            return z
        print(f"  ✗ zona deve ser uma de: {zonas_validas}")


def ler_texto(label: str, obrigatorio: bool = True) -> str:
    while True:
        valor = input(f"  {label}: ").strip()
        if valor or not obrigatorio:
            return valor
        print("  ✗ campo obrigatório")


# ─────────────────────────────────────────────────────────────
# Opção 1 — calcular deficiência
# ─────────────────────────────────────────────────────────────
def opcao_calcular_deficiencia() -> None:
    print("\n── Cálculo de Deficiência NPK/pH ──")
    leituras: dict = {
        "N":  ler_float("Nitrogênio N (mg/kg)", minimo=0, maximo=200),
        "P":  ler_float("Fósforo P (mg/kg)",    minimo=0, maximo=200),
        "K":  ler_float("Potássio K (mg/kg)",   minimo=0, maximo=500),
        "pH": ler_float("pH do solo",           minimo=0, maximo=14),
    }
    deficiencia = calculate_deficiency(leituras, LIMITES_SOJA)

    if not deficiencia:
        print("\n  ✓ Nenhuma deficiência encontrada — solo dentro das faixas ideais.")
        return

    print(f"\n  ⚠ {len(deficiencia)} anomalia(s):")
    for nutriente, info in deficiencia.items():
        print(f"    • {nutriente}: {info['value']} {info['unit']} → {info['severidade']}")
        if "deficit" in info:
            print(f"      déficit de {info['deficit']} {info['unit']} (mín ideal {info['min_ideal']})")
        elif "excesso" in info:
            print(f"      excesso de {info['excesso']} {info['unit']} (máx ideal {info['max_ideal']})")


# ─────────────────────────────────────────────────────────────
# Opção 2 — recomendação de fertilizante
# ─────────────────────────────────────────────────────────────
def opcao_recomendar() -> None:
    print("\n── Recomendação de Fertilizante ──")
    area = ler_float("Área da zona (hectares)", minimo=0.01, maximo=10000)
    leituras = {
        "N":  ler_float("N (mg/kg)",  minimo=0, maximo=200),
        "P":  ler_float("P (mg/kg)",  minimo=0, maximo=200),
        "K":  ler_float("K (mg/kg)",  minimo=0, maximo=500),
        "pH": ler_float("pH",         minimo=0, maximo=14),
    }
    deficiencia = calculate_deficiency(leituras, LIMITES_SOJA)
    recomendacoes = recommend_fertilizer(deficiencia, area)

    if not recomendacoes:
        print("\n  ✓ Sem necessidade de aplicação.")
        return

    print(f"\n  Recomendações para {area} ha:")
    total_kg = 0.0
    for nutriente, r in recomendacoes.items():
        print(f"    • {nutriente} → {r['produto']}: {r['quantidade_kg']} kg ({r['severidade']})")
        total_kg += r["quantidade_kg"]
    print(f"  Total: {round(total_kg, 2)} kg")


# ─────────────────────────────────────────────────────────────
# Opção 3 — listar alertas pendentes no Oracle
# ─────────────────────────────────────────────────────────────
def opcao_listar_alertas() -> None:
    print("\n── Alertas Pendentes (Oracle) ──")
    try:
        from db.connection import get_oracle_connection
    except ImportError:
        print("  ✗ módulo db.connection não disponível")
        return

    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT id, zona, momento_alerta, tipo_deficiencia, status "
                "FROM alertas_npk WHERE status = 'PENDENTE' "
                "ORDER BY momento_alerta DESC FETCH FIRST 20 ROWS ONLY"
            )
            linhas = cur.fetchall()
    except Exception as exc:
        print(f"  ✗ Erro Oracle: {exc}")
        return

    if not linhas:
        print("  (nenhum alerta pendente)")
        return

    print(f"  {'ID':<6}{'ZONA':<6}{'DATA':<22}{'TIPO':<20}{'STATUS':<12}")
    for row in linhas:
        id_, zona, ts, tipo, status = row
        print(f"  {id_:<6}{zona:<6}{str(ts):<22}{tipo:<20}{status:<12}")


# ─────────────────────────────────────────────────────────────
# Opção 4 — registrar aplicação de fertilizante
# ─────────────────────────────────────────────────────────────
def opcao_registrar_aplicacao() -> None:
    print("\n── Registrar Aplicação de Fertilizante ──")
    try:
        from db.connection import get_oracle_connection
    except ImportError:
        print("  ✗ módulo db.connection não disponível")
        return

    zona = ler_zona()
    produto = ler_texto("Produto (ex: Ureia 45%)")
    quantidade = ler_float("Quantidade (kg)", minimo=0.01, maximo=10000)
    aplicador = ler_texto("Aplicado por (DRONE/MANUAL)", obrigatorio=False) or "MANUAL"

    try:
        with get_oracle_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO aplicacoes_fertilizante "
                "(zona, produto, quantidade_kg, aplicado_por) VALUES (:1, :2, :3, :4)",
                (zona, produto, quantidade, aplicador),
            )
            conn.commit()
            print(f"\n  ✓ Aplicação registrada: {quantidade} kg de {produto} na zona {zona}")
    except Exception as exc:
        print(f"  ✗ Erro Oracle: {exc}")


# ─────────────────────────────────────────────────────────────
# Opção 5 — estatísticas do JSON de produção de soja
# ─────────────────────────────────────────────────────────────
def opcao_estatisticas_soja() -> None:
    """Chama a mesma função que serve o endpoint /producao/stats."""
    print("\n── Estatísticas de Produção de Soja (Oracle) ──")
    try:
        from src.api.producao import estatisticas
        stats = estatisticas()
    except Exception as exc:
        print(f"  ✗ Erro: {exc}")
        return

    if not stats or stats.get("total", 0) == 0:
        print("  (tabela vazia — cadastre via frontend ou POST /producao/seed)")
        return

    p = stats["producao_mil_ton"]
    print(f"  Registros: {stats['total']}")
    print(f"  Produção (mil ton):")
    print(f"    média:    {p['media']:>12,.2f}")
    print(f"    mediana:  {p['mediana']:>12,.2f}")
    print(f"    desvio:   {p['desvio_padrao']:>12,.2f}")
    print(f"    Q1/Q2/Q3: {p['q1']:,.2f} / {p['q2']:,.2f} / {p['q3']:,.2f}")
    print(f"    min/max:  {p['min']:,.2f} / {p['max']:,.2f}  (amplitude {p['amplitude']:,.2f})")
    print(f"  Categoria de produtividade:")
    for cat, freq in stats["categoria_produtividade"].items():
        print(f"    {cat:<12} {freq:>3}")


def opcao_cadastrar_producao() -> None:
    print("\n── Cadastro de Produção de Soja (Oracle) ──")
    REGIOES = ["Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul"]
    CATEGORIAS = ["Baixa", "Média", "Alta", "Muito Alta"]

    ano = ler_int("Ano", minimo=1970, maximo=2100)
    estado = ler_texto("Estado (UF, 2 letras)").upper()
    while len(estado) != 2 or not estado.isalpha():
        print("  ✗ UF inválida")
        estado = ler_texto("Estado (UF, 2 letras)").upper()

    print("  Regiões:", ", ".join(f"{i+1}={r}" for i, r in enumerate(REGIOES)))
    regiao = REGIOES[ler_int("Escolha", minimo=1, maximo=len(REGIOES)) - 1]

    producao = ler_float("Produção (mil ton)", minimo=0.01, maximo=1_000_000)
    produtividade = ler_float("Produtividade (kg/ha)", minimo=0.01, maximo=20_000)

    print("  Categorias:", ", ".join(f"{i+1}={c}" for i, c in enumerate(CATEGORIAS)))
    categoria = CATEGORIAS[ler_int("Escolha", minimo=1, maximo=len(CATEGORIAS)) - 1]

    try:
        from src.api.producao import ProducaoBody, cadastrar
        registro = cadastrar(ProducaoBody(
            ano=ano, estado=estado, regiao=regiao,
            producao_mil_ton=producao, produtividade_kg_ha=produtividade,
            categoria_produtividade=categoria,
        ))
        print(f"\n  ✓ Registro #{registro.id} cadastrado no Oracle")
    except Exception as exc:
        print(f"  ✗ Erro: {exc}")


# ─────────────────────────────────────────────────────────────
# Opção 6 — exportar alerta simulado para TXT
# ─────────────────────────────────────────────────────────────
def opcao_exportar_alerta() -> None:
    print("\n── Simular e Exportar Alerta (TXT) ──")
    zona = ler_zona()
    leituras = {
        "N":  ler_float("N (mg/kg)",  minimo=0, maximo=200),
        "P":  ler_float("P (mg/kg)",  minimo=0, maximo=200),
        "K":  ler_float("K (mg/kg)",  minimo=0, maximo=500),
        "pH": ler_float("pH",         minimo=0, maximo=14),
    }
    deficiencia = calculate_deficiency(leituras, LIMITES_SOJA)
    alerta = build_alert(zona, leituras, deficiencia)

    saida = Path("reports") / f"alerta_{zona}_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}.txt"
    saida.parent.mkdir(exist_ok=True)
    deficit_lines = [f"  {k}: {v}" for k, v in alerta["deficiencia"].items()] or ["  (nenhuma)"]
    linhas = [
        f"ALERTA FarmTech — Zona {zona.upper()}",
        f"Gerado em: {alerta['momento']}",
        f"Severidade: {alerta['severidade']}",
        f"Tipo: {alerta['tipo_deficiencia'] or 'nenhum'}",
        "",
        "Leituras:",
        *(f"  {k}: {v}" for k, v in leituras.items()),
        "",
        "Deficiências:",
        *deficit_lines,
    ]
    saida.write_text("\n".join(linhas), encoding="utf-8")
    print(f"\n  ✓ Relatório salvo em: {saida}")


# ─────────────────────────────────────────────────────────────
# Opção 8 — snapshot manual do backend → Oracle (historico_pivo)
# ─────────────────────────────────────────────────────────────
def opcao_snapshot_pivots() -> None:
    print("\n── Snapshot manual: GET /api/pivots → Oracle.historico_pivo ──")
    try:
        from src.agro.snapshots import take_snapshot_now
    except ImportError as exc:
        print(f"  ✗ módulo indisponível: {exc}")
        return

    result = take_snapshot_now()
    if result.get("ok"):
        print(f"  ✓ inseridas {result['inserted']} linhas "
              f"(obtidos: {result.get('fetched', '?')} pivôs)")
    else:
        print(f"  ✗ falhou: {result.get('error')}")


# ─────────────────────────────────────────────────────────────
# Menu principal
# ─────────────────────────────────────────────────────────────
MENU: list[tuple[str, callable]] = [
    ("Calcular deficiência a partir de leituras",   opcao_calcular_deficiencia),
    ("Recomendar fertilizante por zona",            opcao_recomendar),
    ("Listar alertas pendentes (Oracle)",           opcao_listar_alertas),
    ("Registrar aplicação de fertilizante (Oracle)", opcao_registrar_aplicacao),
    ("Cadastrar produção de soja (Oracle)",         opcao_cadastrar_producao),
    ("Estatísticas de produção de soja (Oracle)",   opcao_estatisticas_soja),
    ("Simular alerta e exportar TXT",               opcao_exportar_alerta),
    ("Snapshot pivôs do backend (Oracle.historico_pivo)", opcao_snapshot_pivots),
]


def main() -> int:
    print("═" * 60)
    print("  FarmTech Agro CLI — FIAP Fase 1 · Capítulo 3 · Tarefa 2")
    print("═" * 60)

    while True:
        print("\nEscolha uma opção:")
        for i, (titulo, _) in enumerate(MENU, start=1):
            print(f"  {i}. {titulo}")
        print("  0. Sair")

        try:
            opcao = ler_int("Opção", minimo=0, maximo=len(MENU))
        except (EOFError, KeyboardInterrupt):
            print("\nEncerrando.")
            return 0

        if opcao == 0:
            print("Até mais!")
            return 0

        _, acao = MENU[opcao - 1]
        try:
            acao()
        except (EOFError, KeyboardInterrupt):
            print("\n  (cancelado)")


if __name__ == "__main__":
    sys.exit(main())
