"""Notas por disciplina, extraídas dos cards de `MeuCursoHome.aspx`.

Não existe tela dedicada de notas no portal: o router
`/idprouter/LinkFromCoexistence.aspx?Page=` só aceita `SEGUNDACHAMADA` (testado
com NOTAS, BOLETIM, HISTORICO, FREQUENCIA, ACADEMICO, REQUERIMENTO,
DOCUMENTOS — todos caem de volta na home). O único lugar onde a nota aparece é
o card de cada disciplina na home, no formato (valor ANTES do rótulo, como o
OutSystems costuma renderizar destaques):

    "- - 1ª AVALIAÇÃO DATA DE INÍCIO 20/07/2026 Nota média da turma 0.00"

Reusa `disciplinas.listar(bruto=True)` para paginação/rebobinagem/dedup, e só
aplica as regexes específicas de nota sobre `row["bruto"]`.

Não há fonte de dados de FREQUÊNCIA em nenhuma tela mapeada — por isso não
existe `frequencia.py`/`nassau frequencia`. Confirmado de novo ao vivo: o
texto "notas, faltas e acesso aos materiais" que aparece no card da home é só
o copy do tour guiado (`data-intro` do introJs) — disparar o próprio postback
do card (`…wtList_disciplinasAtual$ctl00$wt90`) devolve a home IDÊNTICA, sem
nenhum dado de falta/frequência novo.

Por padrão só o período "atual" da sessão é lido; `coletar(..., periodo=...)`
troca a timeline da home (`wtDivTimeLine`) para outro período ANTES de listar
— ver `disciplinas.trocar_periodo`/`disciplinas.periodos`.
"""

import re

from nassaucli import disciplinas

_AVALIACAO = re.compile(
    r"(-\s*-|\d+(?:[.,]\d+)?)\s*(\d+)ª\s*AVALIA[ÇC][ÃA]O", re.I
)
_MEDIA_TURMA = re.compile(r"Nota m[ée]dia da turma\s*(-\s*-|\d+(?:[.,]\d+)?)", re.I)


def _num(bruto):
    if bruto is None:
        return None
    bruto = bruto.strip()
    if not bruto or re.fullmatch(r"-\s*-", bruto):
        return None
    return float(bruto.replace(",", "."))


def parse_linha(bruto):
    """{avaliacoes: [{"nome", "nota"}], media_turma}."""
    avaliacoes = [
        {"nome": f"{m.group(2)}ª AVALIAÇÃO", "nota": _num(m.group(1))}
        for m in _AVALIACAO.finditer(bruto)
    ]
    media_m = _MEDIA_TURMA.search(bruto)
    return {
        "avaliacoes": avaliacoes,
        "media_turma": _num(media_m.group(1)) if media_m else None,
    }


def coletar(portal, max_paginas=disciplinas.MAX_PAGINAS, pausa=disciplinas.PAUSA_PADRAO,
            periodo=None):
    """Uma entrada por disciplina matriculada, com as notas já parseadas.

    `periodo` (ex.: "2026.2"), se passado, troca a timeline da home pra esse
    período ANTES de listar — ver `disciplinas.trocar_periodo`. Sem isso, só
    o período "atual" da sessão é alcançável (a limitação original deste
    módulo, ver docstring do arquivo)."""
    html_inicial = disciplinas.trocar_periodo(portal, periodo) if periodo else None
    linhas = disciplinas.listar(portal, max_paginas=max_paginas, pausa=pausa, bruto=True,
                                 html=html_inicial)
    out = []
    for linha in linhas:
        info = parse_linha(linha.get("bruto") or "")
        out.append({
            "disciplina": linha["nome"],
            "professor": linha["professor"],
            "data_inicio": linha["data_inicio"],
            "avaliacoes": info["avaliacoes"],
            "media_turma": info["media_turma"],
        })
    return out
