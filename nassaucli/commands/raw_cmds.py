"""Raw dispatcher: GET/POST arbitrários e envelope de screenservice OutSystems."""

import json
import sys
import uuid
from typing import Optional

import typer

from nassaucli.cli import errors as policies
from nassaucli.cli.params import Account, Table
from nassaucli.cli.runtime import NassauCommand, OrderedGroup, policy
from nassaucli.constants import DEFAULT_HOST, HOST_SEREDUC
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


def register(app: typer.Typer) -> None:
    raw = typer.Typer(
        cls=OrderedGroup, add_completion=False, pretty_exceptions_enable=False,
        help="Acesso bruto a qualquer endpoint.",
    )
    app.add_typer(raw, name="raw")

    @raw.command("get", cls=NassauCommand, help="GET em um path.")
    @policy(policies.RAW)
    def get(
        ctx: typer.Context,
        path: str = typer.Argument(),
        host: str = typer.Option(
            DEFAULT_HOST, "--host", help=f"Host (padrão: {DEFAULT_HOST}; ex.: {HOST_SEREDUC}).",
        ),
        account: Account = None,
        table: Table = False,
    ) -> int:
        portal = ctx.obj.portal(host=host)
        resp = portal.get(path)
        _render(resp, table)
        return 0

    @raw.command("post", cls=NassauCommand, help="POST JSON em um path.")
    @policy(policies.RAW)
    def post(
        ctx: typer.Context,
        path: str = typer.Argument(),
        host: str = typer.Option(DEFAULT_HOST, "--host", help=f"Host (padrão: {DEFAULT_HOST})."),
        data: Optional[str] = typer.Option(
            None, "--data", help="Corpo JSON: string, @arquivo.json, ou '-' (stdin).",
        ),
        account: Account = None,
        table: Table = False,
    ) -> int:
        try:
            body = _load_data(data)
        except (ValueError, OSError) as exc:
            raise CliError(f"--data inválido: {exc}", 2) from exc
        portal = ctx.obj.portal(host=host)
        resp = portal.post(path, json_body=body)
        _render(resp, table)
        return 0

    @raw.command("screenservice", cls=NassauCommand, help="Chama um screenservice OutSystems.")
    @policy(policies.RAW)
    def screenservice(
        ctx: typer.Context,
        ref: str = typer.Argument(help="<Module>/<Block>/<Action>"),
        host: str = typer.Option(HOST_SEREDUC, "--host", help=f"Host (padrão: {HOST_SEREDUC})."),
        input: Optional[str] = typer.Option(
            None, "--input", help="inputParameters JSON: string, @arquivo, ou '-'.",
        ),
        view: Optional[str] = typer.Option(
            None, "--view", help="viewName (ex.: MainFlow.Tela).",
        ),
        module_version: Optional[str] = typer.Option(
            None, "--module-version", help="versionInfo.moduleVersion.",
        ),
        api_version: Optional[str] = typer.Option(
            None, "--api-version", help="versionInfo.apiVersion.",
        ),
        csrf: Optional[str] = typer.Option(
            None, "--csrf", help="X-CSRFToken, se exigido.",
        ),
        account: Account = None,
        table: Table = False,
    ) -> int:
        parts = [p for p in ref.split("/") if p]
        if len(parts) < 3:
            raise CliError("Ref deve ser <Module>/<Block>/<Action>", 2)
        module = parts[0]
        path = f"/{module}/screenservices/{'/'.join(parts)}"

        try:
            inputs = _load_data(input) or {}
        except (ValueError, OSError) as exc:
            raise CliError(f"--input inválido: {exc}", 2) from exc

        envelope = {
            "versionInfo": {
                "moduleVersion": module_version or "*",
                "apiVersion": api_version or "*",
            },
            "viewName": view or "",
            "screenData": {},
            "inputParameters": inputs,
        }
        headers = {}
        if csrf:
            headers["X-CSRFToken"] = csrf
        else:
            headers.setdefault("X-CSRFToken", str(uuid.uuid4()))

        portal = ctx.obj.portal(host=host)
        resp = portal.post(path, json_body=envelope, headers=headers)
        _render(resp, table)
        return 0
