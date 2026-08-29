"""Portal de estágios (`/Estagios/`) — módulo OutSystems próprio, fora de
`/Aluno/`, descoberto seguindo o link "Portal de estágios" do menu.

`processos()` lê a tabela "Lista de processos" (Processo, Status, Local do
Estágio, Tipo, Data de abertura) — nesta conta vem sempre vazia
("Nenhum processo encontrado..."), o que é um resultado válido, não um erro.

`materiais()` lista o catálogo de "Materiais de Apoio" cruzado com o que a
página realmente tem agora, no mesmo padrão de `documentos.listar()`
(`disponivel: False` sinaliza drift). `baixar_guia()` tenta o item "Baixe o
guia de estágio!" — testado ao vivo: é um `__doPostBack` de verdade (não um
`OsAjax` puro como o sino de notificações), mas o submit de formulário comum
que resolve todo o resto do projeto devolve a MESMA página, sem link nem
arquivo — o widget de download deve depender de algum estado client-side que
o postback simples não reproduz. Reconfirmado numa varredura de rede com um
Chrome real (playwright): o clique de verdade no navegador dispara
`POST /Estagios/Estagios.aspx` (não `/Estagios/`) e **nenhum download
acontece** (`expect_download` do playwright estourou 25s) — não é limitação
só do transporte HTTP simples da CLI, o próprio navegador não recebe o
arquivo com os cookies desta conta. `baixar_guia()` relata essa falha
explicitamente (`EstagioError`) em vez de fingir sucesso, no mesmo espírito
do ElasticSearch em `menu.py`; não há workaround conhecido além de
`nassau raw post`. **De propósito não** expõe "Modelos de documentos"
(`EstagioModeloDocumentos.aspx`): esse GET devolveu >36 MB e estourou timeout
na sondagem ao vivo (não é uma declaração, é um pacote de anexos); baixe
manualmente pelo navegador se precisar.

Como em `documentos.py`/`menu.py`, nenhum id de widget OutSystems é
hardcodado — os postbacks são resolvidos pelo TEXTO do link, lido no HTML da
página no momento da chamada.

Ação deliberadamente FORA de escopo: "Obrigatório"/"Não obrigatório" no topo
da tela abrem um processo de estágio NOVO (mutante) — não há comando para
isso.
"""

import re

from nassaucli import extract, media, postback
from nassaucli.constants import HOST_ALUNO

ESTAGIOS_PATH = "/Estagios/"

_TABLE_PROCESSOS = re.compile(
    r'<table\b[^>]*id="[^"]*wtTableEstagioProcessos"[^>]*>.*?</table>', re.S
)

MATERIAIS = {
    "guia": "Baixe o guia de estágio!",
    "modelos-documentos": "Modelos de documentos",
    "faq": "Acesse o FAQ Estágio",
}


class EstagioError(RuntimeError):
    pass


class MaterialNaoEncontrado(EstagioError):
    pass


def _html_atual(portal):
    return portal.get(ESTAGIOS_PATH, host=HOST_ALUNO, timeout=90).text


def processos(portal, html=None):
    """Lista de processos de estágio (linha vazia == lista vazia, não erro)."""
    if html is None:
        html = _html_atual(portal)
    m = _TABLE_PROCESSOS.search(html)
    if not m:
        raise EstagioError(
            'Tabela "Lista de processos" não encontrada em /Estagios/ '
            "(o portal pode ter mudado)."
        )
    tabela = extract.tables(m.group(0))
    if not tabela:
        return []
    linhas = tabela[0]["rows"]
    out = []
    for linha in linhas:
        valores = [v for v in linha.values() if v]
        if len(valores) == 1 and "Nenhum processo encontrado" in valores[0]:
            continue
        out.append(linha)
    return out


def materiais(portal, html=None):
    """Catálogo de "Materiais de Apoio" cruzado com o que a página tem agora."""
    if html is None:
        html = _html_atual(portal)
    rotulos_vivos = {t["texto"] for t in postback.targets(html)}
    rotulos_vivos |= set(_hrefs_com_texto(html))
    return [
        {"slug": slug, "rotulo": rotulo, "disponivel": rotulo in rotulos_vivos}
        for slug, rotulo in MATERIAIS.items()
    ]


def _hrefs_com_texto(html):
    """Texto de <a> com href real (não postback) — cobre "Modelos de
    documentos", que navega direto em vez de disparar __doPostBack/OsAjax."""
    for m in re.finditer(r"<a\b([^>]*)>(.*?)</a>", html, re.S):
        attrs, inner = m.group(1), m.group(2)
        if re.search(r'href="(?!javascript:|#)', attrs):
            texto = extract.clean_text(inner)
            if texto:
                yield texto


def baixar_guia(portal, saida):
    """Tenta baixar "Baixe o guia de estágio!" — ver docstring do módulo:
    testado ao vivo, o postback simples não dispara o download real (falha
    honestamente com `EstagioError`, não finge sucesso)."""
    html = _html_atual(portal)
    try:
        resultado = postback.clicar(
            portal, ESTAGIOS_PATH, html, MATERIAIS["guia"],
            host=HOST_ALUNO, mutante=False,
        )
    except postback.PostbackError as exc:
        if "Nenhum link encontrado" in str(exc):
            raise MaterialNaoEncontrado(str(exc)) from exc
        raise EstagioError(str(exc)) from exc

    resp = resultado["resp"]
    dest_path = f"{saida.rstrip('/')}/guia-de-estagio.pdf"
    if media.is_download(resp):
        info = media.save_response_as(resp, dest_path)
    else:
        url = media.url_de_redirect_js(resp.text)
        if not url:
            raise EstagioError(
                'O postback do guia não devolveu um arquivo nem um link para um.'
            )
        info = media.download(url, dest_path, client=portal.client)
    info["nome"] = "guia-de-estagio.pdf"
    info["slug"] = "guia"
    return info
