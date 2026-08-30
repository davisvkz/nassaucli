"""Descrição estável e diffável de uma árvore de comando `click`/`typer`.

Usado para congelar a superfície inteira da CLI (nomes de comando, flags,
tipos, defaults, obrigatoriedade, help) num golden JSON, de forma que uma
mudança acidental na CLI falhe alto e claro.

Reescrito na migração pra `typer`: antes refletia sobre `argparse.Action`
(`parser._actions`, `_SubParsersAction`); agora reflete sobre
`click.Parameter`/`click.Command` (o que `typer.main.get_command()`
devolve) — os nomes de campo mudam (`dest`->`name`, `option_strings`->
`opts`, sem `kind` de classe argparse), mas o que é congelado é o mesmo:
nome, tipo, default, obrigatoriedade, help, ordem.
"""

import enum
from typing import Any, Dict, List, Optional


def _jsonable(value: Any) -> Any:
    if isinstance(value, enum.Enum):
        return value.value
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    # Nunca repr(): esconderia mudança de tipo (ex.: int 8 -> "8").
    raise TypeError(f"valor não serializável na superfície: {value!r}")


def _type_name(param) -> Optional[str]:
    t = getattr(param, "type", None)
    if t is None:
        return None
    return getattr(t, "name", type(t).__name__)


def _choices(param) -> Optional[List[Any]]:
    choices = getattr(getattr(param, "type", None), "choices", None)
    if not choices:
        return None
    return [_jsonable(c) for c in choices]


def _describe_param(param) -> Dict[str, Any]:
    return {
        "kind": type(param).__name__,
        "opts": list(param.opts),
        "name": param.name,
        "nargs": param.nargs,
        "default": _jsonable(param.default),
        "type": _type_name(param),
        "choices": _choices(param),
        "required": bool(param.required),
        "multiple": bool(getattr(param, "multiple", False)),
        "is_flag": bool(getattr(param, "is_flag", False)),
        "metavar": param.metavar,
        "help": getattr(param, "help", None),
    }


def describe_parser(cmd) -> Dict[str, Any]:
    """Descreve um `click.Command`/`click.Group`, recursando em subcomandos."""

    params = [_describe_param(p) for p in cmd.params]

    out: Dict[str, Any] = {"actions": params, "subparsers": None}
    commands = getattr(cmd, "commands", None)
    if commands:
        seen_ids = {}
        children = []
        for name, child in commands.items():
            child_id = id(child)
            if child_id in seen_ids:
                children.append({"name": name, "alias_of": seen_ids[child_id]})
                continue
            seen_ids[child_id] = name
            children.append({"name": name, "parser": describe_parser(child)})
        out["subparsers"] = {
            "dest": None,
            "required": True,
            "children": children,
        }
    return out
