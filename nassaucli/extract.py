"""Extração de dados dos screens OutSystems (HTML) para JSON.

O portal é OutSystems Traditional Web: os dados vêm renderizados no HTML, não
como JSON. Três estratégias cobrem os screens observados:

- `tables`   → grades <table> (ex.: matriz curricular em SobreOCurso).
- `fields`   → pares <label>rótulo</label> + <input value> (ex.: MeusDados).
- `text`     → texto visível limpo (fallback p/ dashboards baseados em divs).

O parse em si vive em `nassaucli.dom` (selectolax/lexbor) — este módulo só
decide QUAL estratégia aplicar e em que forma devolver o resultado.
"""

from nassaucli import dom

# Alias público: `_clean`/`clean_text` também é usado fora deste módulo
# (ex.: `notificacoes.sino`, para limpar o texto visível de um delta OsAjax).
_clean = dom.texto_de_html
clean_text = _clean


def page_title(html: str):
    return dom.titulo(html)


def tables(html: str):
    """Retorna lista de tabelas: {headers, rows} com rows como listas de células."""
    return dom.tabelas(html)


def dict_from_row(headers, row):
    return dom.dict_from_row(headers, row)


def fields(html: str):
    """Pareia cada <label> com o valor do <input> mais próximo depois dele."""
    result = {}
    tokens = []
    root = dom.raiz(html)
    for no in root.traverse(include_text=False):
        if no.tag == "label":
            label = dom.texto(no)
            if label:
                tokens.append(("label", label))
        elif no.tag == "input":
            typ = dom.attr(no, "type", "text").lower()
            if typ in ("hidden", "submit", "button", "checkbox", "radio", "image"):
                continue
            tokens.append(("input", dom.attr(no, "value")))

    pending = None
    for kind, payload in tokens:
        if kind == "label":
            pending = payload
        elif kind == "input" and pending is not None:
            if payload.strip():
                # evita sobrescrever com duplicatas vazias
                result.setdefault(pending, payload)
            pending = None
    return result


def visible_text(html: str, limit: int = 8000):
    text = dom.texto(html)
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
