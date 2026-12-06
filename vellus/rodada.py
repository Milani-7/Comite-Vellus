"""Rodadas completas: comitê diário (dias úteis, ~20h47) e relatório de sábado.

Diário: eventos do IPE → indicadores → notas → resultados divulgados → calendário → carteira → Excel → dossiês →
Telegram (mensagem + Excel com a aba da carteira). O Excel público (artefato e branch `data`) NÃO tem a carteira.
Sábado: o mesmo cálculo, mais o relatório da semana e o backtest incremental.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.carteira import cofre, monitor
from vellus.config import carregar
from vellus.eventos import calendario, coleta, resultados
from vellus.indicadores import calculo, excel
from vellus.pontuacao import motor
from vellus.saidas import dossie, mensagens, telegram


def _vigia_parado(arm: Armazem, agora: pd.Timestamp) -> str | None:
    if not arm.existe("vigia_execucoes"):
        return "o vigia (30 min) ainda não rodou nenhuma vez"
    ult = pd.Timestamp(arm.ler("vigia_execucoes")["data_divulgacao"].max())
    horas = (agora - ult).total_seconds() / 3600
    return f"o vigia não roda há {horas:.0f}h (última: {ult:%d/%m %H:%M})" if horas > 3 else None


def calcular_tudo(data: str | None, arm: Armazem, cfg: dict[str, Any]) -> dict[str, Any]:
    n_ipe = coleta.historico_ipe(arm)
    res = calculo.calcular(data, arm)
    calculo.gravar(res, arm)
    notas = motor.pontuar(res, arm, cfg)
    motor.gravar(notas, arm)
    d = pd.Timestamp(res.data)
    ev = coleta.todos(arm)
    cal = calendario.calendario(arm, d, dias=45)
    # resultados entregues desde a rodada anterior (ou nos últimos 3 dias)
    h = arm.ler("notas")
    ant = h.loc[h["data_calculo"] < d, "data_calculo"].max() if len(h) else pd.NaT
    desde = ant if pd.notna(ant) else d - pd.Timedelta(days=3)
    novos = resultados.novos_resultados(arm, desde, d + pd.Timedelta(hours=23, minutes=59))
    try:
        mon = monitor.monitorar(arm, res, notas.notas, cfg)
    except cofre.SemChave as e:
        print(f"Carteira não avaliada: {e}")
        mon = None
    return {"res": res, "notas": notas, "ev": ev, "cal": cal, "resultados": novos, "mon": mon, "n_ipe": n_ipe}


def _extras(arm: Armazem, x: dict[str, Any]) -> dict[str, pd.DataFrame]:
    d = pd.Timestamp(x["res"].data)
    ev = x["ev"]
    ev = ev[ev["data_divulgacao"] >= d - pd.Timedelta(days=30)].sort_values("data_divulgacao", ascending=False)
    cols = ["data_divulgacao", "ticker", "fonte", "categoria_cvm", "categoria", "materialidade", "direcao",
            "horizonte", "resumo", "link", "motivo"]
    an = arm.ler("analises_resultado") if arm.existe("analises_resultado") else pd.DataFrame()
    if len(an):
        an = an[an["data_divulgacao"] >= d - pd.Timedelta(days=120)].sort_values("data_divulgacao", ascending=False)
        an = an[["data_divulgacao", "ticker", "tipo", "dt_refer", "versao", "reapresentacao", "texto", "link"]]
    return {"Eventos": ev[[c for c in cols if c in ev.columns]], "Calendário": x["cal"], "Resultados": an}


def diario(data: str | None = None, enviar: bool = True) -> dict[str, Any]:
    cfg = carregar()
    arm = Armazem()
    x = calcular_tudo(data, arm, cfg)
    res, notas, mon = x["res"], x["notas"], x["mon"]
    extras = _extras(arm, x)
    publico = excel.exportar(res, notas, extras=extras)  # artefato + branch data (sem carteira)
    arqs = dossie.gerar(res, notas, x["ev"], cfg)
    msg = mensagens.diario(res, notas, mon, x["ev"], x["cal"], x["resultados"], cfg)
    parado = _vigia_parado(arm, coleta.agora_brt())
    if parado:
        msg += f"\n⚠️ {telegram.esc(parado)}"
    if enviar:
        ok_msg = telegram.enviar(msg)
        privado = Path(tempfile.mkdtemp()) / f"comite_{res.data:%Y-%m-%d}.xlsx"
        excel.exportar(res, notas, pasta=privado.parent, extras=extras, monitor=mon, nome=privado.name)
        ok_arq = telegram.enviar_arquivo(privado, f"Comitê Vellus {res.data:%d/%m/%Y}")
        privado.unlink(missing_ok=True)
        print(f"Telegram: mensagem {'enviada' if ok_msg else 'NÃO enviada'} · "
              f"Excel {'enviado' if ok_arq else 'NÃO enviado'}")
    elif not os.environ.get("CI"):
        print(msg)
    return {"excel": publico, "dossies": len(arqs) // 2, "notas": notas, "res": res,
            "resultados": len(x["resultados"]), "ipe_novos": x["n_ipe"]}


def semanal(enviar: bool = True, meses_backtest: int | None = None) -> dict[str, Any]:
    from vellus import backtest

    cfg = carregar()
    arm = Armazem()
    sexta = (pd.Timestamp.today().normalize() - pd.offsets.BDay(1)).strftime("%Y-%m-%d")  # não cria rodada no sábado
    x = calcular_tudo(sexta, arm, cfg)
    res, notas, mon = x["res"], x["notas"], x["mon"]
    bt = backtest.rodar(meses_backtest)
    msg = mensagens.semanal(arm, notas, mon, pd.Timestamp(res.data))
    if bt.get("ok"):
        t = bt["teste"]
        msg += ("\n\n<b>Backtest</b> (teste, sem ajuste de pesos): top "
                f"{mensagens.pct(t['top'].get('retorno_anual'))} a.a. vs universo "
                f"{mensagens.pct(t['universo'].get('retorno_anual'))} e CDI líq. "
                f"{mensagens.pct(t['cdi_liquido'].get('retorno_anual'))} — detalhes em docs/BACKTEST.md")
    else:
        msg += f"\n\nBacktest: {bt.get('motivo', 'em construção')} (+{bt.get('calculados_agora', 0)} meses hoje)"
    extras = _extras(arm, x)
    if bt.get("ok"):
        extras["Backtest"] = bt["mensal"]
    publico = excel.exportar(res, notas, extras=extras, nome=f"semanal_{res.data:%Y-%m-%d}.xlsx")
    if enviar:
        ok_msg = telegram.enviar(msg)
        privado = Path(tempfile.mkdtemp()) / f"semanal_{res.data:%Y-%m-%d}.xlsx"
        excel.exportar(res, notas, pasta=privado.parent, extras=extras, monitor=mon, nome=privado.name)
        ok_arq = telegram.enviar_arquivo(privado, f"Comitê Vellus — semana até {res.data:%d/%m/%Y}")
        privado.unlink(missing_ok=True)
        print(f"Telegram: mensagem {'enviada' if ok_msg else 'NÃO enviada'} · "
              f"Excel {'enviado' if ok_arq else 'NÃO enviado'}")
    elif not os.environ.get("CI"):
        print(msg)
    return {"excel": publico, "backtest": bt}
