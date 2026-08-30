"""Contadores de material/recado por turma (`serapi.azurewebsites.net`) —
host REST achado numa varredura de rede com um Chrome real (playwright), fora
de qualquer coisa já mapeada do projeto (não é `aluno.uninassau.edu.br` nem
`serconnect.sereducacional.com`).

`MeuCursoHome.aspx` embute, num `<script>` inline por render, o trio inteiro
necessário para a chamada — a CLI só precisa RASPAR o que o próprio portal já
montou, nunca construir nada à mão:

```
var url = 'https://serapi.azurewebsites.net/api/Turmas/QuantidadeMateriais';
var method = 'POST';
...
xhr.setRequestHeader('X-BIGBRAIN','<token>');   -- muda a cada render
...
var body = '{"hash": "MS4zMS4xNDUwODEz,MS4zMS4xNDY4MzM4,..."}';  -- base64 dos
                                                    -- ids de turma ("1.31.…")
```

Verificado ao vivo: o token X-BIGBRAIN muda a cada GET de `MeuCursoHome.aspx`
(não é uma chave fixa da conta), e o bloco `<script>` inteiro SOME de alguns
renders (medido em rodadas separadas: 10/10, 6/6, mas também 0/3) — por isso
`contadores()` tenta `tentativas` GETs antes de desistir, em vez de falhar seco
na primeira ausência. A chamada em si não usa os cookies do portal (a página
usa `XMLHttpRequest` sem `withCredentials`, só o header `X-BIGBRAIN` como
auth) — por isso aqui é uma sessão anônima (`curl_session.create()`), não
`portal.client`.

Nesta conta os 7 contadores vêm sempre zerados (nenhum recado/material/Sway/
Forms novo) — zero é um resultado válido, não erro.
"""

import json
import re

import tenacity

from nassaucli import dom
from nassaucli.constants import HOST_ALUNO
from nassaucli.infra.http import curl_session

MEU_CURSO_PATH = "/Aluno/MeuCursoHome.aspx"

# Todas de JS: rodam sobre o corpo do <script> já extraído pelo DOM.
_BLOCO = re.compile(r"createCORSRequest\s*=.*?xhr\.send\(body\);", re.S)
_URL = re.compile(r"var\s+url\s*=\s*'([^']+)'")
_TOKEN = re.compile(r"X-BIGBRAIN'\s*,\s*'([^']+)'")
_BODY = re.compile(r"var\s+body\s*=\s*'({.*?})'")

_CAMPOS = {
    "Identificador": "turma",
    "TotalRecado": "recados",
    "TotalMaterial": "materiais",
    "TotalSway": "sway",
    "TotalForms": "forms",
}


class SerapiError(RuntimeError):
    pass


class _BlocoAusente(Exception):
    """Sinaliza pro `tenacity.Retrying` de `contadores` que o bloco não
    apareceu nesta tentativa — nunca escapa de `contadores` (vira
    `SerapiError`)."""


def _raspar_bloco(html):
    corpo = dom.script_com(html, "createCORSRequest")
    if corpo is None:
        return None
    m = _BLOCO.search(corpo)
    if not m:
        return None
    bloco = m.group(0)
    url = _URL.search(bloco)
    token = _TOKEN.search(bloco)
    body = _BODY.search(bloco)
    if not (url and token and body):
        return None
    return {"url": url.group(1), "token": token.group(1), "body": body.group(1)}


def contadores(portal, tentativas=3, wait=None):
    """Contadores de recado/material/Sway/Forms por turma, raspando o bloco
    embutido em `MeuCursoHome.aspx` (ver docstring do módulo). Espera
    exponencial com jitter entre tentativas (`tenacity`) — antes eram 3 GETs
    sem sleep nenhum, martelando o portal. `wait` é injetável (ex.:
    `tenacity.wait_none()`) para os testes não dormirem de verdade."""
    dados = {}

    def _tentar():
        html = portal.get(MEU_CURSO_PATH, host=HOST_ALUNO, timeout=90).text
        achado = _raspar_bloco(html)
        if not achado:
            raise _BlocoAusente()
        dados["valor"] = achado

    padrao = tenacity.wait_exponential_jitter(initial=0.5, max=4)
    try:
        for tentativa in tenacity.Retrying(
            stop=tenacity.stop_after_attempt(max(1, tentativas)),
            wait=wait if wait is not None else padrao,
            retry=tenacity.retry_if_exception_type(_BlocoAusente),
            reraise=True,
        ):
            with tentativa:
                _tentar()
    except _BlocoAusente:
        raise SerapiError(
            f"O bloco do serapi não apareceu em {tentativas} tentativa(s) de "
            f"{MEU_CURSO_PATH} (ele some de alguns renders — ver docstring do módulo)."
        ) from None
    dados = dados["valor"]

    s = curl_session.create()
    try:
        resp = s.post(
            dados["url"],
            headers={"X-BIGBRAIN": dados["token"], "Content-Type": "application/json"},
            data=dados["body"].encode("utf-8"),
            timeout=45,
        )
    except Exception as exc:  # curl_cffi levanta exceções nativas variadas
        raise SerapiError(f"Falha ao chamar {dados['url']}: {exc}") from exc

    if resp.status_code != 200:
        raise SerapiError(f"{dados['url']} devolveu HTTP {resp.status_code}.")
    try:
        itens = resp.json()
    except (ValueError, json.JSONDecodeError) as exc:
        raise SerapiError(f"Resposta do serapi não é JSON: {resp.text[:200]!r}") from exc

    return [{_CAMPOS.get(k, k.lower()): v for k, v in item.items()} for item in itens]
