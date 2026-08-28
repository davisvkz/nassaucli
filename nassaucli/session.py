"""Armazenamento de sessões (cookies) em ~/.config/nassaucli/."""

import json
import os
import time
from typing import Dict, List, Optional

from nassaucli.constants import config_dir

ACCOUNTS_FILE = "accounts.json"


def _accounts_path() -> str:
    return os.path.join(config_dir(), ACCOUNTS_FILE)


def _session_path(account: str) -> str:
    safe = "".join(c for c in account if c.isalnum() or c in ("-", "_", ".")) or "default"
    return os.path.join(config_dir(), f"session-{safe}.json")


def _ensure_dir() -> None:
    d = config_dir()
    os.makedirs(d, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass


def _load_accounts() -> Dict:
    try:
        with open(_accounts_path(), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {"active": None, "accounts": []}


def _save_accounts(data: Dict) -> None:
    _ensure_dir()
    path = _accounts_path()
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def list_accounts() -> Dict:
    return _load_accounts()


def active_account() -> Optional[str]:
    env = os.environ.get("NASSAUCLI_ACCOUNT")
    if env:
        return env
    return _load_accounts().get("active")


def set_active(account: str) -> None:
    data = _load_accounts()
    if account not in data.get("accounts", []):
        raise KeyError(account)
    data["active"] = account
    _save_accounts(data)


def save_session(account: str, cookies: List[Dict], meta: Optional[Dict] = None) -> None:
    """Persiste os cookies de uma conta e a marca como ativa.

    cookies: lista de dicts {name, value, domain, path}.
    """
    _ensure_dir()
    payload = {
        "account": account,
        "saved_at": int(time.time()),
        "cookies": cookies,
        "meta": meta or {},
    }
    path = _session_path(account)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass

    data = _load_accounts()
    accts = data.setdefault("accounts", [])
    if account not in accts:
        accts.append(account)
    data["active"] = account
    _save_accounts(data)


def update_cookies(account: str, cookies: List[Dict]) -> None:
    """Atualiza só os cookies de uma sessão existente (ex.: após renovar via SSO)."""
    if not account or not cookies:
        return
    path = _session_path(account)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
    except (OSError, ValueError):
        return
    payload["cookies"] = cookies
    payload["refreshed_at"] = int(time.time())
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def load_session(account: Optional[str] = None) -> Optional[Dict]:
    """Carrega a sessão da conta indicada (ou da ativa). None se não existir."""
    # Override direto por env: header Cookie cru.
    raw = os.environ.get("NASSAUCLI_COOKIE")
    if raw and not account:
        cookies = parse_cookie_header(raw)
        return {"account": "env", "cookies": cookies, "meta": {"source": "env"}}

    account = account or active_account()
    if not account:
        return None
    try:
        with open(_session_path(account), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def delete_session(account: str) -> bool:
    removed = False
    try:
        os.remove(_session_path(account))
        removed = True
    except OSError:
        pass
    data = _load_accounts()
    if account in data.get("accounts", []):
        data["accounts"].remove(account)
        if data.get("active") == account:
            data["active"] = data["accounts"][0] if data["accounts"] else None
        _save_accounts(data)
        removed = True
    return removed


def parse_cookie_header(header: str) -> List[Dict]:
    """Converte um header `Cookie: a=b; c=d` (ou só `a=b; c=d`) em lista de cookies."""
    header = header.strip()
    if header.lower().startswith("cookie:"):
        header = header.split(":", 1)[1]
    cookies = []
    for part in header.split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        name, value = part.split("=", 1)
        cookies.append(
            {
                "name": name.strip(),
                "value": value.strip(),
                "domain": ".uninassau.edu.br",
                "path": "/",
            }
        )
    return cookies
