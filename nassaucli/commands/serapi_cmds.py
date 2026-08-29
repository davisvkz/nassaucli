"""`nassau materiais` — contadores de recado/material/Sway/Forms por turma
(host `serapi.azurewebsites.net`, achado numa varredura de rede — ver
docstring de `nassaucli/serapi.py`)."""

from nassaucli import serapi


def cmd_materiais(ctx):
    portal = ctx.c.portal()
    return serapi.contadores(portal)
