"""`CliError`/`UnidadeNaoEncontrada`: exceções que `nassaucli/commands/*.py`
precisa levantar diretamente. `ConfirmacaoNecessaria`/`exigir_confirmacao`: o
portão comum das ações mutantes do projeto.

Ficam no nível superior do pacote, não em `nassaucli/cli/errors.py`, pelo
mesmo motivo de `nassaucli/render.py`: um handler de `nassaucli/commands/*.py`
importando de `nassaucli.cli.errors` disparia a inicialização do pacote
`nassaucli.cli` (que importa `nassaucli.commands.*` de volta, ainda
incompleto) — um import circular real. `nassaucli.cli.errors` reexporta as
classes usadas em `ErrorPolicy`.
"""

from nassaucli.ava import AVAError


class CliError(Exception):
    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code


class UnidadeNaoEncontrada(AVAError):
    """Preserva o exit code 5 de `ava baixar --unidade <inexistente>`."""


class ConfirmacaoNecessaria(RuntimeError):
    """Mixin de "esta ação muda algo de verdade, exige --confirmar" — sem
    exit code próprio (cada família de comando mapeia pro seu, via a
    hierarquia concreta que herda dela: `menu.AcaoNaoConfirmada`,
    `pagamentos.AcaoNaoConfirmada`). Antes desta classe, as duas eram
    definições `class AcaoNaoConfirmada(<ModuleError>): pass` idênticas e
    sem relação uma com a outra — a intenção comum não tinha nome."""


def exigir_confirmacao(confirmar: bool, excecao, mensagem: str) -> None:
    """Levanta `excecao(mensagem)` se `not confirmar` — o corpo de
    `if mutante and not confirmar: raise ...`/`if not confirmar: raise ...`
    repetido em `menu.abrir`/`pagamentos.pix`."""
    if not confirmar:
        raise excecao(mensagem)
