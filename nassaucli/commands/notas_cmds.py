"""`nassau notas` — notas por disciplina, extraídas dos cards da home."""

from nassaucli import notas as notas_mod
from nassaucli import textmatch
from nassaucli.auth import get_client


def cmd_notas(args):
    portal = get_client(args.account)
    itens = notas_mod.coletar(portal, max_paginas=args.paginas, pausa=args.pausa)
    if getattr(args, "disciplina", None):
        itens = [i for i in itens if textmatch.combina(i["disciplina"], args.disciplina)]
    return {"disciplinas": itens}
