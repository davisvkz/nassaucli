"""Política de mapeamento exceção -> exit code, centralizada e revisável.

O mecanismo é uma tupla ORDENADA de regras explorando a hierarquia de
exceções (primeiro `isinstance` vence) — nunca um dict, que resolveria
`AuthExpiredError` vs `TransportError` por ordem de hash em vez de
especificidade. As inconsistências do contrato congelado
(`AuthExpiredError`→3 no grupo `ava` mas →4 nos demais; `MenuError`→4 em
`menu listar` mas →5 em `menu abrir`) são dados DECLARADOS aqui — não
acidentes a "corrigir" durante a migração.

Erros puramente de validação (sem uma exceção de domínio natural para
pendurar uma Rule — ex.: "--unidade não faz sentido com --todas-disciplinas")
continuam sendo levantados inline nos handlers como `CliError`, capturado à
parte em `main()` antes mesmo de consultar a policy do comando.
"""

from dataclasses import dataclass
from typing import Tuple, Type

from nassaucli.auth import NoSessionError
from nassaucli.ava import AVAError
from nassaucli.browser_cookies import CookieExtractionError
from nassaucli.disciplinas import DisciplinaError
from nassaucli.documentos import DocumentoError, DocumentoNaoEncontrado
from nassaucli.menu import AcaoNaoConfirmada, MenuError
from nassaucli.screenparams import ParamError
from nassaucli.transport import AuthExpiredError, TransportError


class CliError(Exception):
    """Erro de validação/uso levantado por um handler — carrega seu próprio
    exit code, sem precisar de uma `Rule` na `ErrorPolicy` do comando."""

    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code


class UnidadeNaoEncontrada(AVAError):
    """Preserva o exit code 5 de `ava baixar --unidade <inexistente>`."""


@dataclass(frozen=True)
class Rule:
    exc: Type[BaseException]
    code: int
    template: str = "{exc}"

    def matches(self, exc: BaseException) -> bool:
        return isinstance(exc, self.exc)

    def message(self, exc: BaseException) -> str:
        return self.template.format(exc=exc)


@dataclass(frozen=True)
class ErrorPolicy:
    rules: Tuple[Rule, ...] = ()

    def match(self, exc: BaseException):
        for rule in self.rules:
            if rule.matches(exc):
                return rule
        return None

    def with_(self, *rules: Rule) -> "ErrorPolicy":
        return ErrorPolicy(tuple(rules) + self.rules)


# --- políticas nomeadas, uma por família de comando ---

GENERIC = ErrorPolicy(())

NO_SESSION = Rule(NoSessionError, 3)

# AuthExpiredError ⊂ TransportError -> a regra genérica (4) cobre as duas
# quando não há uma regra mais específica antes dela na tupla.
PORTAL = ErrorPolicy((NO_SESSION, Rule(TransportError, 4)))

SCREEN = PORTAL.with_(Rule(ParamError, 5))
NOTAS = PORTAL.with_(Rule(DisciplinaError, 4))
DOC_LIST = PORTAL.with_(Rule(DocumentoError, 4))
# DocumentoNaoEncontrado ⊂ DocumentoError -> precisa vir ANTES na tupla.
DOC_GET = PORTAL.with_(Rule(DocumentoNaoEncontrado, 5), Rule(DocumentoError, 4))
MENU_LISTAR = PORTAL.with_(Rule(MenuError, 4))
# AcaoNaoConfirmada ⊂ MenuError -> idem, ordem importa.
MENU_ABRIR = PORTAL.with_(Rule(AcaoNaoConfirmada, 2), Rule(MenuError, 5))
RAW = PORTAL

# Divergência DELIBERADA: no grupo `ava`, AuthExpiredError é 3, não 4 — a
# regra específica precisa vir ANTES de qualquer regra genérica de
# TransportError (aqui não há nenhuma: AVAError e DisciplinaError são
# hierarquias independentes).
AVA = ErrorPolicy((
    NO_SESSION,
    Rule(AuthExpiredError, 3),
    Rule(AVAError, 4),
    Rule(DisciplinaError, 4),
    Rule(TransportError, 4),
))
AVA_DOWNLOAD = AVA.with_(Rule(UnidadeNaoEncontrada, 5))

LOGIN = ErrorPolicy((
    Rule(CookieExtractionError, 2),
    Rule(TransportError, 2, "Falha ao validar a sessão: {exc}"),
))
WHOAMI = ErrorPolicy((Rule(TransportError, 3, "Sessão inválida: {exc}"),))
