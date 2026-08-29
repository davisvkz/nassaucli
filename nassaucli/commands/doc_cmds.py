"""`nassau documentos` — declarações e histórico acadêmico em PDF."""

from nassaucli import documentos as doc_mod
from nassaucli.auth import NoSessionError, get_client
from nassaucli.output import emit, error
from nassaucli.transport import AuthExpiredError, TransportError


def cmd_listar(args) -> int:
    try:
        portal = get_client(args.account)
        itens = doc_mod.listar(portal)
    except NoSessionError as exc:
        return error(str(exc), 3)
    except (doc_mod.DocumentoError, TransportError, AuthExpiredError) as exc:
        return error(str(exc), 4)
    emit({"documentos": itens}, table=args.table)
    return 0


def cmd_baixar(args) -> int:
    try:
        portal = get_client(args.account)
    except NoSessionError as exc:
        return error(str(exc), 3)

    if args.tudo:
        try:
            itens = doc_mod.baixar_tudo(portal, args.saida, pausa=args.pausa)
        except (TransportError, AuthExpiredError) as exc:
            return error(str(exc), 4)
        emit({"itens": itens}, table=args.table)
        return 0

    if not args.chave:
        return error("Informe <slug|\"texto do link\"> ou --tudo.", 2)
    try:
        info = doc_mod.baixar(portal, args.chave, args.saida)
    except doc_mod.DocumentoNaoEncontrado as exc:
        return error(str(exc), 5)
    except doc_mod.DocumentoError as exc:
        return error(str(exc), 4)
    except (TransportError, AuthExpiredError) as exc:
        return error(str(exc), 4)
    emit(info, table=args.table)
    return 0
