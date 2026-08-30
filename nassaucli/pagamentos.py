"""Financeiro (`/Aluno/LinkTelaPagamentos.aspx`) além da leitura simples.

`nassau financeiro` já extrai as DUAS tabelas visíveis (a troca de aba
"A pagar" ⇄ "Pagos" é puramente client-side, CSS/JS — o servidor manda as
duas no mesmo HTML): `tables[0]` é "A pagar", `tables[1]` é "Pagos"
(histórico). Nada de postback é necessário para isso.

O que ESTE módulo resolve é o código PIX copia-e-cola de uma cobrança da aba
"A pagar" — e aqui o postback é de verdade: o botão "PIX" de uma linha dispara
no servidor a geração de uma cobrança PIX real (mesmo endpoint que o botão do
navegador usa). Por isso `pix()` trata isso como ação MUTANTE, no mesmo padrão
de `menu.abrir(..., confirmar=True)` — nunca dispara sem confirmação
explícita, mesmo não envolvendo pagamento algum em si.

Nota de escopo: a aba "Pagos" (`wtTab_Pagos`) tem paginação própria
(`wtPaginacao`) — `nassau financeiro` só lê a 1ª página, como o resto do
projeto (nenhum request extra é disparado). Não há dado nesta conta para
validar a paginação ao vivo; ficou fora desta rodada.

Cada cobrança também tem um botão "Crédito" (osajax, mesmo widget block do
PIX). Testado com cautela — um único clique, sem preencher nenhum dado de
cartão depois: a resposta não traz formulário nenhum, só um
`{"__RedirectToURL": "/Aluno/Pagamentos_listagem.aspx"}` no delta (que
`postback.parse_delta()` ignora — só extrai `outers`, por isso o resultado
aparente é "nenhum widget atualizado"). Seguindo o redirect (GET simples), a
tela é **idêntica** a `LinkTelaPagamentos.aspx` — mesmas duas tabelas, mesmas
cobranças, nada de token/URL de gateway/formulário de cartão. Ou é um
passo intermediário de um fluxo maior (que exigiria mais cliques pra
prosseguir) ou realmente não expõe nada além do que `financeiro` já mostra —
de qualquer forma, não há dado novo pra extrair sem entrar num fluxo de
pagamento de cartão de verdade, o que fica decididamente fora de escopo.
Nenhum efeito colateral observado (as cobranças continuam iguais depois).
"""

from nassaucli import dom, postback, textmatch
from nassaucli.constants import HOST_ALUNO
from nassaucli.endpoints import get as get_screen


class PagamentosError(RuntimeError):
    pass


class AcaoNaoConfirmada(PagamentosError):
    pass


def _path():
    return get_screen("financeiro")["path"]


def _tabela_apagar(html):
    tabela = dom.por_sufixo_de_id(html, "wtTab_Apagar_table", tag="table")
    if tabela is None:
        raise PagamentosError(
            "Tabela \"A pagar\" não encontrada em LinkTelaPagamentos.aspx "
            "(a tela pode ter mudado)."
        )
    return tabela


def _linhas_apagar(html):
    """As <tr> de corpo (sem o thead) da tabela "A pagar", na mesma ordem que
    `nassau financeiro --table` mostra (1-based para quem chama)."""
    return dom.linhas_de_tabela(_tabela_apagar(html))[1:]  # a primeira é o thead


def _valores(tr):
    return [dom.texto(c) for c in dom.celulas_de_linha(tr)]


def cobrancas(html):
    """As cobranças da aba "A pagar", com índice 1-based para uso em `pix()`.

    Um único parse da tabela (não dois sincronizados por índice): as linhas
    de `_linhas_apagar` e as linhas usadas para montar o dict vêm da mesma
    árvore."""
    todas = dom.linhas_de_tabela(_tabela_apagar(html))
    if len(todas) < 2:
        return []
    headers = _valores(todas[0])
    return [
        {"indice": i, **dom.dict_from_row(headers, _valores(tr))}
        for i, tr in enumerate(todas[1:], start=1)
    ]


def _extrair_codigo_pix(html):
    # O valor em si vem num <input>/<span> cujo id termina em wtCopiaCodPIX;
    # não hardcoda o id completo (muda por deploy), só o sufixo estável.
    no = dom.por_sufixo_de_id(html, "wtCopiaCodPIX")
    if no is None:
        return None
    bruto = no.attributes.get("value")  # <input value=…> — distingue de "" real
    if bruto is None:
        bruto = dom.texto(no)  # <span>…</span>
    return dom.normalizar(bruto) or None


def pix(portal, html, indice, *, confirmar=False):
    """Resolve o código PIX copia-e-cola da cobrança `indice` (1-based, ver
    `cobrancas()`). MUTANTE: exige `confirmar=True` — ver docstring do módulo.
    """
    if not confirmar:
        raise AcaoNaoConfirmada(
            "Gerar um código PIX dispara uma cobrança real no financeiro; "
            "repita com --confirmar se é isso que você quer."
        )
    linhas = _linhas_apagar(html)
    if not (1 <= indice <= len(linhas)):
        raise PagamentosError(
            f"Índice {indice} fora do intervalo (1..{len(linhas)}) de cobranças "
            '"A pagar".'
        )
    linha = linhas[indice - 1]
    candidatos = [
        t for t in postback.targets(linha)
        if textmatch.norm(t["texto"]) == textmatch.norm("PIX")
    ]
    if not candidatos:
        raise PagamentosError(
            f'Nenhum botão "PIX" encontrado na cobrança {indice} (já paga? '
            "sem opção PIX disponível?)."
        )
    if len(candidatos) > 1:
        raise PagamentosError(
            f'{len(candidatos)} candidatos ambíguos para "PIX" na cobrança {indice}; '
            "ação mutante não é disparada às cegas."
        )

    path = _path()
    try:
        state = postback.form_state(html, path=path)
        resp = postback.submit(portal, path, state, candidatos[0], host=HOST_ALUNO,
                                estado="minimo")
    except postback.PostbackError as exc:
        raise PagamentosError(str(exc)) from exc
    codigo = _extrair_codigo_pix(resp.text)
    if not codigo:
        raise PagamentosError(
            f"O postback do PIX respondeu, mas não achei o código copia-e-cola "
            f"(wtCopiaCodPIX) na resposta da cobrança {indice}."
        )
    return {"indice": indice, "codigo_pix": codigo}
