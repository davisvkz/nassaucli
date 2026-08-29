"""Modelo de dados declarativo da árvore de comandos.

`cli/registry.py` preenche `ArgSpec`/`CommandSpec`/`GroupSpec`; `cli/parser.py`
percorre essa árvore e monta um `argparse.ArgumentParser` mecanicamente —
byte-idêntico ao que era construído à mão em `cli.py` antes desta refatoração
(mesmos nomes, mesma ordem de `--help`, mesmos defaults).
"""

from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional, Tuple

# Sentinela: distingue "não passar este kwarg pro add_argument" de
# "passar default=None explicitamente" (ex.: --cookie-header precisa de
# default=None DE VERDADE; a maioria dos outros flags não passa `default=`
# nenhum, deixando o argparse usar o dele).
_UNSET = object()


@dataclass(frozen=True)
class ArgSpec:
    """Um `add_argument(...)`. Só os kwargs efetivamente definidos (≠ _UNSET)
    são repassados — replica o comportamento de cada chamada original."""

    name: str
    help: Any = _UNSET
    type: Any = _UNSET
    default: Any = _UNSET
    action: Any = _UNSET
    choices: Any = _UNSET
    nargs: Any = _UNSET
    const: Any = _UNSET
    metavar: Any = _UNSET

    def add_to(self, parser) -> None:
        kwargs = {}
        for attr in ("help", "type", "default", "action", "choices", "nargs", "const", "metavar"):
            value = getattr(self, attr)
            if value is not _UNSET:
                kwargs[attr] = value
        parser.add_argument(self.name, **kwargs)


@dataclass(frozen=True)
class CommandSpec:
    """Uma folha da árvore (`nassau <...> <name>`).

    `handler=None` significa "não chama set_defaults(func=...) neste nível"
    — é o truque que faz `nassau accounts list` herdar o `func` do parser PAI
    (`accounts`), exatamente como o argparse já permite hoje.
    """

    name: str
    help: str
    handler: Optional[Callable] = None
    args: Tuple[ArgSpec, ...] = ()
    common: bool = True
    defaults: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class GroupSpec:
    """Um nó com subcomandos próprios (`nassau <name> <ação>`)."""

    name: str
    help: str
    dest: str
    required: bool = True
    common: bool = False
    handler: Optional[Callable] = None
    defaults: Mapping[str, Any] = field(default_factory=dict)
    commands: Tuple[CommandSpec, ...] = ()
