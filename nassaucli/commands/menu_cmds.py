"""`nassau menu` — itens do menu do portal só acessíveis por postback."""

from nassaucli import menu as menu_mod
from nassaucli.auth import NoSessionError, get_client
from nassaucli.output import emit, error
from nassaucli.transport import AuthExpiredError, TransportError


def cmd_listar(args) -> int:
    try:
        portal = get_client(args.account)
        out = menu_mod.itens(portal)
    except NoSessionError as exc:
        return error(str(exc), 3)
    except (menu_mod.MenuError, TransportError, AuthExpiredError) as exc:
        return error(str(exc), 4)
    emit({"itens": out}, table=args.table)
    return 0


def cmd_abrir(args) -> int:
    try:
        portal = get_client(args.account)
    except NoSessionError as exc:
        return error(str(exc), 3)
    try:
        info = menu_mod.abrir(portal, args.rotulo, saida=args.saida, confirmar=args.confirmar)
    except menu_mod.AcaoNaoConfirmada as exc:
        return error(str(exc), 2)
    except menu_mod.MenuError as exc:
        return error(str(exc), 5)
    except (TransportError, AuthExpiredError) as exc:
        return error(str(exc), 4)
    emit(info, table=args.table)
    return 0
