"""Extração de cookies do navegador (Chromium e derivados) no Linux.

Usa `rookiepy` como backend principal (lida com a descriptografia AES-GCM
v10/v11 e a keyring do desktop). O `rookiepy` retorna cookies já
descriptografados como uma lista de dicts.
"""

from typing import Dict, List, Optional

from nassaucli.constants import COOKIE_DOMAINS


class CookieExtractionError(RuntimeError):
    pass


def _domain_matches(cookie_domain: str) -> bool:
    cd = (cookie_domain or "").lstrip(".").lower()
    for want in COOKIE_DOMAINS:
        w = want.lstrip(".").lower()
        if cd == w or cd.endswith("." + w) or w.endswith("." + cd):
            return True
    return False


def _rookie_loader(browser: str):
    try:
        import rookiepy  # noqa: WPS433
    except ImportError as exc:  # pragma: no cover
        raise CookieExtractionError(
            "rookiepy não instalado. Reinstale a CLI com `uv tool install --editable .`"
        ) from exc

    loaders = {
        "chromium": getattr(rookiepy, "chromium", None),
        "chrome": getattr(rookiepy, "chrome", None),
        "brave": getattr(rookiepy, "brave", None),
        "edge": getattr(rookiepy, "edge", None),
    }
    loader = loaders.get(browser)
    if loader is None:
        raise CookieExtractionError(f"Navegador não suportado pelo rookiepy: {browser}")
    return loader


def extract(browser: str = "chromium", domains: Optional[List[str]] = None) -> List[Dict]:
    """Retorna cookies (dicts name/value/domain/path) dos domínios do portal.

    Levanta CookieExtractionError com mensagem acionável em caso de falha
    (keyring travada, perfil inexistente, etc.).
    """
    loader = _rookie_loader(browser)
    try:
        # rookiepy aceita uma lista de domínios para filtrar no lado nativo;
        # passamos None e filtramos aqui para casar subdomínios com segurança.
        raw = loader(None)
    except Exception as exc:  # rookiepy levanta exceções nativas variadas
        raise CookieExtractionError(
            f"Falha ao ler cookies do {browser}: {exc}. "
            "Se a keyring do desktop estiver bloqueada, desbloqueie-a ou use "
            "`nassau login-cookie --cookie-header -` colando o header do DevTools."
        ) from exc

    cookies: List[Dict] = []
    for c in raw:
        # rookiepy retorna dict-like com chaves 'name','value','domain','path'.
        domain = c.get("domain", "") if isinstance(c, dict) else getattr(c, "domain", "")
        if not _domain_matches(domain):
            continue
        cookies.append(
            {
                "name": c.get("name") if isinstance(c, dict) else getattr(c, "name", ""),
                "value": c.get("value") if isinstance(c, dict) else getattr(c, "value", ""),
                "domain": domain,
                "path": (c.get("path") if isinstance(c, dict) else getattr(c, "path", "/")) or "/",
            }
        )

    if not cookies:
        raise CookieExtractionError(
            f"Nenhum cookie do portal encontrado no {browser}. "
            "Faça login em https://aluno.uninassau.edu.br/ nesse navegador e tente de novo."
        )
    return cookies
