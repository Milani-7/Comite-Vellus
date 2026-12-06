"""Análise automática depois de cada ITR/DFP: trimestre vs trimestre anterior vs mesmo trimestre do ano anterior.

Números só das demonstrações da CVM (versão vigente na data); nada estimado. Trimestre = acumulado do ano − acumulado
até o trimestre anterior (no 1º trimestre, o próprio acumulado).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.eventos.coleta import universo_ativo
from vellus.indicadores import contabil

FLUXOS = ["receita", "ebitda", "lucro"]
ESTOQUES = ["pl", "divida_liquida"]
NOMES = {"receita": "receita", "ebitda": "EBITDA", "lucro": "lucro", "fco": "FCO", "pl": "PL",
         "divida_liquida": "dívida líquida"}


def _pl_fallback(dem: pd.DataFrame, df: pd.DataFrame) -> pd.DataFrame:
    """Bancos usam outro código para o PL no balanço: procura 'patrimônio líquido' no 2º nível do passivo."""
    bp = dem[(dem["demonstrativo"] == "BPP") & dem["conta"].str.match(r"^2\.\d\d$")
             & dem["descricao"].str.lower().str.contains(r"patrim[oô]nio l[ií]quido", regex=True)]
    pl = bp.groupby(["cnpj", "dt_refer"])["valor"].sum(min_count=1).rename("pl_alt").reset_index()
    df = df.merge(pl, on=["cnpj", "dt_refer"], how="left")
    df["pl"] = df["pl"].fillna(df["pl_alt"])
    return df.drop(columns="pl_alt")


def trimestral(dem: pd.DataFrame, data: pd.Timestamp) -> pd.DataFrame:
    d = contabil.versoes_ate(dem, data)
    if not len(d):
        return pd.DataFrame()
    df = _pl_fallback(d, contabil.campos(d)).sort_values(["cnpj", "dt_refer"])
    df["divida_liquida"] = df["divida"] - df["caixa"].fillna(0)
    for f in FLUXOS:
        ant = df.groupby("cnpj")[f].shift(1)
        mesmo_ano = df.groupby("cnpj")["dt_refer"].shift(1).dt.year == df["dt_refer"].dt.year
        df[f"{f}_tri"] = np.where(df["dt_refer"].dt.month == 3, df[f], np.where(mesmo_ano, df[f] - ant, np.nan))
    return df


def _bi(v: float) -> str:
    if pd.isna(v):
        return "n/d"
    if abs(v) >= 1e9:
        return f"R$ {v / 1e9:,.2f} bi".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {v / 1e6:,.0f} mi".replace(",", ".")


def _var(a: float, b: float) -> str:
    if pd.isna(a) or pd.isna(b) or b <= 0 or a < 0:  # variação % só faz sentido entre positivos
        return "n/d"
    return f"{a / b - 1:+.1%}".replace(".", ",")


def analisar(dem: pd.DataFrame, cnpj: str, dt_refer: pd.Timestamp, data: pd.Timestamp) -> dict | None:
    df = trimestral(dem[dem["cnpj"] == cnpj], data)
    if not len(df):
        return None
    idx = df.set_index("dt_refer")
    if dt_refer not in idx.index:
        return None
    t = idx.loc[dt_refer]
    tri_ant = dt_refer - pd.offsets.QuarterEnd(1)
    ano_ant = dt_refer - pd.DateOffset(years=1) + pd.offsets.MonthEnd(0)
    a = idx.loc[tri_ant] if tri_ant in idx.index else None
    b = idx.loc[ano_ant] if ano_ant in idx.index else None
    partes, linhas = [], []
    for f in FLUXOS + ESTOQUES:
        col = f"{f}_tri" if f in FLUXOS else f
        v = t.get(col)
        if pd.isna(v):
            continue
        va = a.get(col) if a is not None else np.nan
        vb = b.get(col) if b is not None else np.nan
        partes.append(f"{NOMES[f]} {_bi(v)} ({_var(v, va)} vs tri ant.; {_var(v, vb)} vs ano ant.)")
        linhas.append({"campo": f, "valor": v, "tri_anterior": va, "ano_anterior": vb})
    roe = t["lucro_tri"] * 4 / t["pl"] if pd.notna(t.get("lucro_tri")) and t.get("pl", 0) > 0 else np.nan
    if pd.notna(roe):
        partes.append(f"ROE do tri anualizado {roe:.1%}".replace(".", ","))
    return {"texto": " · ".join(partes), "tabela": linhas, "roe_tri": roe}


def novos_resultados(arm: Armazem, desde: pd.Timestamp, ate: pd.Timestamp) -> pd.DataFrame:
    """ITR/DFP do universo entregues em (desde, ate] → análise; grava em `analises_resultado`."""
    docs = arm.ler("documentos_cvm")
    uni = universo_ativo(arm)
    novos = docs[(docs["data_divulgacao"] > desde) & (docs["data_divulgacao"] <= ate)].merge(
        uni[["cnpj", "ticker", "setor"]], on="cnpj")
    if not len(novos):
        return pd.DataFrame()
    dem = arm.ler("demonstracoes")
    linhas = []
    for r in novos.sort_values("data_divulgacao").itertuples(index=False):
        an = analisar(dem, r.cnpj, r.dt_refer, ate)
        rotulo = contabil.nome_trimestre(r.dt_refer) if r.tipo == "ITR" else f"4T{r.dt_refer.year % 100:02d}/ano"
        reap = r.versao > 1
        linhas.append({
            "cnpj": r.cnpj, "ticker": r.ticker, "tipo": r.tipo, "dt_refer": r.dt_refer, "versao": r.versao,
            "data_divulgacao": r.data_divulgacao, "reapresentacao": reap,
            "texto": (f"{r.ticker} · {rotulo}{' (REAPRESENTAÇÃO v' + str(r.versao) + ')' if reap else ''}: "
                      + (an["texto"] if an and an["texto"] else "demonstração entregue; números ainda não "
                         "disponíveis nos dados abertos")),
            "roe_tri": an["roe_tri"] if an else np.nan, "link": r.link,
        })
    out = pd.DataFrame(linhas)
    arm.gravar("analises_resultado", out, ["cnpj", "dt_refer", "versao"])
    return out
