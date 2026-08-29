"""`nassau menu` — itens do menu do portal só acessíveis por postback."""

from nassaucli import menu as menu_mod


def cmd_listar(ctx):
    portal = ctx.c.portal()
    out = menu_mod.itens(portal)
    return {"itens": out}


def cmd_abrir(ctx):
    args = ctx.args
    portal = ctx.c.portal()
    return menu_mod.abrir(portal, args.rotulo, saida=args.saida, confirmar=args.confirmar)
