"""Casamento tolerante de nomes/rótulos entre telas do portal.

Extraído de `disciplinas.py` (onde nasceu para casar nomes de disciplina entre
o portal e o AVA) porque o mesmo problema aparece em `postback.py`: resolver o
alvo de um postback pelo TEXTO do link, tolerando acento/caixa/ruído.
"""

import re
import unicodedata

_PARENTESES = re.compile(r"\([^)]*\)")


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^0-9a-zA-Z]+", " ", s).strip().casefold()
    return re.sub(r"\s+", " ", s)


def _bate(na, nb):
    return bool(na and nb and (na == nb or na in nb or nb in na))


def combina(a, b):
    """Casa dois rótulos tolerando caixa/acento/ruído.

    Disciplinas interdisciplinares/compartilhadas entre cursos (ex.:
    "Atividades Práticas...") aparecem no portal com o nome do CURSO do
    aluno entre parênteses, mas no AVA com o nome do MÓDULO/curso da turma
    real — o sufixo difere mesmo sendo a mesma disciplina. Por isso, se a
    comparação direta falhar, tenta de novo ignorando o que está entre
    parênteses dos dois lados.
    """
    if _bate(norm(a), norm(b)):
        return True
    return _bate(norm(_PARENTESES.sub(" ", str(a or ""))),
                 norm(_PARENTESES.sub(" ", str(b or ""))))
