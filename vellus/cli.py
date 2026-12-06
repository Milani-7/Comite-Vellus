"""Linha de comando: `uv run vellus <comando>`.

verificar-fontes   testa cada fonte e escreve docs/RELATORIO_FONTES.md
ingerir            baixa tudo para o armazém (incremental)
fase1              ingerir + verificar-fontes (é o que o workflow da Fase 1 roda)
indicadores        a rodada do comitê sem baixar dados nem enviar Telegram (ou --data AAAA-MM-DD)
diario             ingerir + indicadores + notas + eventos + carteira + Telegram + Excel
vigia              rodada leve (30 min): CVM, notícias, queda da carteira, comandos do Telegram, alertas
semanal            sábado: relatório da semana + backtest incremental
backtest           só o backtest point-in-time (--meses N)
"""

from __future__ import annotations

import argparse
import sys

from vellus import ingestao, relatorio_fontes


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="vellus")
    p.add_argument("comando", choices=["verificar-fontes", "ingerir", "fase1", "indicadores", "diario", "vigia",
                                        "semanal", "backtest"])
    p.add_argument("--data", default=None, help="data de corte (point-in-time), padrão: hoje")
    p.add_argument("--anos", type=int, default=None, help="profundidade do histórico (padrão: YAML)")
    p.add_argument("--sem-envio", action="store_true", help="não manda nada ao Telegram")
    p.add_argument("--meses", type=int, default=None, help="backtest: quantos fins de mês calcular nesta execução")
    a = p.parse_args(argv)
    if a.comando == "vigia":
        from vellus.eventos import vigia

        info = vigia.rodar(enviar=not a.sem_envio)
        print(" · ".join(f"{k}: {v}" for k, v in info.items()))  # só contagens: o log do GitHub é público
        return 0
    if a.comando in ("ingerir", "fase1", "diario"):
        ingestao.ingerir(a.anos)
    if a.comando in ("verificar-fontes", "fase1"):
        v = relatorio_fontes.verificar_todas()
        print(f"Relatório: {relatorio_fontes.escrever(v)}")
        for x in v:
            print(f"{'OK   ' if x.ok else 'FALHA'} {x.fonte}: {x.detalhe}")
    if a.comando in ("indicadores", "diario"):
        from vellus import rodada

        r = rodada.diario(a.data, enviar=a.comando == "diario" and not a.sem_envio)
        n = r["notas"]
        print(f"Excel público: {r['excel']} · dossiês: {r['dossies']} · resultados novos: {r['resultados']} · "
              f"documentos IPE classificados: {r['ipe_novos']}")
        top = n.notas[n.notas["no_top"]].sort_values("rank_geral")
        for _, x in top.iterrows():
            print(f"  {int(x['rank_geral'])}. {x['ticker']:7s} {x['nota']:.0f} | {x['confianca']} | {x['quadrante']}"
                  f"{' | bate CDI' if x['bate_cdi'] else ''}")
        for m in n.mudancas:
            print(f"  MUDOU {m}")
        print(f"  {len(r['res'].alertas) + len(n.alertas)} avisos de dados (aba Saúde)")
    if a.comando == "semanal":
        from vellus import rodada

        r = rodada.semanal(enviar=not a.sem_envio, meses_backtest=a.meses)
        print(f"Excel: {r['excel']} · backtest: {'ok' if r['backtest'].get('ok') else r['backtest'].get('motivo')}")
    if a.comando == "backtest":
        from vellus import backtest

        r = backtest.rodar(a.meses)
        print(f"backtest: +{r['calculados_agora']} meses · {'ok' if r.get('ok') else r.get('motivo')} · "
              "relatório em docs/BACKTEST.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
