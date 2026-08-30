"""Camada DOM única do projeto (selectolax/lexbor).

Todo parsing de HTML passa por aqui — nenhum outro módulo importa
`selectolax` nem usa regex para ler HTML. Regex continua legítimo para o
CONTEÚDO de `<script>`/`<style>` (JS/CSS não são DOM) — ver `script_com`.

Três armadilhas do lexbor que este módulo já resolve pelo chamador
(verificadas ao vivo com selectolax 0.4.11 contra as fixtures reais):

- `.text()` INCLUI o corpo de `<script>`/`<style>` por padrão; `parse()` os
  remove (`strip_tags`) na entrada, antes que qualquer outra função rode.
- o parser insere `<tbody>` implícito mesmo quando o HTML de origem não tem
  um — então `table > tr` casa ZERO; use `linhas_de_tabela`/`filhos`, que
  andam pelos filhos diretos em vez de por seletor CSS de descendência.
- entidades JÁ vêm decodificadas pelo parser: nunca chame `html.unescape`
  em cima de texto/atributo que já saiu daqui (`&amp;lt;` viraria `<`).

Toda função pública aceita `str | árvore | nó` como fonte (via `raiz`), para
que um chamador possa passar tanto uma página inteira quanto um fragmento já
recortado (ex.: uma única `<tr>`).
"""

import re

from selectolax.lexbor import LexborHTMLParser

_WS = re.compile(r"\s+")

# --- entrada ---------------------------------------------------------------


def parse(html: str, *, scripts: bool = False) -> LexborHTMLParser:
    """Árvore lexbor de `html`. `scripts=True` preserva `<script>`/`<style>`
    (só `serapi.py` precisa: ele raspa o corpo de um `<script>` inline)."""
    tree = LexborHTMLParser(html)
    if not scripts:
        tree.strip_tags(["script", "style"])
    return tree


def raiz(fonte):
    """Nó-raiz de `fonte` (`str` | árvore | nó) — o adaptador que deixa toda
    função pública aceitar HTML cru OU um nó já recortado."""
    if isinstance(fonte, str):
        return parse(fonte).root
    if isinstance(fonte, LexborHTMLParser):
        return fonte.root
    return fonte


# --- texto -------------------------------------------------------------


def texto(no, *, sep: str = "") -> str:
    """Texto visível de `no`, com espaços colapsados e stripado.

    `sep=""` reproduz o antigo `extract._clean` (tag → nada). `sep=" "`
    reproduz o normalizador inline que `disciplinas.parse_rows` usava (tag →
    espaço) — os dois normalizadores sempre foram diferentes neste repo; a
    diferença é preservada de propósito via este parâmetro."""
    no = raiz(no)
    if no is None:
        return ""
    return normalizar(no.text(deep=True, separator=sep))


def texto_de_html(fragmento: str) -> str:
    """`texto()` sobre um pedaço de HTML em string (ex.: o `inner` de um
    delta OsAjax). NÃO use para texto que já é texto — reparsear
    redecodifica entidades."""
    return texto(parse(fragmento).body or parse(fragmento).root)


def normalizar(s) -> str:
    """Só colapsa espaços e stripa. Para valores JÁ extraídos do DOM
    (atributo/texto de nó), onde reparsear causaria double-decode."""
    return _WS.sub(" ", str(s or "")).strip()


def titulo(fonte):
    no = um(fonte, "title")
    return texto(no) if no is not None else None


# --- seleção -----------------------------------------------------------


def um(fonte, seletor: str):
    no = raiz(fonte)
    if no is None:
        return None
    return no.css_first(seletor)


def todos(fonte, seletor: str):
    no = raiz(fonte)
    if no is None:
        return []
    return no.css(seletor)


def attr(no, nome: str, padrao: str = "") -> str:
    """Valor do atributo `nome`, nunca `None` (um atributo sem valor, tipo
    `disabled`, vira `padrao`)."""
    if no is None:
        return padrao
    valor = no.attributes.get(nome)
    return valor if valor is not None else padrao


def por_sufixo_de_id(fonte, sufixo: str, *, tag: str = "*"):
    """Primeiro nó `tag` cujo `id` TERMINA em `sufixo` — os ids OutSystems
    são `wt59$wtMainContent$…_wtNomeReal`, com prefixo gerado por deploy; só
    o sufixo é estável. Equivale, byte a byte, ao `id="[^"]*sufixo"` dos
    regexes que este módulo substitui."""
    for no in todos(fonte, f"{tag}[id]"):
        if attr(no, "id").endswith(sufixo):
            return no
    return None


def todos_por_sufixo_de_id(fonte, sufixo: str, *, tag: str = "*"):
    return [no for no in todos(fonte, f"{tag}[id]") if attr(no, "id").endswith(sufixo)]


