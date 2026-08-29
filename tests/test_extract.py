"""`nassaucli.extract`: parsers puros de HTML, incluindo os quirks de
`tables()` (retorno polimórfico) e `fields()` (label pendente perdido em
input em branco), e a cadeia de fallback de `extract(strategy="auto")`."""

from nassaucli import extract


def test_page_title_collapses_whitespace():
    assert extract.page_title("<title>  Meu   Curso  </title>") == "Meu Curso"


def test_page_title_none_when_absent():
    assert extract.page_title("<html></html>") is None


def test_clean_text_is_the_public_alias_for_the_private_cleaner():
    """`postback.py` importa `clean_text` — o nome público precisa continuar
    apontando para a mesma implementação de `_clean`."""
    assert extract.clean_text is extract._clean


def test_tables_single_row_returns_list_of_lists():
    """Quirk verificado: uma tabela com só a linha de cabeçalho (`body`
    vazio) devolve `rows` como lista de LISTAS — a própria linha de
    cabeçalho duplicada — não uma lista vazia (`body or rows`)."""
    html = "<table><tr><th>A</th><th>B</th></tr></table>"
    out = extract.tables(html)
    assert out == [{"headers": ["A", "B"], "rows": [["A", "B"]]}]


def test_tables_multi_row_returns_list_of_dicts():
    html = "<table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table>"
    out = extract.tables(html)
    assert out == [{"headers": ["A", "B"], "rows": [{"A": "1", "B": "2"}]}]


def test_tables_ragged_row_synthesizes_coln_keys():
    html = (
        "<table><tr><th>A</th></tr>"
        "<tr><td>1</td><td>2</td></tr></table>"
    )
    out = extract.tables(html)
    assert out[0]["rows"] == [{"A": "1", "col1": "2"}]


def test_tables_skips_tables_with_no_nonempty_cells():
    html = "<table><tr><td></td><td>  </td></tr></table>"
    assert extract.tables(html) == []


def test_fields_pairs_label_with_next_input_by_position():
    html = '<label>Nome</label><input value="Fulano">'
    assert extract.fields(html) == {"Nome": "Fulano"}


def test_fields_skips_hidden_submit_button_checkbox_radio_image():
    html = (
        '<label>Nome</label>'
        '<input type="hidden" value="x">'
        '<input type="submit" value="y">'
        '<input value="Fulano">'
    )
    assert extract.fields(html) == {"Nome": "Fulano"}


def test_fields_setdefault_keeps_first_nonblank_value_for_duplicate_labels():
    html = (
        '<label>Nome</label><input value="Primeiro">'
        '<label>Nome</label><input value="Segundo">'
    )
    assert extract.fields(html) == {"Nome": "Primeiro"}


def test_fields_blank_input_consumes_the_pending_label():
    """Um input em branco ainda "consome" o label pendente — o label não é
    transferido para o próximo input."""
    html = '<label>Nome</label><input value=""><input value="Depois">'
    assert extract.fields(html) == {}


def test_visible_text_strips_script_and_style():
    html = "<script>var x=1;</script><style>.a{}</style><p>Olá</p>"
    assert extract.visible_text(html) == "Olá"


def test_visible_text_truncates_at_limit_with_marker():
    html = "<p>" + "x" * 9000 + "</p>"
    out = extract.visible_text(html, limit=100)
    assert len(out) == 100 + len(" …[truncado]")
    assert out.endswith(" …[truncado]")


# --- a cadeia de fallback strategy="auto" ---


def test_extract_auto_prefers_tables():
    html = "<title>T</title><table><tr><th>A</th></tr><tr><td>1</td></tr></table>"
    assert extract.extract(html, strategy="auto") == {
        "title": "T",
        "tables": [{"headers": ["A"], "rows": [{"A": "1"}]}],
    }


def test_extract_auto_falls_to_fields_when_no_tables():
    html = '<title>T</title><label>Nome</label><input value="F">'
    assert extract.extract(html, strategy="auto") == {"title": "T", "fields": {"Nome": "F"}}


def test_extract_auto_falls_to_text_when_neither():
    """`visible_text` NÃO exclui o `<title>` — ele entra no texto visível
    junto com o resto (não há tratamento especial da tag)."""
    html = "<title>T</title><p>Olá mundo</p>"
    assert extract.extract(html, strategy="auto") == {"title": "T", "text": "TOlá mundo"}


def test_extract_strategy_tables_returns_empty_list_not_text():
    html = "<title>T</title><p>Olá</p>"
    assert extract.extract(html, strategy="tables") == {"title": "T", "tables": []}


def test_extract_strategy_fields_returns_empty_dict_not_text():
    html = "<title>T</title><p>Olá</p>"
    assert extract.extract(html, strategy="fields") == {"title": "T", "fields": {}}


def test_extract_strategy_text_forces_text_even_with_tables():
    html = "<title>T</title><table><tr><th>A</th></tr></table><p>Olá</p>"
    out = extract.extract(html, strategy="text")
    assert set(out) == {"title", "text"}


# --- descoberta: as duas fixtures reais não têm <table> nem <label>+<input> ---


def test_extract_meucursohome_auto_lands_on_text(meucursohome_html):
    out = extract.extract(meucursohome_html, strategy="auto")
    assert set(out) == {"title", "text"}


def test_extract_relatorios_auto_lands_on_text(relatorios_html):
    out = extract.extract(relatorios_html, strategy="auto")
    assert set(out) == {"title", "text"}
