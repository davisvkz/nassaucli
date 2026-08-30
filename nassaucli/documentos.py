"""Declarações e histórico acadêmico (`/portalaluno/Relatorios.aspx`) +
comprovante de renovação por período (`/Aluno/ComprovanteRenovacao.aspx`).

Todos os itens dessa tela são disparados por `__doPostBack` no form da
própria página. Os ids reais (`wt59$wtMainContent$wt119` etc.) são gerados
pelo container OutSystems e mudam entre deploys — por isso **nenhum id entra
neste módulo**: `CATALOGO` mapeia um slug estável para o RÓTULO exibido, e
`postback.clicar` resolve o alvo lendo o HTML da página no momento da chamada
(o mesmo mecanismo que `disciplinas.selecionar` usa para nomes de disciplina).

O comprovante de renovação já era alcançável por `nassau menu abrir
"Comprovante de Renovação"`, mas esse caminho dispara o postback às cegas, sem
escolher o período — pega sempre o que já vier selecionado no `<select>`. As
funções `periodos_comprovante`/`baixar_comprovante` abaixo resolvem o período
explicitamente antes de clicar em "Baixar".

ATENÇÃO — achado investigando por que `documentos listar`/`baixar` param de
autenticar: nesta conta (matrícula 2026.2), o portal LEGADO
(`/portalaluno/*`, incluindo `Relatorios.aspx`) parece estar fora do alcance
do SSO automático (`infra/http/sso.establish`). Tentei duas entradas
diferentes do fluxo SAML — `OriginalURL=SelectCourse.aspx` (o padrão) e
`OriginalURL=IdPRouter` (achado num `Location` de `/portalaluno/Login.aspx`)
— e as duas, seguidas hop a hop até o POST final no ACS, sempre terminam
levando para o portal NOVO (`/aluno/IDP_ROUTE_LOGIN_ALUNO3.aspx`), nunca para
`/portalaluno/`. A home do portal novo (`MeuCursoHome.aspx`) não tem NENHUMA
referência a `portalaluno` no HTML/JS (busca pelo termo inteiro: zero
ocorrências) — não é um link escondido que `postback.py` deveria estar
resolvendo, é a ausência total de um caminho de navegação. Hipótese mais
provável: `/portalaluno/` é vestigial de um SIS anterior à federação ADFS, e
esta conta nunca teve vínculo com ele — não é sessão expirada, é a conta não
tendo pra onde o SSO a roteie. Reautenticar no navegador não resolve (o
navegador cairia no mesmo redirect). Isso não invalida o módulo — se alguma
conta AINDA tiver vínculo legado, o mecanismo de postback aqui continua
correto — só documenta que `documentos listar`/`baixar`/`baixar_tudo` podem
falhar com `AuthExpiredError` mesmo com a sessão do portal novo saudável, e
que isso não é bug da CLI.
"""

import re
import time

from nassaucli import media, postback
from nassaucli.constants import HOST_ALUNO

RELATORIOS_PATH = "/portalaluno/Relatorios.aspx"
COMPROVANTE_PATH = "/Aluno/ComprovanteRenovacao.aspx"

_SELECT_PERIODO = re.compile(
    r'<select\b[^>]*name="([^"]*wtPeriodoLetivoSelect)"[^>]*>(.*?)</select>', re.S
)
_OPTION = re.compile(r'<option\b[^>]*value="([^"]*)"[^>]*>([^<]*)</option>', re.S)

CATALOGO = {
    "historico": "Histórico Acadêmico",
    "vinculo": "Gerar Declaração de Vínculo",
    "regularidade": "Gerar Declaração de Regularidade do Curso",
    "ingresso-ead": "Gerar Declaração de Forma de Ingresso EAD",
    "vinculo-ead": "Gerar Declaração de Vínculo EAD",
    "vinculo-ead-polo": "Gerar Declaração de Vínculo EAD com polo",
    "aprovacao-ead": "Declaração do Sistema de Aprovação EAD",
    "carga-horaria": "Gerar Declaração Carga Horária Cumprida",
    "responsavel-financeiro": "Gerar Declaração Responsável Financeiro",
}


class DocumentoError(RuntimeError):
    pass


class DocumentoNaoEncontrado(DocumentoError):
    """Nem o slug do catálogo nem o texto dado casaram com um link real da
    página — distinto de outras falhas (rede, sessão) para exit code."""


def _html_atual(portal):
    return portal.get(RELATORIOS_PATH, host=HOST_ALUNO, timeout=90).text


def listar(portal):
    """O catálogo cruzado com o que a página REALMENTE tem agora.

    `disponivel: False` sinaliza drift (o rótulo sumiu de `Relatorios.aspx`,
    provavelmente porque o portal mudou o texto do link)."""
    html = _html_atual(portal)
    rotulos_vivos = {t["texto"] for t in postback.targets(html)}
    return [
        {"slug": slug, "rotulo": rotulo, "disponivel": rotulo in rotulos_vivos}
        for slug, rotulo in CATALOGO.items()
    ]


