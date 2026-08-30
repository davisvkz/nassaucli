"""Vocabulário comum de "tela do portal OutSystems" — o meio-termo entre
`dom.py` (genérico, não sabe de host/timeout) e os módulos de domínio
(`documentos`, `estagios`, `notificacoes`, `pagamentos`), que repetiam os
mesmos cinco parágrafos: buscar HTML com um timeout generoso, achar uma
tabela pelo sufixo do id OutSystems levantando um erro de domínio se sumir,
derrubar a linha-placeholder de "lista vazia", e cruzar um catálogo
slug→rótulo com o que a página realmente tem agora.

Cada função aceita o `erro` (a exceção do módulo chamador) como parâmetro —
este módulo não conhece `DocumentoError`/`EstagioError`/etc., só sabe que
recebe algo chamável com uma mensagem.
"""

from nassaucli import dom, postback
from nassaucli.constants import HOST_ALUNO

TIMEOUT_TELA = 90


def html(portal, path, *, host=HOST_ALUNO, params=None, timeout=TIMEOUT_TELA):
    """GET de `path` com o timeout generoso que toda tela do portal precisa."""
    return portal.get(path, host=host, params=params, timeout=timeout).text


def html_ou(portal, atual, path, **kw):
    """`atual` se já veio pronto (chamador reaproveitando um HTML já lido);
    senão busca. Substitui o prólogo `if html is None: html = ...` repetido
    em `documentos`/`estagios`/`notificacoes`."""
    return atual if atual is not None else html(portal, path, **kw)


def tabela(fonte, sufixo, *, erro, nome, contexto):
    """`<table id$=sufixo>` de `fonte`; levanta `erro(mensagem)` citando
    `nome`/`contexto` se a tela mudou e a tabela sumiu."""
    no = dom.por_sufixo_de_id(fonte, sufixo, tag="table")
    if no is None:
        raise erro(f"Tabela {nome} não encontrada em {contexto} (a tela pode ter mudado).")
    return no


def linhas_uteis(tabela_no, placeholder):
    """`dom.tabela_como_dict(tabela_no)["rows"]` derrubando a linha única que
    só contém o texto `placeholder` — lista vazia real (ex.: "Nenhum processo
    encontrado..."), não uma linha de dado."""
    out = []
    for linha in dom.tabela_como_dict(tabela_no)["rows"]:
        valores = [v for v in linha.values() if v]
        if len(valores) == 1 and placeholder in valores[0]:
            continue
        out.append(linha)
    return out


def cruzar_catalogo(catalogo, rotulos_vivos):
    """`{slug: rótulo}` cruzado com o conjunto de rótulos que a página tem
    AGORA — `disponivel: False` sinaliza drift (o rótulo sumiu)."""
    return [
        {"slug": slug, "rotulo": rotulo, "disponivel": rotulo in rotulos_vivos}
        for slug, rotulo in catalogo.items()
    ]


def rotulos_vivos_de(fonte):
    """Conjunto de rótulos clicáveis por postback em `fonte` — a fonte mais
    comum de `rotulos_vivos` para `cruzar_catalogo`."""
    return {t["texto"] for t in postback.targets(fonte)}
