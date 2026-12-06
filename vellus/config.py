"""Leitura do YAML de configuração e caminhos do projeto."""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path
from typing import Any

import yaml

RAIZ = Path(__file__).resolve().parent.parent
CONFIG = RAIZ / "config" / "vellus.yaml"
# Os dados moram no branch `data`; no GitHub Actions ele é montado em ./data-branch
PASTA_DADOS = Path(os.environ.get("VELLUS_DADOS", RAIZ / "data-branch"))
PASTA_CACHE = Path(os.environ.get("VELLUS_CACHE", RAIZ / "cache"))
# Estado do vigia (eventos em tempo quase real, alertas enviados, carteira cifrada) mora em outro branch, `vigia`,
# para o vigia (a cada 30 min) e o comitê diário nunca sobrescreverem o trabalho um do outro.
PASTA_VIGIA = Path(os.environ.get("VELLUS_VIGIA", PASTA_DADOS / "vigia"))


@cache
def carregar(caminho: str | None = None) -> dict[str, Any]:
    with open(caminho or CONFIG, encoding="utf-8") as f:
        return yaml.safe_load(f)
