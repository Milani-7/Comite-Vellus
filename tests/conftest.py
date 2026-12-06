import pytest


def pytest_addoption(parser):
    parser.addoption("--rede", action="store_true", help="roda também os testes que acessam a internet")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--rede"):
        return
    pular = pytest.mark.skip(reason="precisa de --rede")
    for item in items:
        if "rede" in item.keywords:
            item.add_marker(pular)