def _resolver_rotulo(chave):
    return CATALOGO.get(chave, chave)


def baixar(portal, chave, saida):
    """Dispara o postback de `chave` (slug do CATALOGO ou o texto do link) e
    salva o resultado em `saida`."""
    rotulo = _resolver_rotulo(chave)
    html = _html_atual(portal)
    try:
        resultado = postback.clicar(portal, RELATORIOS_PATH, html, rotulo,
                                    host=HOST_ALUNO, mutante=False)
    except postback.PostbackError as exc:
        if "Nenhum link encontrado" in str(exc):
            raise DocumentoNaoEncontrado(str(exc)) from exc
        raise DocumentoError(str(exc)) from exc

    resp = resultado["resp"]
    # Nome ESTÁVEL por slug/rótulo, não o nome que o servidor sugere: cada
    # geração de declaração vem com um nome aleatório diferente, o que
    # quebraria o "pula se já existir" (`media._gravar`) a cada chamada.
    nome_base = media.safe_name(chave if chave in CATALOGO else rotulo)
    dest_path = f"{saida.rstrip('/')}/{nome_base}.pdf"

    if media.is_download(resp):
        info = media.save_response_as(resp, dest_path)
    else:
        url = media.url_de_redirect_js(resp.text)
        if not url:
            raise DocumentoError(
                f"{rotulo!r}: o postback não devolveu um arquivo nem um link para um "
                "(pode ser que a declaração exija dados que este aluno não tem)."
            )
        info = media.download(url, dest_path, client=portal.client)
    info["nome"] = nome_base + ".pdf"

    info["slug"] = chave if chave in CATALOGO else None
    info["rotulo"] = rotulo
    return info


def baixar_tudo(portal, saida, pausa=0.8):
    out = []
    slugs = list(CATALOGO)
    for i, slug in enumerate(slugs):
        try:
            out.append({**baixar(portal, slug, saida), "status": "ok"})
        except DocumentoError as exc:
            out.append({"slug": slug, "rotulo": CATALOGO[slug], "status": "erro",
                        "erro": str(exc)})
        if i < len(slugs) - 1:
            time.sleep(pausa)
    return out


def _html_comprovante(portal):
    return portal.get(COMPROVANTE_PATH, host=HOST_ALUNO, timeout=90).text


def _select_periodo(html):
    m = _SELECT_PERIODO.search(html)
    if not m:
        raise DocumentoError(
            'Seletor de período não encontrado em ComprovanteRenovacao.aspx '
            "(a tela pode ter mudado)."
        )
    nome = m.group(1)
    # placeholder "Selecione" (value __ossli_0) não é um período real.
    opcoes = [v for v, _label in _OPTION.findall(m.group(2)) if not v.startswith("__ossli")]
    return nome, opcoes


def periodos_comprovante(portal, html=None):
    """Períodos letivos com comprovante de renovação disponível."""
    if html is None:
        html = _html_comprovante(portal)
    _nome, opcoes = _select_periodo(html)
    return opcoes


def baixar_comprovante(portal, periodo, saida):
    """Baixa o comprovante de renovação de `periodo` (ex.: "20262"). Sem
    `periodo`, usa o mais recente disponível."""
    html = _html_comprovante(portal)
    nome_select, opcoes = _select_periodo(html)
    if not opcoes:
        raise DocumentoNaoEncontrado("Nenhum período disponível para comprovante de renovação.")
    if periodo is None:
        periodo = opcoes[-1]
    elif periodo not in opcoes:
        raise DocumentoNaoEncontrado(
            f"Período {periodo!r} não encontrado; disponíveis: {', '.join(opcoes)}."
        )

    candidatos = postback.encontrar(html, "Baixar")
    if not candidatos:
        raise DocumentoNaoEncontrado(
            'Nenhum botão "Baixar" encontrado em ComprovanteRenovacao.aspx.'
        )

    state = postback.form_state(html, path=COMPROVANTE_PATH)
    state[nome_select] = periodo
    try:
        resp = postback.submit(
            portal, COMPROVANTE_PATH, state, candidatos[0], host=HOST_ALUNO, estado="completo",
        )
    except postback.PostbackError as exc:
        raise DocumentoError(str(exc)) from exc

    nome_base = f"comprovante-renovacao-{periodo}"
    dest_path = f"{saida.rstrip('/')}/{nome_base}.pdf"
    if media.is_download(resp):
        info = media.save_response_as(resp, dest_path)
    else:
        url = media.url_de_redirect_js(resp.text)
        if not url:
            raise DocumentoError(
                f"O postback do comprovante de {periodo} não devolveu um arquivo "
                "nem um link para um."
            )
        info = media.download(url, dest_path, client=portal.client)
    info["nome"] = nome_base + ".pdf"
    info["periodo"] = periodo
    return info
