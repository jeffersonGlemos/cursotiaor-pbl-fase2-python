"""Testes para src/cli.py — interação via input() mockado.

Estratégia:
- `monkeypatch.setattr('builtins.input', ...)` para simular entrada usuário.
- `capsys` para capturar stdout.
- Mocka `db.connection.get_oracle_connection` via fixture `oracle_mock`.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src import cli


def _feed_input(monkeypatch, respostas):
    """Faz input() devolver cada item da lista em sequência."""
    it = iter(respostas)
    monkeypatch.setattr('builtins.input', lambda *a, **k: next(it))


# ─────────────────────────────────────────────────────────────
# ler_float / ler_int / ler_zona / ler_texto
# ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    'inputs,minimo,maximo,esperado,saida_contem',
    [
        (['15.3'],         None, None, 15.3, None),
        (['15,3'],         None, None, 15.3, None),              # vírgula→ponto
        (['abc', '10'],    None, None, 10.0, 'valor inválido'),  # rejeita não-numérico
        (['-1', '5'],      0,    None, 5.0,  '≥ 0'),             # respeita minimo
        (['999', '5'],     None, 10,   5.0,  '≤ 10'),            # respeita maximo
        ([' 7,50 ', ''],   None, None, 7.5,  None),              # tolera espaços
    ],
)
def test_ler_float_aceita_e_valida(monkeypatch, capsys, inputs, minimo, maximo, esperado, saida_contem):
    _feed_input(monkeypatch, inputs)
    kw = {}
    if minimo is not None:
        kw['minimo'] = minimo
    if maximo is not None:
        kw['maximo'] = maximo
    resultado = cli.ler_float('x', **kw)
    assert resultado == esperado
    assert isinstance(resultado, float)
    if saida_contem is not None:
        assert saida_contem in capsys.readouterr().out


@pytest.mark.parametrize(
    'inputs,minimo,maximo,esperado,saida_contem',
    [
        (['42'],           None, None, 42,  None),
        (['abc', '7'],     None, None, 7,   'valor inválido'),
        (['-5', '3'],      0,    10,   3,   None),     # respeita minimo
        (['100', '5'],     0,    10,   5,   None),     # respeita maximo
        (['0', ''],        0,    10,   0,   None),     # 0 é válido com minimo=0
    ],
)
def test_ler_int_aceita_e_valida(monkeypatch, capsys, inputs, minimo, maximo, esperado, saida_contem):
    _feed_input(monkeypatch, inputs)
    kw = {}
    if minimo is not None:
        kw['minimo'] = minimo
    if maximo is not None:
        kw['maximo'] = maximo
    resultado = cli.ler_int('x', **kw)
    assert resultado == esperado
    assert isinstance(resultado, int)
    if saida_contem is not None:
        assert saida_contem in capsys.readouterr().out


def test_ler_zona_aceita_b(monkeypatch):
    _feed_input(monkeypatch, ['b'])
    assert cli.ler_zona() == 'b'


def test_ler_zona_rejeita_invalido(monkeypatch, capsys):
    _feed_input(monkeypatch, ['z', 'a'])
    assert cli.ler_zona() == 'a'
    assert 'zona deve ser' in capsys.readouterr().out


def test_ler_texto_obrigatorio_rejeita_vazio(monkeypatch, capsys):
    _feed_input(monkeypatch, ['', 'Ureia'])
    assert cli.ler_texto('x') == 'Ureia'
    assert 'obrigatório' in capsys.readouterr().out


def test_ler_texto_opcional_aceita_vazio(monkeypatch):
    _feed_input(monkeypatch, [''])
    assert cli.ler_texto('x', obrigatorio=False) == ''


# ─────────────────────────────────────────────────────────────
# opcao_calcular_deficiencia
# ─────────────────────────────────────────────────────────────

def test_opcao_calcular_deficiencia_sem_problemas(monkeypatch, capsys):
    _feed_input(monkeypatch, ['30', '20', '100', '6.0'])
    cli.opcao_calcular_deficiencia()
    out = capsys.readouterr().out
    assert 'dentro das faixas' in out


def test_opcao_calcular_deficiencia_com_anomalia(monkeypatch, capsys):
    # N=5 → CRITICA
    _feed_input(monkeypatch, ['5', '20', '100', '6.0'])
    cli.opcao_calcular_deficiencia()
    out = capsys.readouterr().out
    assert 'anomalia' in out
    assert 'N' in out


def test_opcao_calcular_deficiencia_excesso(monkeypatch, capsys):
    _feed_input(monkeypatch, ['30', '20', '100', '7.5'])
    cli.opcao_calcular_deficiencia()
    out = capsys.readouterr().out
    assert 'excesso' in out.lower()


# ─────────────────────────────────────────────────────────────
# opcao_recomendar
# ─────────────────────────────────────────────────────────────

def test_opcao_recomendar_sem_deficiencia(monkeypatch, capsys):
    # area=15, leituras ideais
    _feed_input(monkeypatch, ['15', '30', '20', '100', '6.0'])
    cli.opcao_recomendar()
    out = capsys.readouterr().out
    assert 'Sem necessidade' in out


def test_opcao_recomendar_com_N_deficiente(monkeypatch, capsys):
    _feed_input(monkeypatch, ['15', '5', '20', '100', '6.0'])
    cli.opcao_recomendar()
    out = capsys.readouterr().out
    assert 'Ureia' in out
    assert 'Total' in out


# ─────────────────────────────────────────────────────────────
# opcao_listar_alertas
# ─────────────────────────────────────────────────────────────

def test_opcao_listar_alertas_com_linhas(oracle_mock, capsys):
    oracle_mock.cursor.fetchall.return_value = [
        (1, 'a', '2024-01-01 10:00', 'N', 'PENDENTE'),
        (2, 'b', '2024-01-02 11:00', 'P,K', 'PENDENTE'),
    ]
    cli.opcao_listar_alertas()
    out = capsys.readouterr().out
    assert 'PENDENTE' in out
    assert 'a' in out


def test_opcao_listar_alertas_sem_linhas(oracle_mock, capsys):
    oracle_mock.cursor.fetchall.return_value = []
    cli.opcao_listar_alertas()
    out = capsys.readouterr().out
    assert 'nenhum alerta pendente' in out


def test_opcao_listar_alertas_oracle_fora(oracle_mock, capsys):
    oracle_mock.cursor.execute.side_effect = RuntimeError('ORA-01017')
    cli.opcao_listar_alertas()
    out = capsys.readouterr().out
    assert 'Erro Oracle' in out


# ─────────────────────────────────────────────────────────────
# opcao_registrar_aplicacao
# ─────────────────────────────────────────────────────────────

def test_opcao_registrar_aplicacao_sucesso(monkeypatch, oracle_mock, capsys):
    _feed_input(monkeypatch, ['a', 'Ureia 45%', '50', 'DRONE'])
    cli.opcao_registrar_aplicacao()
    out = capsys.readouterr().out
    assert 'registrada' in out
    assert 'Ureia' in out


def test_opcao_registrar_aplicacao_oracle_fora(monkeypatch, oracle_mock, capsys):
    _feed_input(monkeypatch, ['a', 'Ureia 45%', '50', ''])
    oracle_mock.cursor.execute.side_effect = RuntimeError('ORA-00001')
    cli.opcao_registrar_aplicacao()
    out = capsys.readouterr().out
    assert 'Erro Oracle' in out


# ─────────────────────────────────────────────────────────────
# opcao_estatisticas_soja
# ─────────────────────────────────────────────────────────────

def test_opcao_estatisticas_soja_com_dados(monkeypatch, capsys):
    stats_fake = {
        'total': 3,
        'producao_mil_ton': {
            'media': 2000.0, 'mediana': 2000.0, 'desvio_padrao': 1000.0,
            'q1': 1500.0, 'q2': 2000.0, 'q3': 2500.0,
            'min': 1000.0, 'max': 3000.0, 'amplitude': 2000.0,
        },
        'categoria_produtividade': {'Alta': 2, 'Média': 1},
    }
    with patch.object(cli, 'opcao_estatisticas_soja', wraps=cli.opcao_estatisticas_soja):
        with patch('src.api.producao.estatisticas', return_value=stats_fake):
            cli.opcao_estatisticas_soja()
    out = capsys.readouterr().out
    assert 'Registros: 3' in out
    assert 'Alta' in out


def test_opcao_estatisticas_soja_vazio(capsys):
    with patch('src.api.producao.estatisticas', return_value={'total': 0}):
        cli.opcao_estatisticas_soja()
    out = capsys.readouterr().out
    assert 'tabela vazia' in out


def test_opcao_estatisticas_soja_erro(capsys):
    with patch('src.api.producao.estatisticas', side_effect=RuntimeError('boom')):
        cli.opcao_estatisticas_soja()
    out = capsys.readouterr().out
    assert 'Erro' in out


# ─────────────────────────────────────────────────────────────
# opcao_cadastrar_producao
# ─────────────────────────────────────────────────────────────

def test_opcao_cadastrar_producao_sucesso(monkeypatch, capsys):
    _feed_input(monkeypatch, ['2024', 'SP', '4', '1234.5', '3800', '3'])

    from src.api.producao import ProducaoRecord
    fake_record = ProducaoRecord(
        id=42, ano=2024, estado='SP', regiao='Sudeste',
        producao_mil_ton=1234.5, produtividade_kg_ha=3800.0,
        categoria_produtividade='Alta',
    )
    with patch('src.api.producao.cadastrar', return_value=fake_record):
        cli.opcao_cadastrar_producao()
    out = capsys.readouterr().out
    assert '#42' in out


def test_opcao_cadastrar_producao_uf_invalida_pede_de_novo(monkeypatch, capsys):
    # "XYZ" (3 letras) → inválida; depois "SP" OK
    _feed_input(monkeypatch, ['2024', 'XYZ', 'SP', '4', '1234.5', '3800', '3'])

    from src.api.producao import ProducaoRecord
    fake_record = ProducaoRecord(
        id=1, ano=2024, estado='SP', regiao='Sudeste',
        producao_mil_ton=1234.5, produtividade_kg_ha=3800.0,
        categoria_produtividade='Alta',
    )
    with patch('src.api.producao.cadastrar', return_value=fake_record):
        cli.opcao_cadastrar_producao()
    out = capsys.readouterr().out
    assert 'UF inválida' in out


def test_opcao_cadastrar_producao_erro_oracle(monkeypatch, capsys):
    _feed_input(monkeypatch, ['2024', 'SP', '4', '1234.5', '3800', '3'])
    with patch('src.api.producao.cadastrar', side_effect=RuntimeError('ORA')):
        cli.opcao_cadastrar_producao()
    out = capsys.readouterr().out
    assert 'Erro' in out


# ─────────────────────────────────────────────────────────────
# opcao_exportar_alerta
# ─────────────────────────────────────────────────────────────

def test_opcao_exportar_alerta_cria_arquivo(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    _feed_input(monkeypatch, ['a', '5', '20', '100', '6.0'])
    cli.opcao_exportar_alerta()
    out = capsys.readouterr().out
    assert 'Relatório salvo em' in out
    reports_dir = tmp_path / 'reports'
    files = list(reports_dir.glob('alerta_a_*.txt'))
    assert len(files) == 1
    content = files[0].read_text(encoding='utf-8')
    assert 'ALERTA FarmTech' in content
    assert 'Zona A' in content


def test_opcao_exportar_alerta_sem_deficiencia(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _feed_input(monkeypatch, ['a', '30', '20', '100', '6.0'])
    cli.opcao_exportar_alerta()
    files = list((tmp_path / 'reports').glob('*.txt'))
    assert len(files) == 1
    content = files[0].read_text(encoding='utf-8')
    assert '(nenhuma)' in content


# ─────────────────────────────────────────────────────────────
# opcao_snapshot_pivots
# ─────────────────────────────────────────────────────────────

def test_opcao_snapshot_pivots_sucesso(capsys):
    with patch('src.agro.snapshots.take_snapshot_now',
               return_value={'ok': True, 'inserted': 5, 'fetched': 5}):
        cli.opcao_snapshot_pivots()
    out = capsys.readouterr().out
    assert 'inseridas 5 linhas' in out


def test_opcao_snapshot_pivots_falha(capsys):
    with patch('src.agro.snapshots.take_snapshot_now',
               return_value={'ok': False, 'error': 'backend indisponível'}):
        cli.opcao_snapshot_pivots()
    out = capsys.readouterr().out
    assert 'falhou' in out


# ─────────────────────────────────────────────────────────────
# main()
# ─────────────────────────────────────────────────────────────

def test_main_sair_com_zero(monkeypatch, capsys):
    _feed_input(monkeypatch, ['0'])
    rc = cli.main()
    assert rc == 0
    out = capsys.readouterr().out
    assert 'Até mais' in out


def test_main_eof_ao_pedir_opcao(monkeypatch, capsys):
    def raise_eof(*a, **k):
        raise EOFError()
    monkeypatch.setattr('builtins.input', raise_eof)
    rc = cli.main()
    assert rc == 0
    out = capsys.readouterr().out
    assert 'Encerrando' in out


def test_main_roda_opcao_e_sai(monkeypatch, capsys):
    # Opção 1 (calcular) + 4 leituras ideais → menu volta → Ctrl-D → sai
    respostas = ['1', '30', '20', '100', '6.0']
    it = iter(respostas)

    def fake_input(*a, **k):
        try:
            return next(it)
        except StopIteration:
            raise EOFError()

    monkeypatch.setattr('builtins.input', fake_input)
    rc = cli.main()
    assert rc == 0
    out = capsys.readouterr().out
    assert 'FarmTech Agro CLI' in out


def test_main_opcao_gera_excecao_recupera(monkeypatch, capsys):
    # Opção 1 → digitando enter causa EOFError dentro da opção
    respostas = ['1']
    it = iter(respostas)

    def fake_input(*a, **k):
        try:
            return next(it)
        except StopIteration:
            raise EOFError()

    monkeypatch.setattr('builtins.input', fake_input)
    rc = cli.main()
    assert rc == 0
