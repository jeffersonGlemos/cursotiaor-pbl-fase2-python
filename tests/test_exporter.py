"""Testes para src/reports/exporter.py."""
from __future__ import annotations

import json

from src.reports.exporter import export_alerts_json, export_applications_txt


def test_export_alerts_json_cria_arquivo(tmp_path):
    alerts = [
        {'id': '1', 'zona': 'a', 'severidade': 'CRITICA'},
        {'id': '2', 'zona': 'b', 'severidade': 'MODERADA'},
    ]
    path = tmp_path / 'sub' / 'alertas.json'
    export_alerts_json(alerts, str(path))
    assert path.exists()
    data = json.loads(path.read_text(encoding='utf-8'))
    assert data['total_alertas'] == 2
    assert len(data['alertas']) == 2
    assert data['alertas'][0]['zona'] == 'a'
    assert 'exportado_em' in data


def test_export_alerts_json_lista_vazia(tmp_path):
    path = tmp_path / 'sub' / 'alertas.json'
    export_alerts_json([], str(path))
    data = json.loads(path.read_text(encoding='utf-8'))
    assert data['total_alertas'] == 0
    assert data['alertas'] == []


def test_export_applications_txt_cria_arquivo(tmp_path):
    apps = [
        {'id': 1, 'zona': 'a', 'produto': 'Ureia 45%',
         'quantidade_kg': 50.0, 'aplicado_por': 'DRONE',
         'momento_aplicacao': '2024-01-01T10:00'},
    ]
    path = tmp_path / 'sub' / 'apps.txt'
    export_applications_txt(apps, str(path))
    assert path.exists()
    content = path.read_text(encoding='utf-8')
    assert 'FARMTECH MONITOR' in content
    assert 'Ureia 45%' in content
    assert 'Total de aplicações: 1' in content


def test_export_applications_txt_lista_vazia(tmp_path):
    path = tmp_path / 'sub' / 'apps.txt'
    export_applications_txt([], str(path))
    content = path.read_text(encoding='utf-8')
    assert 'Total de aplicações: 0' in content


def test_export_cria_pasta_se_nao_existir(tmp_path):
    # Pasta aninhada inexistente
    deep_path = tmp_path / 'a' / 'b' / 'c' / 'file.json'
    export_alerts_json([], str(deep_path))
    assert deep_path.exists()
