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
"""

import re

from nassaucli import extract, postback, textmatch
from nassaucli.constants import HOST_ALUNO
from nassaucli.endpoints import get as get_screen

_TABLE_APAGAR = re.compile(
    r'<table\b[^>]*id="[^"]*wtTab_Apagar_table"[^>]*>.*?</table>', re.S
)
_TR = re.compile(r"<tr\b[^>]*>.*?</tr>", re.S)


class PagamentosError(RuntimeError):
    pass


class AcaoNaoConfirmada(PagamentosError):
    pass


def _path():
    return get_screen("financeiro")["path"]


def _linhas_apagar(html):
    """As <tr> de corpo (sem o thead) da tabela "A pagar", na mesma ordem que
    `nassau financeiro --table` mostra (1-based para quem chama)."""
    m = _TABLE_APAGAR.search(html)
    if not m:
        raise PagamentosError(
            "Tabela \"A pagar\" não encontrada em LinkTelaPagamentos.aspx "
            "(a tela pode ter mudado)."
        )
    trs = _TR.findall(m.group(0))
    return trs[1:]  # a primeira é o <thead>


def cobrancas(html):
    """As cobranças da aba "A pagar", com índice 1-based para uso em `pix()`."""
    linhas = _linhas_apagar(html)
    tabela = extract.tables(_TABLE_APAGAR.search(html).group(0))
    rows = tabela[0]["rows"] if tabela else []
    return [
        {"indice": i, **(rows[i - 1] if i - 1 < len(rows) else {})}
        for i in range(1, len(linhas) + 1)
    ]


def _extrair_codigo_pix(html):
    # O valor em si vem num <input>/<span> cujo id termina em wtCopiaCodPIX;
    # não hardcoda o id completo (muda por deploy), só o sufixo estável.
    m = re.search(
        r'id="[^"]*wtCopiaCodPIX"[^>]*(?:value="([^"]*)"|>([^<]*)<)', html
    )
    if not m:
        return None
    valor = m.group(1) if m.group(1) is not None else m.group(2)
    return extract.clean_text(valor) or None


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
