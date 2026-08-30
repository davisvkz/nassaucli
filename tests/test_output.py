"""`nassaucli.output`: byte-exato, inclusive espaços à direita e o fallback
silencioso para JSON quando os dados não são tabeláveis."""

import datetime
import json

from nassaucli import output


def test_emit_json_indent2_ensure_ascii_false_trailing_newline(capsys):
    output.emit({"nome": "João", "n": 1})
    out = capsys.readouterr().out
    assert out == json.dumps({"nome": "João", "n": 1}, ensure_ascii=False, indent=2) + "\n"
    assert "João" in out  # ensure_ascii=False: não escapa acentos


def test_emit_json_default_str_for_unserializable(capsys):
    d = datetime.date(2026, 8, 28)
    output.emit({"data": d})
    out = capsys.readouterr().out
    assert json.loads(out) == {"data": "2026-08-28"}


def test_emit_table_list_of_dicts_pads_missing_keys_with_trailing_spaces(capsys):
    """Desde a migração pro `rich` (box=SIMPLE_HEAD): régua em `─`, não
    `--`, e o gutter entre colunas vem do padding do rich (1 espaço de cada
    lado), não de um `"  ".join` fixo — mas o espaço à direita continua
    aparecendo quando uma linha não tem valor pra uma coluna."""
    output.emit([{"a": 1, "b": "x"}, {"a": 22}], table=True)
    out = capsys.readouterr().out
    linhas = out.split("\n")
    assert linhas[0] == "a    b"
    assert linhas[1] == "──────"
    assert linhas[2] == "1    x"
    assert linhas[3] == "22    "  # espaço à direita: coluna "b" ausente na 2ª linha


def test_emit_table_column_order_is_first_seen_across_all_rows(capsys):
    output.emit([{"b": 1}, {"a": 2, "b": 3}], table=True)
    out = capsys.readouterr().out
    assert out.splitlines()[0].startswith("b")


def test_emit_table_cell_none_renders_empty_string(capsys):
    output.emit([{"a": None}], table=True)
    out = capsys.readouterr().out
    assert out.splitlines()[2] == " "


def test_emit_table_cell_dict_renders_compact_json(capsys):
    output.emit([{"a": {"c": 2}}], table=True)
    out = capsys.readouterr().out
    assert '{"c": 2}' in out


def test_as_rows_dict_uses_first_nonempty_list_of_dicts_value(capsys):
    output.emit({"x": [], "itens": [{"a": 1}]}, table=True)
    out = capsys.readouterr().out
    assert out.splitlines()[0] == "a"


def test_as_rows_dict_with_empty_list_falls_to_wrapping_the_dict(capsys):
    """`{"itens": []}` NÃO renderiza como "(vazio)" — o guard `and v` faz a
    lista vazia não contar como "a lista de linhas", então o dict inteiro
    vira uma única linha."""
    output.emit({"itens": []}, table=True)
    out = capsys.readouterr().out
    assert out.splitlines()[0] == "itens"
    assert "[]" in out


def test_as_rows_empty_list_prints_vazio(capsys):
    output.emit([], table=True)
    assert capsys.readouterr().out == "(vazio)\n"


def test_emit_table_never_shrinks_columns_outside_a_tty(capsys):
    """`capsys` não é tty; a tabela nunca deve truncar/derrubar colunas
    fora de um terminal (ganho do rich sobre o loop manual anterior, que
    não tinha noção de largura de console nenhuma)."""
    valor = "x" * 200
    output.emit([{"a": valor}], table=True)
    out = capsys.readouterr().out
    assert valor in out
    assert "…" not in out


def test_as_rows_returns_none_for_list_of_scalars_falls_back_to_json(capsys):
    output.emit(["a", "b"], table=True)
    out = capsys.readouterr().out
    assert json.loads(out) == ["a", "b"]


def test_error_writes_json_to_stdout_and_returns_the_code(capsys):
    code = output.error("deu ruim", 4)
    captured = capsys.readouterr()
    assert code == 4
    assert captured.err == ""
    assert captured.out == json.dumps({"error": "deu ruim"}, ensure_ascii=False, indent=2) + "\n"


def test_error_default_code_is_1(capsys):
    assert output.error("x") == 1


def test_error_has_no_default_str_unlike_emit(capsys):
    """`error()` não passa `default=str`: uma mensagem não-string quebraria.
    `emit()` tolera; `error()` não — contrato deliberadamente diferente."""
    try:
        output.error(datetime.date(2026, 8, 28))
    except TypeError:
        pass
    else:
        raise AssertionError("esperava TypeError: error() não usa default=str")
