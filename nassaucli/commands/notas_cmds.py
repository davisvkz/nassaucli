"""`nassau notas` — notas por disciplina, extraídas dos cards da home."""

from nassaucli import disciplinas as disc_mod
from nassaucli import notas as notas_mod
from nassaucli import textmatch


def cmd_notas(ctx):
    args = ctx.args
    portal = ctx.c.portal()
    if getattr(args, "periodos", False):
        return {"periodos": disc_mod.periodos(portal)}
    itens = notas_mod.coletar(portal, max_paginas=args.paginas, pausa=args.pausa,
                               periodo=getattr(args, "periodo", None))
    if getattr(args, "disciplina", None):
        itens = [i for i in itens if textmatch.combina(i["disciplina"], args.disciplina)]
    return {"disciplinas": itens}
