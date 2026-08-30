"""nassau — CLI do Portal do Aluno UNINASSAU.

Saída JSON por padrão (pipeável a `jq`); use --table para leitura humana.
Autenticação por reuso dos cookies do navegador (`login`).

Migrada de argparse pra `typer`: cada comando é uma função anotada (ver
`nassaucli/commands/*_cmds.py::register`), registrada aqui na mesma ordem
que `cli/registry.py::ROOT` tinha antes desta migração — ordem observável em
`--help` e no golden de `tests/test_cli_surface.py`.
"""

import sys

import typer

from nassaucli import __version__, endpoints
from nassaucli.cli.runtime import OrderedGroup
from nassaucli.commands import (
    auth_cmds,
    ava_cmds,
    doc_cmds,
    estagios_cmds,
    menu_cmds,
    notas_cmds,
    notificacoes_cmds,
    pagamentos_cmds,
    portal_cmds,
    raw_cmds,
    serapi_cmds,
)

app = typer.Typer(
    cls=OrderedGroup,
    add_completion=True,
    pretty_exceptions_enable=False,  # o contrato de erro é o nosso JSON, não traceback do rich
    no_args_is_help=False,
    help="CLI do Portal do Aluno UNINASSAU (reusa cookies do navegador).",
)

# Ordem de registro == ordem de `--help` — mesma sequência que `ROOT` tinha
# no registry apagado: auth -> telas de endpoints.SCREENS -> os grupos
# escritos à mão, nesta mesma ordem.
auth_cmds.register(app)
portal_cmds.register(app)
notas_cmds.register(app)
doc_cmds.register(app)
menu_cmds.register(app)
pagamentos_cmds.register(app)
estagios_cmds.register(app)
notificacoes_cmds.register(app)
serapi_cmds.register(app)
raw_cmds.register(app)
ava_cmds.register(app)


def _screen_root_order():
    """Réplica de `_screen_nodes()` do registry apagado: nomes de comando na
    ordem de `endpoints.SCREENS`, colapsando cada `group` na posição da sua
    primeira ocorrência (hoje só `"legado"`)."""
    seen_group = set()
    order = []
    for key, spec in endpoints.SCREENS.items():
        group = spec.get("group")
        if group:
            if group not in seen_group:
                order.append(group)
                seen_group.add(group)
            continue
        order.append(spec.get("cmd", key))
    return order


_TOP_LEVEL_ORDER = (
    ["login", "whoami", "logout", "accounts"]
    + _screen_root_order()
    + ["notas", "documentos", "menu", "pagamentos", "estagios", "notificacoes",
       "materiais", "raw", "ava"]
)


def _reorder(commands, order):
    """Reordena um dict de comandos click pra bater com `order`.

    Necessário porque `typer.Typer` guarda comandos diretos
    (`@app.command()`) e sub-apps (`app.add_typer()`) em DUAS listas
    internas separadas (`registered_commands`/`registered_groups`) e monta o
    Group final percorrendo primeiro uma, depois a outra — perdendo a ordem
    de chamada real com que este módulo intercala os dois (ver
    `typer.main.get_group`). `OrderedGroup.list_commands` só preserva a
    ordem do dict `commands`; aqui é onde o dict é corrigido, uma vez, logo
    depois de montado.
    """
    faltando = [n for n in commands if n not in order]
    corrigido = {n: commands[n] for n in order if n in commands}
    corrigido.update({n: commands[n] for n in faltando})
    commands.clear()
    commands.update(corrigido)


def build_parser():
    """Mantido por compat com quem chamava `nassaucli.cli.build_parser()`
    (hoje só o snapshot de superfície em `tests/test_cli_surface.py`) —
    devolve o `click.Command` raiz."""
    cmd = typer.main.get_command(app)
    _reorder(cmd.commands, _TOP_LEVEL_ORDER)
    return cmd


def _expand_cookie_header_flag(argv):
    """`--cookie-header` é opcionalmente sem valor (lê stdin) — o mesmo
    `nargs='?', const='-'` que o argparse desta CLI usava antes. O typer (e o
    fork de click que ele vendoriza a partir da 0.24 em Python ≥3.10 — ver
    docstring de `cli/runtime.py`) não suporta mais essa forma de opção
    ("flag_value" foi removido da implementação própria do typer). Pré-
    processa argv à mão: se `--cookie-header` aparece sem um valor logo
    depois (fim da lista, ou o próximo token também é uma opção), insere
    "-" — mesma leitura de stdin de antes."""
    out = []
    i = 0
    while i < len(argv):
        tok = argv[i]
        out.append(tok)
        if tok == "--cookie-header":
            nxt = argv[i + 1] if i + 1 < len(argv) else None
            if nxt is None or nxt.startswith("-"):
                out.append("-")
        i += 1
    return out


def main(argv=None) -> int:
    argv = list(argv if argv is not None else sys.argv[1:])

    # --version: tratado à mão, não via typer.Exit — um Exit eager, sob
    # standalone_mode=False, vira um `int` comum indistinguível do retorno
    # de um comando de verdade (click absorve a exceção internamente); só
    # --version precisa sair por SystemExit(0), igual ao `action="version"`
    # do argparse que isto substituiu.
    if argv[:1] == ["--version"]:
        print(f"nassau {__version__}")
        raise SystemExit(0)

    argv = _expand_cookie_header_flag(argv)

    cmd = build_parser()
    try:
        rv = cmd.main(args=argv, prog_name="nassau", standalone_mode=False)
    except Exception as exc:
        # UsageError/BadParameter/NoSuchOption/... — duck-typed de propósito
        # (nunca importamos `click` aqui: ver docstring de cli/runtime.py).
        if hasattr(exc, "show") and hasattr(exc, "exit_code"):
            exc.show()
            raise SystemExit(exc.exit_code) from None
        raise
    return rv if isinstance(rv, int) else 0


if __name__ == "__main__":
    raise SystemExit(main())
