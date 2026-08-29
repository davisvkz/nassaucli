from nassaucli import textmatch


def test_norm_strips_accents_punctuation_and_casefolds():
    assert textmatch.norm("Ação  Ç-1") == "acao c 1"


def test_norm_on_none_and_non_str():
    assert textmatch.norm(None) == ""
    assert textmatch.norm(123) == "123"


def test_combina_is_substring_symmetric():
    assert textmatch.combina("Banco de Dados", "banco")
    assert textmatch.combina("banco", "Banco de Dados")


def test_combina_empty_is_false():
    assert textmatch.combina("", "") is False
    assert textmatch.combina(None, None) is False


def test_combina_ignores_parentheses_on_second_pass():
    assert textmatch.combina("Atividades Práticas (Curso A)", "Atividades Práticas (Curso B)")


def test_combina_substring_trap_documented():
    """"Vínculo" é substring de "Vínculo EAD" — por isso `postback.encontrar`
    precisa priorizar casamento exato antes de usar `combina`."""
    assert textmatch.combina("Gerar Declaração de Vínculo", "Gerar Declaração de Vínculo EAD")


def test_combina_no_match():
    assert textmatch.combina("Banco de Dados", "Redes de Computadores") is False
