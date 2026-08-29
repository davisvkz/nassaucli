"""`nassau menu` — itens do menu do portal só acessíveis por postback."""

from nassaucli import menu as menu_mod
from nassaucli.auth import get_client


def cmd_listar(args):
    portal = get_client(args.account)
    out = menu_mod.itens(portal)
    return {"itens": out}


def cmd_abrir(args):
    portal = get_client(args.account)
    return menu_mod.abrir(portal, args.rotulo, saida=args.saida, confirmar=args.confirmar)
