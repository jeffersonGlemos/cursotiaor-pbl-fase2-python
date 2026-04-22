"""
Exportação de dados agronômicos — requisito acadêmico FIAP.
Manipulação de arquivos JSON e texto.
"""
import json
import os
from datetime import datetime, timezone


def export_alerts_json(alerts: list, filepath: str) -> None:
    """
    Exporta lista de alertas NPK para arquivo JSON formatado.

    Argumentos:
        alerts: list[dict] de alertas (chaves em PT-BR, vindas de `build_alert`)
        filepath: caminho do arquivo de saída
    """
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    export_data = {
        'exportado_em': datetime.now(timezone.utc).isoformat(),
        'total_alertas': len(alerts),
        'alertas': alerts,
    }
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(export_data, f, ensure_ascii=False, indent=2, default=str)


def export_applications_txt(applications: list, filepath: str) -> None:
    """
    Exporta histórico de aplicações de fertilizante em formato texto legível.

    Args:
        applications: list[dict] de aplicações (chaves em PT-BR)
        filepath: caminho do arquivo de saída
    """
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    lines = [
        '=' * 60,
        'FARMTECH MONITOR — HISTÓRICO DE APLICAÇÕES DE FERTILIZANTE',
        f'Gerado em: {datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M:%S")} UTC',
        '=' * 60,
        '',
    ]

    for app in applications:
        lines += [
            f"ID: {app.get('id', 'N/A')}",
            f"Zona: {app.get('zona', 'N/A')}",
            f"Produto: {app.get('produto', 'N/A')}",
            f"Quantidade: {app.get('quantidade_kg', 0):.2f} kg",
            f"Aplicado por: {app.get('aplicado_por', 'DRONE')}",
            f"Data/Hora: {app.get('momento_aplicacao', 'N/A')}",
            '-' * 40,
        ]

    lines.append(f'Total de aplicações: {len(applications)}')

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