def ancestral(no, teste):
    """Ancestral MAIS PRÓXIMO de `no` (exclusive) que satisfaz `teste(no) ->
    bool`."""
    atual = no.parent if no is not None else None
    while atual is not None:
        if teste(atual):
            return atual
        atual = atual.parent
    return None


def ancestral_mais_alto(no, teste):
    """Ancestral MAIS DISTANTE de `no` (exclusive) que satisfaz `teste` —
    usado por `disciplinas`: o card de uma linha é o ancestral mais alto com
    id de `ctlNN`, havendo ancestrais intermediários que também casam."""
    achado = None
    atual = no.parent if no is not None else None
    while atual is not None:
        if teste(atual):
            achado = atual
        atual = atual.parent
    return achado


def filhos(no, tags):
    """Filhos DIRETOS de `no` com tag em `tags` — evita tanto o `<tbody>`
    implícito quanto o vazamento de tabelas aninhadas, sem comparar nós por
    identidade (nós lexbor não são `is`-comparáveis; só `.mem_id`)."""
    if no is None:
        return []
    if isinstance(tags, str):
        tags = (tags,)
    return [c for c in no.iter(include_text=False) if c.tag in tags]


# --- tabelas -----------------------------------------------------------


def linhas_de_tabela(tabela):
    """`<tr>` de `tabela`, atravessando thead/tbody/tfoot (inclusive o
    `<tbody>` implícito que o lexbor insere), na ordem do documento, SEM
    entrar em tabelas aninhadas."""
    if tabela is None:
        return []
    linhas = []
    for filho in filhos(tabela, ("tr", "thead", "tbody", "tfoot")):
        if filho.tag == "tr":
            linhas.append(filho)
        else:
            linhas.extend(filhos(filho, ("tr",)))
    return linhas


def celulas_de_linha(tr):
    return filhos(tr, ("td", "th"))


def dict_from_row(headers, row):
    d = {}
    for i, cell in enumerate(row):
        key = headers[i] if i < len(headers) and headers[i] else f"col{i}"
        d[key] = cell
    return d


def tabela_como_dict(tabela) -> dict:
    """`{'headers': [...], 'rows': [...]}` — mesma forma polimórfica de
    `extract.tables` (rows vira lista de LISTAS quando só há cabeçalho)."""
    linhas = [
        [texto(c) for c in celulas_de_linha(tr)]
        for tr in linhas_de_tabela(tabela)
    ]
    linhas = [row for row in linhas if any(row)]
    if not linhas:
        return {"headers": [], "rows": []}
    headers = linhas[0]
    body = [dict_from_row(headers, r) for r in linhas[1:]] if len(linhas) > 1 else []
    return {"headers": headers, "rows": body or linhas}


def tabelas(fonte):
    saida = []
    for t in todos(fonte, "table"):
        d = tabela_como_dict(t)
        if d["headers"]:
            saida.append(d)
    return saida


# --- formulários ---------------------------------------------------------


def campos_hidden(fonte) -> dict:
    """Todos os `<input type=hidden>` de `fonte`, prontos para reenvio."""
    estado = {}
    for no in todos(fonte, "input[name]"):
        if attr(no, "type").lower() != "hidden":
            continue
        estado[attr(no, "name")] = attr(no, "value")
    return estado


def selects(fonte):
    return todos(fonte, "select")


def opcoes(select):
    """`[(value, rótulo), ...]` de um `<select>`."""
    if select is None:
        return []
    return [(attr(o, "value"), texto(o)) for o in filhos(select, ("option",))]


def valor_de_campo(fonte, nome: str) -> str:
    """`value` do `input[name="nome"]` — usado por `sso.py` para ler campos
    de formulário (ex.: `SAMLRequest`) sem depender da ordem dos atributos
    no HTML, ao contrário do regex que substitui."""
    no = um(fonte, f'input[name="{nome}"]')
    return attr(no, "value")


# --- links -----------------------------------------------------------


def ancoras(fonte):
    return todos(fonte, "a")


def oculto(no) -> bool:
    """`True` quando o `style` do nó contém `display:none` (sem espaços)."""
    style = attr(no, "style").replace(" ", "")
    return "display:none" in style


# --- scripts (a única porta para regex sobre JS) --------------------------


def script_com(fonte, marcador: str):
    """Corpo do primeiro `<script>` que contém `marcador`. Achar o `<script>`
    é DOM; o que se faz com o corpo dele (JS) é assunto de regex.

    `parse()` remove `<script>` por padrão (ver docstring do módulo); uma
    `fonte` em `str` é reparseada aqui mesmo com `scripts=True` para que haja
    algo a procurar. Se `fonte` já for uma árvore/nó, quem chamou precisa tê-
    la criado com `parse(html, scripts=True)`."""
    if isinstance(fonte, str):
        fonte = parse(fonte, scripts=True)
    for no in todos(fonte, "script"):
        corpo = no.text(deep=True)
        if marcador in corpo:
            return corpo
    return None
