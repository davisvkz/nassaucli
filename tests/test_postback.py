from nassaucli import postback


def test_targets_finds_all_declaracoes(relatorios_html):
    ts = postback.targets(relatorios_html)
    textos = {t["texto"] for t in ts}
    assert "Histórico Acadêmico" in textos
    assert "Gerar Declaração de Vínculo" in textos
    assert "Gerar Declaração Responsável Financeiro" in textos
    # nenhum item DEPRECATED por padrão
    assert not any(t["deprecated"] for t in ts)


def test_encontrar_prioriza_match_exato_sobre_substring(relatorios_html):
    """"Vínculo" é substring de "Vínculo EAD" e "Vínculo EAD com polo" — sem
    prioridade a match exato, pedir o primeiro dispararia o errado."""
    exato = postback.encontrar(relatorios_html, "Gerar Declaração de Vínculo")
    assert len(exato) == 1
    assert exato[0]["texto"] == "Gerar Declaração de Vínculo"

    ead = postback.encontrar(relatorios_html, "Gerar Declaração de Vínculo EAD")
    assert len(ead) == 1
    assert ead[0]["texto"] == "Gerar Declaração de Vínculo EAD"
    assert ead[0]["target"] != exato[0]["target"]


def test_encontrar_tolera_acento_e_caixa(relatorios_html):
    candidatos = postback.encontrar(relatorios_html, "historico academico")
    assert candidatos
    assert candidatos[0]["texto"] == "Histórico Acadêmico"


def test_form_state_le_osvstate(relatorios_html):
    state = postback.form_state(relatorios_html)
    assert "__OSVSTATE" in state and state["__OSVSTATE"]


def test_targets_sem_alvo_e_ignorado(relatorios_html):
    # todo target tem "target" não-vazio; nenhum <a> sem mecanismo reconhecido
    # deveria aparecer na lista.
    for t in postback.targets(relatorios_html):
        assert t["target"]
