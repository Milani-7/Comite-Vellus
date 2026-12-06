"""Linha de comando: `uv run vellus <comando>`.

verificar-fontes   testa cada fonte e escreve docs/RELATORIO_FONTES.md
ingerir            baixa tudo para o armazém (incremental)
fase1              ingerir + verificar-fontes (é o que o workflow da Fase 1 roda)
"""

from __future__ import annotations

import argparse
import sys

from vellus import ingestao, relatorio_fontes


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="vellus")
    p.add_argument("comando", choices=["verificar-fontes", "ingerir", "fase1"])
    p.add_argument("--anos", type=int, default=None, help="profundidade do histórico (padrão: YAML)")
    a = p.parse_args(argv)
    if a.comando in ("ingerir", "fase1"):
        ingestao.ingerir(a.anos)
    if a.comando in ("verificar-fontes", "fase1"):
        v = relatorio_fontes.verificar_todas()
        print(f"Relatório: {relatorio_fontes.escrever(v)}")
        for x in v:
            print(f"{'OK   ' if x.ok else 'FALHA'} {x.fonte}: {x.detalhe}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
