"""Linha de comando: `uv run vellus <comando>`.

verificar-fontes   testa cada fonte e escreve docs/RELATORIO_FONTES.md
ingerir            baixa tudo para o armazém (incremental)
fase1              ingerir + verificar-fontes (é o que o workflow da Fase 1 roda)
indicadores        indicadores + notas do dia (ou --data AAAA-MM-DD), grava no armazém e gera o Excel
diario             ingerir + indicadores + notas (+ carteira e Telegram nas fases seguintes)
"""

from __future__ import annotations

import argparse
import sys

from vellus import ingestao, relatorio_fontes


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="vellus")
    p.add_argument("comando", choices=["verificar-fontes", "ingerir", "fase1", "indicadores", "diario"])
    p.add_argument("--data", default=None, help="data de corte (point-in-time), padrão: hoje")
    p.add_argument("--anos", type=int, default=None, help="profundidade do histórico (padrão: YAML)")
    a = p.parse_args(argv)
    if a.comando in ("ingerir", "fase1", "diario"):
        ingestao.ingerir(a.anos)
    if a.comando in ("verificar-fontes", "fase1"):
        v = relatorio_fontes.verificar_todas()
        print(f"Relatório: {relatorio_fontes.escrever(v)}")
        for x in v:
            print(f"{'OK   ' if x.ok else 'FALHA'} {x.fonte}: {x.detalhe}")
    if a.comando in ("indicadores", "diario"):
        from vellus.indicadores import calculo, excel
        from vellus.pontuacao import motor

        res = calculo.calcular(a.data)
        n = calculo.gravar(res)
        notas = motor.pontuar(res)
        motor.gravar(notas)
        arq = excel.exportar(res, notas)
        print(excel.resumo_texto(res))
        print(f"{n} leituras gravadas; Excel: {arq}")
        top = notas.notas[notas.notas["no_top"]].sort_values("rank_geral")
        for _, r in top.iterrows():
            print(f"  {int(r['rank_geral'])}. {r['ticker']:7s} {r['nota']:.0f} | {r['confianca']} | {r['quadrante']}"
                  f"{' | bate CDI' if r['bate_cdi'] else ''}")
        for m in notas.mudancas:
            print(f"  MUDOU {m}")
        for alerta in res.alertas:
            print(f"  ALERTA {alerta}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
