"""Orquestração entre o PORTAL (scraping OutSystems, `disciplinas.py`) e o
Ser Connect (API do AVA, `ava.py`) — o único lugar do projeto que fala com
os dois lados. Antes vivia dentro de `AVA.trocar_disciplina`, o que fazia o
módulo da API Ser Connect depender de `disciplinas.py` (scraping do
portal) — uma inversão de camada: a API de conteúdo não deveria precisar
saber como o portal lista/seleciona disciplinas por postback.

`AVA.trocar_disciplina` (em `ava.py`) continua existindo como delegação —
é chamado como método em vários lugares (`ava_cmds.py`) — mas o corpo mora
aqui. O import de `ava.AVAError` é feito dentro da função (não no topo do
módulo) de propósito: `ava.py` precisa importar `trocar_disciplina` daqui
pra delegar, e este módulo precisa de `AVAError` de lá — um import direto
no topo seria circular; adiado para a hora da chamada, os dois módulos já
estão totalmente carregados.

`guardar_disciplina` centraliza a checagem de "a sessão do AVA trocou de
disciplina no meio de uma operação" que `ava_download.baixar_disciplina`
precisa entre downloads — mesma checagem que `trocar_disciplina` faz
antes/depois de uma troca deliberada, aqui aplicada como guarda passiva
durante uma sequência de downloads (custo zero no caminho feliz: só chama
`discipline(light=True)` quando `ava.primes` mudou desde a última guarda).
"""

from nassaucli import disciplinas as disc_mod


def trocar_disciplina(ava, nome, pausa=disc_mod.PAUSA_PADRAO):
    """Troca a disciplina "atual" do AVA para `nome`, via postback no portal.

    Confirmado por teste manual: quando a disciplina já começou, o
    postback do botão "Sala de Aula Virtual" segue o redirect inteiro e
    já deixa os cookies `ubiqua-*` prontos — por isso aqui NÃO se chama
    `prime()` de novo (isso refaria o SSO e voltaria para a disciplina
    "padrão" da sessão). Quando a disciplina ainda não começou, o
    postback não navega a lugar nenhum e nada muda.

    Levanta `AVAError` se a troca não confirmar (disciplina não iniciada,
    ou o AVA abriu outra) — nunca deixa a chamada seguir "na dúvida".
    """
    from nassaucli.ava import AVAError

    try:
        antes = ava.discipline(light=True) or {}
    except AVAError:
        antes = {}

    sel = disc_mod.selecionar(ava.portal, nome, pausa=pausa)
    if not sel["navegou_para_ava"]:
        raise AVAError(
            f"'{nome}': o portal não abriu a Sala de Aula Virtual "
            "(a disciplina provavelmente ainda não começou)."
        )

    ava._primed = True  # o postback já fez o SSO; não repetir via prime()
    depois = ava.discipline(light=True) or {}

    if disc_mod.combina(depois.get("name"), nome):
        return {"selecao": sel, "anterior": antes, "atual": depois}
    if antes.get("uuid") and depois.get("uuid") == antes.get("uuid"):
        raise AVAError(
            f"A troca para '{nome}' não surtiu efeito: o AVA continua em "
            f"'{antes.get('name')}'."
        )
    raise AVAError(
        f"Esperava '{nome}' mas o AVA abriu '{depois.get('name')}'. "
        "Abortando para não baixar conteúdo trocado."
    )


def listar_disciplinas(portal, *, max_paginas, pausa):
    """`disciplinas.listar` do portal — usado tanto por `ava disciplinas`
    quanto por `ava baixar --todas-disciplinas`; exposto aqui em vez dos
    comandos importarem `disciplinas.py` (scraping do portal) por conta
    própria, o mesmo motivo de `trocar_disciplina` morar aqui."""
    return disc_mod.listar(portal, max_paginas=max_paginas, pausa=pausa)


def decorar_atual(linhas, ava):
    """Marca em cada linha de `listar_disciplinas` se é a disciplina "atual"
    do AVA agora (usado por `ava disciplinas`); `AVAError` vira "não sei
    dizer" (`atual: False` em todo mundo), não uma falha do comando."""
    from nassaucli.ava import AVAError

    atual = {}
    try:
        atual = ava.discipline(light=True) or {}
    except AVAError:
        pass
    for linha in linhas:
        linha["atual"] = disc_mod.combina(linha["nome"], atual.get("name") or "")
        linha["iniciada"] = None  # só sabemos de fato ao tentar trocar
    return linhas


def nomes_que_combinam(linhas, padroes):
    """Nomes de `linhas` (de `listar_disciplinas`), filtrados por `padroes`
    (tolerante a acento/caixa via `textmatch`, ver `disc_mod.combina`) —
    `padroes` vazio/`None` devolve todos."""
    nomes = [linha["nome"] for linha in linhas]
    if not padroes:
        return nomes
    return [n for n in nomes if any(disc_mod.combina(n, p) for p in padroes)]


def guardar_disciplina(ava, esperado_uuid, marca):
    """Aborta se a sessão re-primou (drift) e a disciplina mudou no meio do
    download. `AVA.api_get` re-prima sozinho quando um request falha, e um
    re-prime desfaz uma troca manual de disciplina — detectamos pelo
    contador `ava.primes` (custo zero no caminho feliz: só compara com
    `marca`, sem request nenhum, a menos que tenha mudado)."""
    from nassaucli.ava import AVAError

    if ava.primes == marca:
        return marca
    atual = (ava.discipline(light=True) or {}).get("uuid")
    if esperado_uuid and atual and atual != esperado_uuid:
        raise AVAError(
            "A sessão do AVA trocou de disciplina no meio do download "
            f"(esperado {esperado_uuid}, atual {atual}). Rode de novo — o "
            "que já foi baixado é reaproveitado."
        )
    return ava.primes
