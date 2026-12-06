"""As quatro leituras de cada indicador.

(a) nível          — último valor (o próprio indicador já vem como 12 meses ou trimestre anualizado)
(b) tendência      — variação no trimestre (Δ tri), no ano (Δ ano) e a 2ª derivada:
                     2ª derivada = Δ ano de hoje − Δ ano do trimestre anterior (o ritmo melhora ou piora?)
(c) z-score        — contra o PRÓPRIO histórico (5–10 anos), robusto: (x − mediana) / (1,4826 × MAD).
                     Só compara com o mesmo regime contábil (quebra da Res. 4.966 nos bancos).
(d) percentil      — posição entre os pares do setor na mesma data (0 = menor, 1 = maior).
O sentido (maior é melhor ou pior) é aplicado só na pontuação (Fase 3).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

MAD_NORMAL = 1.4826
MIN_HISTORICO = 8  # trimestres (ou meses, para séries mensais) para o z-score valer


def z_robusto(atual: float, historico: pd.Series) -> tuple[float, int]:
    """z-score robusto de `atual` contra `historico` (sem o próprio ponto). Devolve (z, n)."""
    h = pd.to_numeric(historico, errors="coerce").dropna()
    n = len(h)
    if n < MIN_HISTORICO or pd.isna(atual):
        return float("nan"), n
    med = float(h.median())
    mad = float((h - med).abs().median()) * MAD_NORMAL
    if mad == 0:
        return float("nan"), n
    return (atual - med) / mad, n


def leituras_serie(serie: pd.DataFrame, passos_ano: int = 4, janela: int = 40, passos_tri: int = 1) -> pd.DataFrame:
    """Recebe a série de UM indicador de UMA empresa: colunas data, valor[, regime].
    Devolve uma linha por data com nivel, delta_tri, delta_ano, seg_derivada, z_hist, n_hist, regime_misto."""
    s = serie.sort_values("data").reset_index(drop=True)
    v = pd.to_numeric(s["valor"], errors="coerce")
    regime = s["regime"] if "regime" in s else pd.Series("unico", index=s.index)
    out = pd.DataFrame({"data": s["data"], "nivel": v, "regime": regime})
    out["delta_tri"] = v - v.shift(passos_tri)
    out["delta_ano"] = v - v.shift(passos_ano)
    out["seg_derivada"] = out["delta_ano"] - out["delta_ano"].shift(passos_tri)
    # tendência só vale dentro do mesmo regime
    for col, k in (("delta_tri", passos_tri), ("delta_ano", passos_ano)):
        out.loc[regime != regime.shift(k), col] = np.nan
    out.loc[out["delta_ano"].isna() | out["delta_ano"].shift(passos_tri).isna(), "seg_derivada"] = np.nan
    zs, ns, mistos = [], [], []
    for i in range(len(out)):
        ini = max(0, i - janela)
        hist = out.iloc[ini:i]
        mesmo = hist[hist["regime"] == out.at[i, "regime"]]
        z, n = z_robusto(out.at[i, "nivel"], mesmo["nivel"])
        zs.append(z)
        ns.append(n)
        mistos.append(len(mesmo) < len(hist))
    out["z_hist"], out["n_hist"], out["regime_misto"] = zs, ns, mistos
    return out


def percentil_pares(df: pd.DataFrame, grupo: list[str], col: str = "nivel") -> pd.Series:
    """Percentil (0–1) de cada empresa entre os pares do mesmo grupo (ex.: setor + indicador + data)."""
    return df.groupby(grupo)[col].rank(pct=True, method="average")


def aplicar(longo: pd.DataFrame, passos_ano: int = 4, janela: int = 40, passos_tri: int = 1) -> pd.DataFrame:
    """Aplica as leituras a uma tabela longa: cnpj, setor, indicador, data, valor[, regime].
    Devolve só a ÚLTIMA data de cada (cnpj, indicador), com o percentil entre pares do setor."""
    partes = []
    for (cnpj, ind), g in longo.groupby(["cnpj", "indicador"], sort=False):
        r = leituras_serie(g, passos_ano, janela, passos_tri).iloc[[-1]].copy()
        r["cnpj"], r["indicador"], r["setor"] = cnpj, ind, g["setor"].iloc[-1]
        partes.append(r)
    if not partes:
        return pd.DataFrame()
    out = pd.concat(partes, ignore_index=True)
    out["pct_pares"] = percentil_pares(out, ["setor", "indicador"])
    out["n_pares"] = out.groupby(["setor", "indicador"])["nivel"].transform("count")
    return out
