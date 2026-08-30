"""`disciplinas.parse_rows` sobre a captura real — cobre o parser DOM puro
(`_card_da_linha`/`_row_name`) SEM chamar os privados diretamente."""

from nassaucli import disciplinas as disc_mod

_NOMES = [
    "Inteligência Artificial Aplicada (Tecnologias)",
    "Programação Orientada a Objetos",
    "Sistemas Operacionais",
]


def test_parse_rows_extrai_as_tres_disciplinas(meucursohome_html):
    rows = disc_mod.parse_rows(meucursohome_html)
    assert [r["nome"] for r in rows] == _NOMES
    assert [r["ctl"] for r in rows] == ["ctl00", "ctl02", "ctl04"]  # numeração NÃO contígua


def test_parse_rows_extrai_professor_e_data_inicio(meucursohome_html):
    rows = disc_mod.parse_rows(meucursohome_html)
    assert rows[0]["professor"] == "Ricardo Macedo Baudel"
    assert rows[0]["data_inicio"] == "20/07/2026"
    assert rows[1]["professor"] == "Jose Cleyton da Silva"
    assert rows[2]["data_inicio"] == "20/07/2026"


def test_parse_rows_bruto_false_omite_a_chave(meucursohome_html):
    rows = disc_mod.parse_rows(meucursohome_html, bruto=False)
    assert all("bruto" not in r for r in rows)


def test_parse_rows_bruto_true_inclui_texto_normalizado(meucursohome_html):
    rows = disc_mod.parse_rows(meucursohome_html, bruto=True)
    assert all("bruto" in r and isinstance(r["bruto"], str) and r["bruto"] for r in rows)
    assert "<" not in rows[0]["bruto"]  # tags já removidas


def test_row_name_ancora_em_nao_informado_via_parse_rows():
    """`_row_name` usa o rótulo "Não informado" como âncora do nome — exercitado
    aqui só através de `parse_rows` (a interface pública), nunca chamando o
    privado diretamente."""
    texto_com_marcador = (
        "Ruído de layout Não informado Disciplina Teste Professor(a): Fulano de Tal "
        "Sala de Aula Virtual"
    )
    html_completo = (
        f'<div id="wtList_disciplinasAtual_ctl00_x">{texto_com_marcador}'
        '<a class="btn-acessar-sala-virtual" '
        "onclick=\"OsAjax(arguments[0],'x_ctl00_y','x$ctl00$y','','','')\">abrir</a>"
        "</div>"
    )
    rows = disc_mod.parse_rows(html_completo)
    assert rows
    assert rows[0]["nome"] == "Disciplina Teste"
    assert rows[0]["professor"] == "Fulano de Tal"


def test_row_name_sem_nao_informado_cai_no_split_por_professor():
    html_completo = (
        '<div id="wtList_disciplinasAtual_ctl00_x">'
        "Disciplina Sem Marcador Professor(a): Ciclana Sala de Aula Virtual"
        '<a class="btn-acessar-sala-virtual" '
        "onclick=\"OsAjax(arguments[0],'x_ctl00_y','x$ctl00$y','','','')\">abrir</a>"
        "</div>"
    )
    rows = disc_mod.parse_rows(html_completo)
    assert rows[0]["nome"] == "Disciplina Sem Marcador"


def test_row_name_sem_ancoras_devolve_o_texto_bruto_inteiro():
    """Sem "Não informado" nem "Professor" no texto, `_row_name` devolve o
    texto (stripado) por inteiro — o corte de 120 chars só se aplica quando
    o texto fica vazio após o processamento (linha em branco), não como
    limite geral de tamanho.

    Desde a migração pro DOM (selectolax), o card da linha é a subárvore
    inteira do `<div id="..._ctl00_...">` — inclusive o texto do próprio
    `<a>` ("abrir"). Antes, quando o card era um recorte por offset de
    bytes, o corte parava no `<` de abertura da âncora e "abrir" ficava de
    fora. Isto não é regressão de `_row_name` (o ponto do teste — não
    truncar em 120 chars — continua valendo); é o fim de um artefato do
    corte por bytes."""
    texto_longo = "X" * 200
    html_completo = (
        f'<div id="wtList_disciplinasAtual_ctl00_x">{texto_longo}'
        '<a class="btn-acessar-sala-virtual" '
        "onclick=\"OsAjax(arguments[0],'x_ctl00_y','x$ctl00$y','','','')\">abrir</a>"
        "</div>"
    )
    rows = disc_mod.parse_rows(html_completo)
    assert rows[0]["nome"] == texto_longo + " abrir"
