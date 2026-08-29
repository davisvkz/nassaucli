"""`nassau documentos` — declarações e histórico acadêmico em PDF."""

from nassaucli import documentos as doc_mod
from nassaucli.errors import CliError


def cmd_listar(ctx):
    portal = ctx.c.portal()
    itens = doc_mod.listar(portal)
    return {"documentos": itens}


def cmd_baixar(ctx):
    args = ctx.args
    portal = ctx.c.portal()

    if args.tudo:
        itens = doc_mod.baixar_tudo(portal, args.saida, pausa=args.pausa)
        return {"itens": itens}

    if not args.chave:
        raise CliError('Informe <slug|"texto do link"> ou --tudo.', 2)
    return doc_mod.baixar(portal, args.chave, args.saida)


def cmd_comprovante_periodos(ctx):
    portal = ctx.c.portal()
    return {"periodos": doc_mod.periodos_comprovante(portal)}


def cmd_comprovante(ctx):
    args = ctx.args
    portal = ctx.c.portal()
    return doc_mod.baixar_comprovante(portal, getattr(args, "periodo", None), args.saida)
