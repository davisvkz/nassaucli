"""`nassaucli.dom`: as armadilhas do lexbor que o módulo resolve pelo
chamador — pinadas aqui para que uma troca futura de parser falhe alto."""

from nassaucli import dom


def test_tbody_implicito_nao_quebra_linhas_de_tabela():
    """O lexbor insere <tbody> mesmo quando o HTML de origem não tem um —
    `table > tr` casaria zero; `linhas_de_tabela` não pode depender disso."""
    tabela = dom.um("<table><tr><td>a</td></tr><tr><td>b</td></tr></table>", "table")
    linhas = dom.linhas_de_tabela(tabela)
    assert len(linhas) == 2


def test_tabela_aninhada_nao_vaza_linhas_da_interna():
    html = (
        "<table><tr><td>externa"
        "<table><tr><td>interna</td></tr></table>"
        "</td></tr></table>"
    )
    externa = dom.todos(html, "table")[0]
    linhas = dom.linhas_de_tabela(externa)
    assert len(linhas) == 1


def test_entidade_decodificada_uma_vez_so():
    """`&amp;lt;` no HTML de origem deve virar `&lt;` (uma decodificação),
    nunca `<` (double-decode por chamar html.unescape em cima do DOM)."""
    assert dom.texto("<p>a &amp;lt; b</p>") == "a &lt; b"
    assert dom.attr(dom.um('<input value="a&amp;lt;b">', "input"), "value") == "a&lt;b"


def test_fragmento_tr_isolado_perde_tr_mas_mantem_ancoras():
    """Sem contexto de tabela, o lexbor descarta `<tr>`/`<td>` — por isso
    `postback.targets`/`form_state` precisam receber o nó já dentro de uma
    árvore com `<table>` (ver `pagamentos.py`), não uma string `<tr>` solta."""
    frag = dom.parse('<tr><td><a href="x">L</a></td></tr>')
    assert dom.ancoras(frag) != []


def test_por_sufixo_de_id_ignora_prefixo_gerado_por_deploy():
    html = '<table id="wt59$wtMainContent$wt119_wtMinhaTabela"></table>'
    assert dom.por_sufixo_de_id(html, "wtMinhaTabela", tag="table") is not None
    assert dom.por_sufixo_de_id(html, "wtOutraTabela", tag="table") is None


def test_sep_vazio_versus_sep_espaco():
    html = "<div><p>a</p><p>b</p></div>"
    no = dom.um(html, "div")
    assert dom.texto(no, sep="") == "ab"
    assert dom.texto(no, sep=" ") == "a b"


def test_script_com_acha_script_mesmo_com_parse_removendo_por_padrao():
    """`parse()` remove <script>/<style> por padrão; `script_com` recebendo
    uma string precisa reparsear com scripts=True, senão nunca encontraria
    nada."""
    html = "<html><body><script>var marcador = 1;</script></body></html>"
    corpo = dom.script_com(html, "marcador")
    assert corpo is not None and "marcador = 1" in corpo


def test_parse_texto_remove_script_e_style_por_padrao():
    html = "<p>A</p><script>var x=1;</script><style>.a{}</style><p>B</p>"
    assert dom.texto(html) == "AB"
