import os

import pytest

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def _read(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return fh.read()


@pytest.fixture
def relatorios_html():
    return _read("relatorios.html")


@pytest.fixture
def meucursohome_html():
    return _read("meucursohome.html")
