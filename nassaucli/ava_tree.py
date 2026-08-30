"""Travessia PURA da árvore que `AVA.discipline()` devolve — sem `self`, sem
I/O. Extraído de `ava.py` (que reexporta os três nomes por compatibilidade:
`ava.iter_units`/`iter_leaves`/`_month_ranges` continuam funcionando) porque
já eram uma unidade separável de fato: `tests/test_ava_tree.py` (9 testes)
já os exercitava sem nenhum fake, prova de que não dependiam do resto do
módulo — só faltava o arquivo próprio.
"""

from datetime import date, timedelta


def mes_corrente():
    """(início, fim) do mês corrente, como ISO — fallback quando `--de`/
    `--ate` faltam (`ava calendario`/`ava avaliacoes`)."""
    hoje = date.today()
    inicio = hoje.replace(day=1)
    fim = date(hoje.year + (hoje.month == 12), (hoje.month % 12) + 1, 1) - timedelta(days=1)
    return inicio.isoformat(), fim.isoformat()


def resolver_intervalo(de, ate):
    """`(de, ate)` com qualquer lado ausente preenchido pelo mês corrente —
    o merge que `ava calendario`/`ava avaliacoes` faziam cada um por conta
    própria, byte a byte igual."""
    if de and ate:
        return de, ate
    de_default, ate_default = mes_corrente()
    return de or de_default, ate or ate_default


def _month_ranges(start_date, end_date):
    """Fatia [start_date, end_date] (strings "YYYY-MM-DD") em pedaços de até
    um mês corrido — `/calendar/bookings` rejeita faixas maiores com
    `DATE_RANGE_EXCEEDS_LIMIT`; os outros tipos toleram, mas fatiar sempre é
    inofensivo e mantém um único código de chamada."""
    d0 = date.fromisoformat(start_date)
    d1 = date.fromisoformat(end_date)
    if d1 < d0:
        raise ValueError(f"end_date ({end_date}) é anterior a start_date ({start_date}).")
    cur = d0
    while cur <= d1:
        nxt = min(cur + timedelta(days=30), d1)
        yield cur.isoformat(), nxt.isoformat()
        cur = nxt + timedelta(days=1)


def iter_units(discipline):
    """Percorre a árvore `organization` e devolve as UNITS achatadas."""
    out = []

    def walk(node, folder=""):
        if isinstance(node, dict):
            ct = node.get("content_type")
            if ct == "UNITS":
                out.append({
                    "uuid": node.get("uuid"),
                    "name": node.get("name"),
                    "tag": node.get("tag"),
                    "folder": folder,
                })
            name = node.get("name", folder)
            for key in ("content", "organization", "children"):
                if isinstance(node.get(key), list):
                    for c in node[key]:
                        walk(c, name if ct == "FOLDER" else folder)
        elif isinstance(node, list):
            for c in node:
                walk(c, folder)

    walk(discipline)
    return out


def iter_leaves(discipline):
    """Folhas de conteúdo (FILES/WEBLESSONS/PAGES/WEBLINK/LTI/TUTORIAL)
    achatadas, com a unidade pai.

    `PAGES` são "webaulas" — uma página com um link (geralmente pra gravação
    Spalla de uma aula ao vivo) em `page["body"]` (HTML); ver `AVA.page()`.
    `WEBLINK` é um link externo pra resolver com `AVA.weblinks(uuid)`; `LTI`
    é um lançamento LTI (mesmo esquema de `sofia()`, mas de outro provedor) —
    achados lendo o dispatcher de clique do SPA nos chunks JS
    (`["WEBLINK","LTI","FILES","PAGES","UNITS"].includes(content_type)`).
    `TUTORIAL` é um tipo à parte no mesmo dispatcher (`content_type ===
    "TUTORIAL"` abre `leaf["url"]` direto, sem resolver por uuid — achado
    cavando o comando `ava tutoriais`, que só lista `/tutorials` solto e não
    tinha pego que o MESMO tipo também aparece embutido na árvore de
    `discipline()`). Nenhuma das 4 disciplinas desta conta tem uma folha
    `WEBLINK`/`LTI`/`TUTORIAL` pra confirmar contra dado real, mas o código
    do app trata os quatro igual a `FILES`/`PAGES` — inclui-los aqui é
    seguro mesmo sem confirmação ao vivo.

    `WEBLESSONS` tem DUAS fontes na árvore de `discipline()`, achadas em
    momentos diferentes: dentro de `content` (mesmo tratamento de sempre,
    sem campos extras) e em `weblessonsContent` — um array separado por nó
    (achado só cavando a árvore inteira pedindo mais dado de `progress`/
    `teachers`; ficava invisível porque o walk original só descia por
    `content`/`organization`/`children`). Essa segunda fonte é a aula ao vivo
    de verdade: link do Teams em `url`, `start_date`, `status`
    (`SCHEDULED`/`INITIATED`) e `recording` (1 quando já é a gravação, não o
    aviso da aula futura) — por isso ganha campos extra que as `WEBLESSONS`
    de `content` não têm (ficam `None` lá). `ava_download.baixar_disciplina`
    só sabe baixar `FILES`/`PAGES`; `WEBLESSONS` sempre foi ignorado no
    download, então expor mais entradas dela não muda `ava baixar`.
    """
    out = []

    def emit(node, ct, unit):
        out.append({
            "type": ct,
            "uuid": node.get("uuid"),
            "name": node.get("name"),
            "unit_uuid": (unit or {}).get("uuid") if unit else None,
            "unit_name": (unit or {}).get("name") if unit else None,
            "url": node.get("url"),
            "start_date": node.get("start_date"),
            "status": node.get("status"),
            "recording": node.get("recording"),
        })

    def walk(node, unit=None):
        if isinstance(node, dict):
            ct = node.get("content_type")
            cur_unit = node if ct == "UNITS" else unit
            if ct in ("FILES", "WEBLESSONS", "PAGES", "WEBLINK", "LTI", "TUTORIAL"):
                emit(node, ct, unit)
            if isinstance(node.get("weblessonsContent"), list):
                for w in node["weblessonsContent"]:
                    emit(w, w.get("content_type", "WEBLESSONS"), cur_unit)
            for key in ("content", "organization", "children"):
                if isinstance(node.get(key), list):
                    for c in node[key]:
                        walk(c, cur_unit)
        elif isinstance(node, list):
            for c in node:
                walk(c, unit)

    walk(discipline)
    return out
