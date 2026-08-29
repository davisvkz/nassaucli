"""`nassau notas` — notas por disciplina, extraídas dos cards da home."""

from nassaucli import disciplinas as disc_mod
from nassaucli import notas as notas_mod
from nassaucli import textmatch
from nassaucli.auth import NoSessionError, get_client
from nassaucli.output import emit, error
from nassaucli.transport import AuthExpiredError, TransportError


def cmd_notas(args) -> int:
    try:
        portal = get_client(args.account)
        itens = notas_mod.coletar(portal, max_paginas=args.paginas, pausa=args.pausa)
    except NoSessionError as exc:
        return error(str(exc), 3)
    except (disc_mod.DisciplinaError, TransportError, AuthExpiredError) as exc:
        return error(str(exc), 4)

    if getattr(args, "disciplina", None):
        itens = [i for i in itens if textmatch.combina(i["disciplina"], args.disciplina)]

    emit({"disciplinas": itens}, table=args.table)
    return 0
