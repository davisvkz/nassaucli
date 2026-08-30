"""Itens do menu de `MeuCursoHome.aspx` só acessíveis por postback.

Cobre os itens descobertos no menu do portal atual que não têm uma URL GET
própria (Meus documentos, Certificados e diplomas, Mudança de Curso, Abrir
Chamado, etc.). Igual a `documentos.py`, nada de id de widget hardcodado — o
alvo é resolvido pelo texto do link no HTML lido na hora.

Regra dura: itens em `MUTANTES` mudam algo de verdade no portal (abrem
chamado, trocam curso/turma/turno, iniciam uma transferência) e só disparam
com `--confirmar`, sem retry entre candidatos ambíguos. Itens em `LEITURA`
são navegação — visualizar/baixar algo que já existe — e toleram tentar os
candidatos em ordem, como `documentos.baixar` já faz.

**Correção**: uma varredura de rede com um Chrome real (playwright) mostrou
que o sino de notificações estava documentado errado aqui — o widget testado
antes (alvo `…SatinUIFramework_wt102$block$wt11`) não é o sino de verdade, é
outro elemento cujo texto também casa com "Notificações". O sino real
(`…SatinUIFramework_wt56$block$wtLinkToggle`, ação OutSystems
`SinoV2.ToggleShowPopup`) FUNCIONA — só que não com `submit()` comum: é
preciso replicar o envelope AJAX do `OsAjax` (`_ts`, `__AJAX`,
`X-Requested-With`), capturado byte a byte e implementado em
`postback.osajax()`/`postback.parse_delta()`. Por isso "Notificações" saiu de
`LEITURA` — o comando certo é `nassau notificacoes sino` (mais a tela
dedicada, `nassau notificacoes listar`), em `notificacoes.py`.

Ainda confirmado como AJAX puro sem workaround, este sim sem candidato certo:
- **Busca global / ElasticSearch** (`wtBtnConsultaES`, `display:none` na
  home): responde ao transporte OsAjax (delta chega), mas não há campo de
  termo nenhum na página nem query string que funcione (`?Search=`/`?Termo=`/
  `?Busca=`/`?q=`) — não há o que buscar, mesmo com o transporte certo.
"""

import os

from nassaucli import extract, media, postback, textmatch
from nassaucli.constants import HOST_ALUNO
from nassaucli.constants import MEU_CURSO_PATH as MENU_PATH
from nassaucli.errors import ConfirmacaoNecessaria, exigir_confirmacao

LEITURA = (
    "Meus documentos",
    "Certificados e diplomas",
    "Comprovante de Renovação",
    "Portal de estágios",
    "Portal do Formando",
    "Acompanhar Chamados",
)

MUTANTES = (
    "Mudança de Curso",
    "Mudança de Turma",
    "Mudança de Turno",
    "Transferência de Faculdade",
    "Transferência de Polo de apoio presencial EAD",
    "Abrir Chamado",
)


class MenuError(RuntimeError):
    pass


class AcaoNaoConfirmada(ConfirmacaoNecessaria, MenuError):
    pass


def _e_mutante(rotulo):
    return any(textmatch.combina(rotulo, m) for m in MUTANTES)


def _html_atual(portal):
    return portal.get(MENU_PATH, host=HOST_ALUNO, timeout=90).text


def itens(portal):
    """Itens conhecidos que a página tem AGORA, com quantos candidatos cada
    rótulo casou (3 ids duplicados por perfil é o caso comum) e se é mutante."""
    html = _html_atual(portal)
    vivos = postback.targets(html)
    out, vistos = [], set()
    for rotulo in LEITURA + MUTANTES:
        chave = textmatch.norm(rotulo)
        if chave in vistos:
            continue
        candidatos = [t for t in vivos if textmatch.combina(t["texto"], rotulo)]
        if not candidatos:
            continue
        vistos.add(chave)
        out.append({
            "rotulo": rotulo,
            "mutante": rotulo in MUTANTES,
            "candidatos": len(candidatos),
        })
    return out


def abrir(portal, rotulo, *, saida="./menu", confirmar=False):
    html = _html_atual(portal)
    mutante = _e_mutante(rotulo)
    if mutante:
        exigir_confirmacao(
            confirmar, AcaoNaoConfirmada,
            f"{rotulo!r} muda algo de verdade no portal (matrícula, curso, "
            "chamado...). Repita com --confirmar se é isso que você quer.",
        )
    try:
        resultado = postback.clicar(portal, MENU_PATH, html, rotulo,
                                    host=HOST_ALUNO, mutante=mutante)
    except postback.PostbackError as exc:
        raise MenuError(str(exc)) from exc

    resp = resultado["resp"]
    if media.is_download(resp):
        info = media.save_response(resp, saida, fallback=media.safe_name(rotulo))
        info["tipo"] = "download"
        return info

    # Alinhado com documentos.baixar/estagios.baixar_guia: a resposta pode
    # ser HTML que só aponta pro arquivo real via redirect client-side
    # (window.open/location.href/meta refresh) — sem isto, esses itens
    # sempre caíam direto no `extract` como se fossem uma tela de navegação.
    url = media.url_de_redirect_js(resp.text)
    if url:
        dest_path = os.path.join(saida, media.safe_name(rotulo))
        info = media.download(url, dest_path, client=portal)
        info["tipo"] = "download"
        info["nome"] = os.path.basename(dest_path)
        return info

    data = extract.extract(resp.text, strategy="auto")
    data["tipo"] = "html"
    data["url_final"] = str(getattr(resp, "url", "") or "")
    return data
