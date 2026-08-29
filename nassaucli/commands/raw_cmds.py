"""Raw dispatcher: GET/POST arbitrários e envelope de screenservice OutSystems."""

import json
import sys
import uuid

from nassaucli.auth import get_client
from nassaucli.errors import CliError
from nassaucli.output import emit


def _load_data(data_arg):
    if data_arg is None:
        return None
    if data_arg == "-":
        return json.loads(sys.stdin.read())
    if data_arg.startswith("@"):
        with open(data_arg[1:], "r", encoding="utf-8") as fh:
            return json.load(fh)
    return json.loads(data_arg)


def _render(resp, table):
    ct = (resp.headers.get("content-type") or "").lower()
    if "application/json" in ct:
        try:
            emit(resp.json(), table=table)
            return
        except ValueError:
            pass
    emit({"status": resp.status_code, "url": str(resp.url), "text": resp.text}, table=table)


def cmd_raw_get(args):
    client = get_client(args.account, host=args.host)
    resp = client.get(args.path)
    _render(resp, args.table)
    return 0


def cmd_raw_post(args):
    try:
        body = _load_data(args.data)
    except (ValueError, OSError) as exc:
        raise CliError(f"--data inválido: {exc}", 2) from exc
    client = get_client(args.account, host=args.host)
    resp = client.post(args.path, json_body=body)
    _render(resp, args.table)
    return 0


def cmd_raw_screenservice(args):
    """Monta o envelope OutSystems e chama um screenservice.

    args.ref no formato `<Module>/<Block>/<Action>`. O path final vira
    `/<Module>/screenservices/<Module>/<Block>/<Action>`.
    """
    parts = [p for p in args.ref.split("/") if p]
    if len(parts) < 3:
        raise CliError("Ref deve ser <Module>/<Block>/<Action>", 2)
    module = parts[0]
    path = f"/{module}/screenservices/{'/'.join(parts)}"

    try:
        inputs = _load_data(args.input) or {}
    except (ValueError, OSError) as exc:
        raise CliError(f"--input inválido: {exc}", 2) from exc

    envelope = {
        "versionInfo": {
            "moduleVersion": args.module_version or "*",
            "apiVersion": args.api_version or "*",
        },
        "viewName": args.view or "",
        "screenData": {},
        "inputParameters": inputs,
    }
    headers = {}
    if args.csrf:
        headers["X-CSRFToken"] = args.csrf
    else:
        headers.setdefault("X-CSRFToken", str(uuid.uuid4()))

    client = get_client(args.account, host=args.host)
    resp = client.post(path, json_body=envelope, headers=headers)
    _render(resp, args.table)
    return 0
