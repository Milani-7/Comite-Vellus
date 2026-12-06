"""Backtest point-in-time do motor de pontuação.

- Em cada fim de mês, recalcula indicadores e notas usando só o que era público naquela data (mesmo código do dia a
  dia: `calcular(data)` + `pontuar`). Os pesos são os do YAML: nada é otimizado aqui.
- Universo SEM viés de sobrevivência: inclui as empresas hoje deslistadas/ilíquidas que o robô conhece; em cada data
  só entram as que tinham preço e liquidez naquela data.
- Carteira simulada: top K do ranking, pesos iguais, rebalanceamento mensal, custo por lado sobre o giro.
  Ação que some no meio do mês (deslistagem) fica com o retorno até o último preço e o resto em caixa (CDI).
- Comparação: CDI líquido de IR, Ibovespa e o universo (pesos iguais, todas as elegíveis).
- Treino/teste: os primeiros X% dos meses são "treino", o resto "teste". Os dois são reportados separados;
  se o teste não confirmar o treino, o relatório diz isso.
- Diagnóstico por pilar: correlação de postos (IC) entre a nota do pilar e o retorno do mês seguinte.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.config import RAIZ, carregar
from vellus.indicadores import calculo
from vellus.indicadores.calculo import Mercado
from vellus.indicadores.macro import serie_sgs
from vellus.pontuacao import motor

COLS = ["data_calculo", "ticker", "cnpj", "setor", "nota", "quadrante", "excluido", "rank_geral",
        *[f"nota_{p}" for p in motor.PILARES]]


def universo_backtest(arm: Armazem, cfg: dict[str, Any]) -> pd.DataFrame:
    u = arm.ler("universo")
    u = u[u["data_universo"] == u["data_universo"].max()]
    ok = (u["motivo_fora"] == "") | u["motivo_fora"].str.contains("sem negócios|deslist", case=False, regex=True)
    u = u[ok & u["ticker"].notna() & u["setor"].isin(["bancos", "holding_banco", "transmissao"])]
    return u.reset_index(drop=True)


def calcular_meses(arm: Armazem, cfg: dict[str, Any], limite: int | None = None) -> int:
    """Calcula as notas dos fins de mês que ainda faltam em `backtest_notas`. Devolve quantos calculou."""
    bc = cfg["backtest"]
    hoje = pd.Timestamp.today().normalize()
    meses = pd.date_range(bc["inicio"], hoje - pd.offsets.MonthEnd(1), freq="BME")
    feitos = set(arm.ler("backtest_notas")["data_calculo"]) if arm.existe("backtest_notas") else set()
    faltam = [d for d in meses if d not in feitos][: limite or bc["meses_por_rodada"]]
    uni = universo_backtest(arm, cfg)
    for d in faltam:
        t0 = time.time()
        try:
            res = calculo.calcular(d, arm, universo=uni)
            n = motor.pontuar(res, arm, cfg).notas
        except Exception as e:  # noqa: BLE001 — um mês ruim não derruba o resto; fica registrado
            print(f"backtest {d:%Y-%m}: falhou ({str(e)[:120]})")
            continue
        n = n.assign(data_calculo=d, data_divulgacao=d)
        arm.gravar("backtest_notas", n[[c for c in COLS if c in n.columns] + ["data_divulgacao"]],
                   ["data_calculo", "ticker"])
        print(f"backtest {d:%Y-%m}: {len(n)} empresas em {time.time() - t0:.0f}s")
    return len(faltam)


def _retornos_mensais(arm: Armazem, notas: pd.DataFrame, fim: pd.Timestamp) -> pd.DataFrame:
    """Retorno total de cada ação entre fins de mês consecutivos (deslistada: até o último preço)."""
    uni = arm.ler("universo").drop_duplicates("ticker")
    m = Mercado(arm, fim, uni.dropna(subset=["ticker"]))
    datas = sorted(notas["data_calculo"].unique())
    linhas = []
    for (tk, cnpj), _ in notas.groupby(["ticker", "cnpj"]):
        df = m.p.ajustada(tk, cnpj)
        if not len(df):
            continue
        ir = df["indice_rt"]
        for a, b in zip(datas[:-1], datas[1:], strict=False):
            ia, ib = ir.loc[:a], ir.loc[:b]
            if not len(ia) or ia.index[-1] < a - pd.Timedelta(days=10):
                continue
            ret = ib.iloc[-1] / ia.iloc[-1] - 1
            parou = ib.index[-1] < b - pd.Timedelta(days=10)
            linhas.append({"data_calculo": a, "ticker": tk, "ret": ret, "parou": parou})
    return pd.DataFrame(linhas)


def _metricas(r: pd.Series, cdi: pd.Series) -> dict[str, float]:
    if not len(r):
        return {}
    anos = len(r) / 12
    acum = float((1 + r).prod() - 1)
    anual = (1 + acum) ** (1 / anos) - 1 if anos > 0 else np.nan
    exc = r - cdi.reindex(r.index).fillna(0)
    vol = float(r.std() * np.sqrt(12))
    curva = (1 + r).cumprod()
    return {"meses": len(r), "retorno_acumulado": acum, "retorno_anual": anual, "volatilidade": vol,
            "sharpe_vs_cdi": float(exc.mean() * 12 / vol) if vol > 1e-9 else np.nan,
            "max_drawdown": float((curva / curva.cummax() - 1).min())}


def avaliar(arm: Armazem, cfg: dict[str, Any]) -> dict[str, Any]:
    bc = cfg["backtest"]
    n = arm.ler("backtest_notas") if arm.existe("backtest_notas") else pd.DataFrame()
    if not len(n) or n["data_calculo"].nunique() < 3:
        return {"ok": False, "motivo": "menos de 3 meses calculados ainda (o sábado completa aos poucos)"}
    fim = n["data_calculo"].max() + pd.offsets.MonthEnd(1)
    rets = _retornos_mensais(arm, n, min(fim, pd.Timestamp.today().normalize()))
    datas = sorted(n["data_calculo"].unique())[:-1]
    sgs = arm.ler("macro_sgs")
    cdi_d = serie_sgs(sgs, "cdi_diario", pd.Timestamp.today()) / 100 * (1 - cfg["fundo"]["ir_cdi"])
    ib = arm.ler("indices")
    ib = ib[ib["indice"] == "IBOV"].set_index("data")["fechamento"].sort_index()
    linhas, ic = [], []
    ant: set[str] = set()
    for a in datas:
        b = a + pd.offsets.BMonthEnd(1)
        na = n[(n["data_calculo"] == a)].merge(rets[rets["data_calculo"] == a], on=["data_calculo", "ticker"])
        eleg = na[~na["excluido"].astype(bool) & na["rank_geral"].notna()]
        if not len(eleg):
            continue
        top = eleg.sort_values("rank_geral").head(bc["top_k"])
        giro = len(set(top["ticker"]) ^ ant) / max(2 * bc["top_k"], 1) if ant else 1.0
        ant = set(top["ticker"])
        cdi_m = float((1 + cdi_d.loc[a:b].iloc[1:]).prod() - 1)
        r_top = float(top["ret"].mean()) - 2 * giro * bc["custo_por_lado"]
        ibv = ib.loc[:b].iloc[-1] / ib.loc[:a].iloc[-1] - 1 if len(ib.loc[:a]) else np.nan
        linhas.append({"data": a, "top": r_top, "universo": float(eleg["ret"].mean()), "cdi_liquido": cdi_m,
                       "ibovespa": ibv, "giro": giro, "n_elegiveis": len(eleg),
                       "carteira": ", ".join(top["ticker"])})
        for p in ["nota", *[f"nota_{x}" for x in motor.PILARES]]:
            x = eleg[[p, "ret"]].dropna()
            if len(x) >= 5:
                ic.append({"data": a, "fator": p, "ic": x[p].rank().corr(x["ret"].rank())})
    df = pd.DataFrame(linhas).set_index("data")
    corte = df.index[int(len(df) * bc["fracao_treino"])] if len(df) > 4 else df.index[-1]
    out: dict[str, Any] = {"ok": True, "mensal": df.reset_index()}
    for nome, parte in (("treino", df[df.index < corte]), ("teste", df[df.index >= corte]), ("tudo", df)):
        out[nome] = {k: _metricas(parte[k], parte["cdi_liquido"]) for k in ("top", "universo", "cdi_liquido",
                                                                             "ibovespa")}
        out[nome]["acerto_vs_universo"] = float((parte["top"] > parte["universo"]).mean()) if len(parte) else np.nan
    icd = pd.DataFrame(ic)
    if len(icd):
        icd["parte"] = np.where(icd["data"] < corte, "treino", "teste")
        out["ic"] = icd.groupby(["fator", "parte"])["ic"].mean().unstack()
    out["corte"] = corte
    return out


def relatorio(r: dict[str, Any], cfg: dict[str, Any], arq: Path | None = None) -> str:
    arq = arq or RAIZ / "docs" / "BACKTEST.md"
    if not r.get("ok"):
        txt = f"# Backtest\n\nAinda não: {r.get('motivo')}\n"
        arq.write_text(txt)
        return txt
    f = lambda v: "n/d" if v is None or pd.isna(v) else f"{v:+.1%}".replace(".", ",")  # noqa: E731
    bc = cfg["backtest"]
    m = r["mensal"]
    L = ["# Backtest point-in-time do Comitê Vellus", "",
         f"{m['data'].min():%m/%Y} a {m['data'].max():%m/%Y} · top {bc['top_k']} com pesos iguais, rebalanceamento "
         f"mensal, custo de {bc['custo_por_lado']:.2%} por lado · treino até {r['corte']:%m/%Y}, teste depois. "
         "Pesos do YAML, sem ajuste no teste.", ""]
    for parte in ("treino", "teste", "tudo"):
        x = r[parte]
        L += [f"## {parte.capitalize()}", "", "| | Top K | Universo | CDI líquido | Ibovespa |",
              "|---|---|---|---|---|"]
        for k, nome in (("retorno_anual", "Retorno ao ano"), ("retorno_acumulado", "Acumulado"),
                        ("volatilidade", "Volatilidade"), ("max_drawdown", "Pior queda")):
            L.append(f"| {nome} | " + " | ".join(f(x[s].get(k)) for s in ("top", "universo", "cdi_liquido",
                                                                           "ibovespa")) + " |")
        L.append(f"| Sharpe vs CDI | {x['top'].get('sharpe_vs_cdi', float('nan')):.2f} | "
                 f"{x['universo'].get('sharpe_vs_cdi', float('nan')):.2f} | — | — |".replace(".", ","))
        L += ["", f"Meses em que o top bateu o universo: {f(x['acerto_vs_universo']).lstrip('+')}", ""]
    # veredito honesto
    t, u = r["teste"]["top"].get("retorno_anual"), r["teste"]["universo"].get("retorno_anual")
    c = r["teste"]["cdi_liquido"].get("retorno_anual")
    L += ["## Veredito (período de teste)", ""]
    if t is None or pd.isna(t):
        L.append("Ainda sem meses suficientes no teste.")
    else:
        L.append(f"Top K {f(t)} ao ano vs universo {f(u)} e CDI líquido {f(c)}. " + (
            "A pontuação AGREGOU valor no teste." if t > u and t > c else
            "A pontuação NÃO agregou valor no teste" + (" (perdeu do universo)" if t <= u else "")
            + (" (perdeu do CDI líquido)" if t <= c else "") + "."))
    if "ic" in r:
        L += ["", "## Pilares: correlação da nota com o retorno do mês seguinte (IC)", "",
              "| Fator | IC treino | IC teste | Sugestão |", "|---|---|---|---|"]
        for fat, row in r["ic"].iterrows():
            tr, te = row.get("treino", np.nan), row.get("teste", np.nan)
            sug = ("manter" if (tr > 0 and te > 0) else "rever o peso (sinal inverteu no teste)" if tr > 0 >= te
                   else "candidato a retirar ou reduzir peso" if (tr <= 0 and te <= 0) else "observar")
            L.append(f"| {fat} | {tr:+.3f} | {te:+.3f} | {sug} |".replace(".", ","))
        L += ["", "IC > 0: nota maior → retorno maior no mês seguinte. Sugestões são para você decidir; o robô não "
              "muda pesos sozinho (evita sobreajuste)."]
    L += ["", "## Limitações", "",
          "- Universo histórico = empresas que o robô conhece hoje, incluindo deslistadas/ilíquidas; empresas que "
          "saíram da bolsa há muitos anos e não estão no cadastro atual podem faltar.",
          "- IF.data sem data de publicação: usa a data-base + atraso do YAML (premissa).",
          "- Proventos e preços da B3; custos aproximados."]
    txt = "\n".join(L) + "\n"
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(txt)
    return txt


def rodar(limite: int | None = None) -> dict[str, Any]:
    cfg = carregar()
    arm = Armazem()
    n = calcular_meses(arm, cfg, limite)
    r = avaliar(arm, cfg)
    relatorio(r, cfg)
    r["calculados_agora"] = n
    return r
