"""Extração de dados dos screens OutSystems (HTML) para JSON.

O portal é OutSystems Traditional Web: os dados vêm renderizados no HTML, não
como JSON. Três estratégias cobrem os screens observados:

- `tables`   → grades <table> (ex.: matriz curricular em SobreOCurso).
- `fields`   → pares <label>rótulo</label> + <input value> (ex.: MeusDados).
- `text`     → texto visível limpo (fallback p/ dashboards baseados em divs).
"""

import html as _html
import re

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def _clean(s: str) -> str:
    return _WS.sub(" ", _html.unescape(_TAG.sub("", s))).strip()


# Alias público: `_clean` também é usado fora deste módulo (ex.: `postback.py`,
# para limpar o texto visível de um <a> antes de casar com um rótulo).
clean_text = _clean


def page_title(html: str):
    m = re.search(r"<title>\s*(.*?)\s*</title>", html, re.S)
    return _clean(m.group(1)) if m else None


def tables(html: str):
    """Retorna lista de tabelas: {headers, rows} com rows como listas de células."""
    out = []
    for tb in re.findall(r"<table\b[^>]*>.*?</table>", html, re.S):
        rows = []
        for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", tb, re.S):
            cells = [_clean(c) for c in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", tr, re.S)]
            if any(cells):
                rows.append(cells)
        if not rows:
            continue
        headers = rows[0]
        body = [dict_from_row(headers, r) for r in rows[1:]] if len(rows) > 1 else []
        out.append({"headers": headers, "rows": body or rows})
    return out


def dict_from_row(headers, row):
    d = {}
    for i, cell in enumerate(row):
        key = headers[i] if i < len(headers) and headers[i] else f"col{i}"
        d[key] = cell
    return d


def fields(html: str):
    """Pareia cada <label> com o valor do <input> mais próximo depois dele."""
    result = {}
    # Posições dos labels e inputs, para casar por ordem de aparição.
    tokens = []
    for m in re.finditer(r"<label[^>]*>(.*?)</label>", html, re.S):
        label = _clean(m.group(1))
        if label:
            tokens.append(("label", m.start(), label))
    for m in re.finditer(r"<input\b[^>]*>", html):
        tag = m.group(0)
        typ = re.search(r'type=[\'"]([^\'"]*)', tag)
        typ = typ.group(1).lower() if typ else "text"
        if typ in ("hidden", "submit", "button", "checkbox", "radio", "image"):
            continue
        val = re.search(r'value=[\'"]([^\'"]*)', tag)
        tokens.append(("input", m.start(), _html.unescape(val.group(1)) if val else ""))
    tokens.sort(key=lambda t: t[1])

    pending = None
    for kind, _pos, payload in tokens:
        if kind == "label":
            pending = payload
        elif kind == "input" and pending is not None:
            if payload.strip():
                # evita sobrescrever com duplicatas vazias
                result.setdefault(pending, payload)
            pending = None
    return result


def visible_text(html: str, limit: int = 8000):
    body = re.sub(r"<script\b.*?</script>", " ", html, flags=re.S | re.I)
    body = re.sub(r"<style\b.*?</style>", " ", body, flags=re.S | re.I)
    text = _clean(body)
    if len(text) > limit:
        text = text[:limit] + " …[truncado]"
    return text


def extract(html: str, strategy: str = "auto"):
    """Extrai conforme a estratégia; 'auto' escolhe a melhor disponível."""
    title = page_title(html)
    if strategy in ("tables", "auto"):
        tb = tables(html)
        if strategy == "tables" or (strategy == "auto" and tb):
            return {"title": title, "tables": tb}
    if strategy in ("fields", "auto"):
        fl = fields(html)
        if strategy == "fields" or (strategy == "auto" and fl):
            return {"title": title, "fields": fl}
    return {"title": title, "text": visible_text(html)}
