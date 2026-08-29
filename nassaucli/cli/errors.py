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

from nassaucli.ava import AVAError
from nassaucli.disciplinas import DisciplinaError
from nassaucli.documentos import DocumentoError, DocumentoNaoEncontrado
from nassaucli.errors import CliError, UnidadeNaoEncontrada
from nassaucli.estagios import EstagioError, MaterialNaoEncontrado
from nassaucli.infra.cookies.browser import CookieExtractionError
from nassaucli.infra.http.client import AuthExpiredError, TransportError
from nassaucli.infra.http.portal import NoSessionError
from nassaucli.menu import AcaoNaoConfirmada, MenuError
from nassaucli.notificacoes import NotificacaoError
from nassaucli.pagamentos import AcaoNaoConfirmada as PagamentosAcaoNaoConfirmada
from nassaucli.pagamentos import PagamentosError
from nassaucli.screenparams import ParamError
from nassaucli.serapi import SerapiError

__all__ = [
    "CliError", "UnidadeNaoEncontrada", "Rule", "ErrorPolicy",
    "GENERIC", "NO_SESSION", "PORTAL", "SCREEN", "NOTAS", "DOC_LIST", "DOC_GET",
    "MENU_LISTAR", "MENU_ABRIR", "RAW", "AVA", "AVA_DOWNLOAD", "LOGIN", "WHOAMI",
    "PAGAMENTOS_PIX", "ESTAGIOS", "NOTIFICACOES", "SERAPI",
]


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
# PagamentosAcaoNaoConfirmada ⊂ PagamentosError -> precisa vir ANTES na tupla.
PAGAMENTOS_PIX = PORTAL.with_(Rule(PagamentosAcaoNaoConfirmada, 2), Rule(PagamentosError, 5))
# MaterialNaoEncontrado ⊂ EstagioError -> precisa vir ANTES na tupla.
ESTAGIOS = PORTAL.with_(Rule(MaterialNaoEncontrado, 5), Rule(EstagioError, 4))
NOTIFICACOES = PORTAL.with_(Rule(NotificacaoError, 4))
SERAPI = PORTAL.with_(Rule(SerapiError, 4))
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
