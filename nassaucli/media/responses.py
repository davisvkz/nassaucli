"""Helpers de resposta HTTP: "isto é um arquivo?", nome de arquivo a partir
do Content-Disposition/Content-Type, redirect client-side, e sanitização de
nome de arquivo — usados tanto por downloads de vídeo/arquivo quanto pelos
postbacks de documentos/menu (que salvam o corpo já em memória)."""

import re
from urllib.parse import unquote

from nassaucli import dom

_FILENAME_STAR = re.compile(r"filename\*\s*=\s*[^']*''([^;]+)", re.I)
_FILENAME = re.compile(r'filename\s*=\s*"?([^";]+)"?', re.I)
_CT_EXT = {
    "application/pdf": ".pdf",
    "application/msword": ".doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
}

# Regex de JS — window.open/location.href não são DOM.
_JS_REDIRECT = (
    re.compile(r"window\.open\(\s*['\"]([^'\"]+)['\"]"),
    re.compile(r"location\.href\s*=\s*['\"]([^'\"]+)['\"]"),
)


def is_download(resp):
    """True quando a resposta é um arquivo, não uma página de navegação."""
    ct = (resp.headers.get("content-type") or "").lower()
    if "text/html" not in ct and ct:
        return True
    cd = (resp.headers.get("content-disposition") or "").lower()
    if "attachment" in cd:
        return True
    return resp.content[:5] == b"%PDF-"


def nome_do_response(resp, fallback="documento"):
    """Nome de arquivo a partir de Content-Disposition (RFC 5987), com
    fallback pro Content-Type e por fim pro `fallback` dado."""
    cd = resp.headers.get("content-disposition") or ""
    m = _FILENAME_STAR.search(cd)
    if m:
        return safe_name(unquote(m.group(1)))
    m = _FILENAME.search(cd)
    if m:
        return safe_name(m.group(1))
    ct = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
    ext = _CT_EXT.get(ct, "")
    return safe_name(fallback) + ext


def url_de_redirect_js(html):
    """URL de um redirect client-side (window.open/location.href/meta refresh),
    para quando um postback devolve HTML que só aponta para o arquivo real."""
    for pat in _JS_REDIRECT:
        m = pat.search(html)
        if m:
            return m.group(1)
    meta = next(
        (m for m in dom.todos(html, "meta[http-equiv]")
         if dom.attr(m, "http-equiv").lower() == "refresh"),
        None,
    )
    if meta is not None:
        _antes, _sep, url = dom.attr(meta, "content").partition("url=")
        if url:
            return url.strip()
    return None


def safe_name(name, fallback="arquivo"):
    name = (name or fallback).strip()
    name = re.sub(r"[^\w\s.\-áéíóúâêôãõàçÁÉÍÓÚÂÊÔÃÕÀÇ]", "_", name, flags=re.UNICODE)
    name = re.sub(r"\s+", " ", name).strip()
    return name[:150] or fallback
