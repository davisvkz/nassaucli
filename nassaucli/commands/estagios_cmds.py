"""`nassau estagios` — portal de estágios (`/Estagios/`)."""

from nassaucli import estagios as estagios_mod


def cmd_listar(ctx):
    portal = ctx.c.portal()
    return {"processos": estagios_mod.processos(portal)}


def cmd_materiais(ctx):
    portal = ctx.c.portal()
    return {"materiais": estagios_mod.materiais(portal)}


def cmd_guia(ctx):
    portal = ctx.c.portal()
    return estagios_mod.baixar_guia(portal, ctx.args.saida)
