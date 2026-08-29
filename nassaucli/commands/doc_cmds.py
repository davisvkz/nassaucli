"""`nassau documentos` — declarações e histórico acadêmico em PDF."""

from nassaucli import documentos as doc_mod
from nassaucli.auth import get_client
from nassaucli.errors import CliError


def cmd_listar(args):
    portal = get_client(args.account)
    itens = doc_mod.listar(portal)
    return {"documentos": itens}


def cmd_baixar(args):
    portal = get_client(args.account)

    if args.tudo:
        itens = doc_mod.baixar_tudo(portal, args.saida, pausa=args.pausa)
        return {"itens": itens}

    if not args.chave:
        raise CliError('Informe <slug|"texto do link"> ou --tudo.', 2)
    return doc_mod.baixar(portal, args.chave, args.saida)
