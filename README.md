# nassau — CLI do Portal do Aluno UNINASSAU

CLI para acessar o Portal do Aluno (`https://aluno.uninassau.edu.br/`) reusando
a sessão já logada no seu navegador. Saída **JSON por padrão** (pipeável a `jq`);
use `--table` para leitura humana.

## Por que reusar cookies

O portal é uma app **OutSystems** atrás de **Akamai** (bloqueia `curl` puro com
403) e o login é **federado SAML → Microsoft ADFS**. Em vez de automatizar esse
fluxo, a CLI reaproveita os cookies de uma sessão que você já abriu no
navegador. Todo request é feito com impersonação TLS/HTTP2 do Chrome (via
`curl_cffi`), necessária para passar pelo Akamai.

## Instalação

```bash
uv tool install --python 3.12 --editable .
```

> `--python 3.12` é necessário porque o `rookiepy` (extração de cookies) só
> publica wheels até cp312.

## Uso

```bash
# 1) faça login em https://aluno.uninassau.edu.br/ no seu Chromium
# 2) importe a sessão:
nassau login-cookie --browser chromium

# 3) confirme:
nassau whoami

# alternativa manual (cole o header Cookie do DevTools):
nassau login-cookie --cookie-header -   # depois cole e Ctrl-D
```

Multi-conta: `nassau accounts list`, `nassau accounts use <nome>`,
flag global `--account`, ou `NASSAUCLI_COOKIE="a=b; c=d"` no ambiente.

### Comandos de área

`perfil`, `notas`, `frequencia`, `disciplinas`, `financeiro`, `horario`,
`documentos`, `historico`. Cada um chama o screenservice OutSystems
correspondente. Os que ainda não foram mapeados na descoberta explicam como
acessá-los via `raw`.

### Raw (sempre disponível)

```bash
nassau raw get /IdPRouter/SelectCourse.aspx
nassau raw get /alguma/pagina --host aluno.sereduc.com
nassau raw post /caminho --data '{"x":1}'
nassau raw screenservice PortalAcademico/Bloco/GetNotas --input '{"periodo":"2025.1"}'
```

## Notas

- API interna não documentada (screenservices OutSystems) — pode mudar sem
  aviso. Use com parcimônia, sem loops de scraping agressivo.
- A descriptografia de cookies no Linux depende da keyring do desktop; se ela
  estiver bloqueada, use `--cookie-header -`.
- Sessão expira → a CLI detecta e pede novo `login-cookie`.
