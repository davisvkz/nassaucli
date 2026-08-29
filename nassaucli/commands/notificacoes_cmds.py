"""`nassau notificacoes` — ver docstring de `nassaucli/notificacoes.py`."""

from nassaucli import notificacoes as notif_mod


def cmd_listar(ctx):
    portal = ctx.c.portal()
    return notif_mod.listar(portal)


def cmd_sino(ctx):
    portal = ctx.c.portal()
    return {"painel": notif_mod.sino(portal)}
