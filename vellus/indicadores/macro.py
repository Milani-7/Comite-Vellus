"""Macro e regime, point-in-time (só o que já era público na data).

Juros:   Selic meta, variação em 6 meses, Selic esperada em 12 meses (Focus, ponderada pelos meses de cada ano),
         IPCA esperado 12m, juro real longo (NTN-B mais longa), NTN-B ~10 anos (base do spread de dividendos),
         inclinação da curva prefixada (longo − curto).
Crédito: inadimplência do sistema (total, PF, PJ) e crescimento do saldo em 12 meses.
Regimes (limiares no YAML, `macro.regimes`):
  juros   → subindo | caindo | no pico (estável, mas o mercado espera queda) | estável
  crédito → deteriorando | melhorando | estável
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.config import carregar


def focus_12m(focus: pd.DataFrame, indicador: str, data: pd.Timestamp) -> float:
    """Expectativa para os próximos 12 meses a partir das medianas anuais do Focus:
    peso (meses restantes no ano)/12 para o ano corrente e o resto para o ano seguinte."""
    f = focus[(focus["indicador"] == indicador) & (focus["data_divulgacao"] <= data)]
    if not len(f):
        return float("nan")
    f = f[f["data_divulgacao"] == f["data_divulgacao"].max()].set_index("ano_referencia")["mediana"]
    a = data.year
    if a not in f.index:
        return float("nan")
    # Selic (fim de ano): daqui a 12 meses fica entre o fim deste ano e o do próximo.
    # IPCA (no ano): os próximos 12 meses têm (12 − mês) meses deste ano e o resto do próximo. Mesmo peso nos dois.
    peso = (12 - data.month) / 12
    prox = f.get(a + 1, f[a])
    return float(f[a] * peso + prox * (1 - peso)) / 100


def taxa_por_prazo(tes: pd.DataFrame, data: pd.Timestamp, titulos: list[str], prazo: float | None) -> float:
    """Taxa de compra do título com prazo mais próximo de `prazo` (None = o mais longo), na última data ≤ `data`."""
    t = tes[tes["titulo"].isin(titulos) & (tes["data"] <= data)]
    if not len(t):
        return float("nan")
    t = t[t["data"] == t["data"].max()]
    if prazo is None:
        return float(t.sort_values("vencimento")["taxa_compra"].iloc[-1])
    return float(t.iloc[(t["prazo_anos"] - prazo).abs().argsort()].iloc[0]["taxa_compra"])


NTNB = ["Tesouro IPCA+ com Juros Semestrais", "Tesouro IPCA+"]
PRE = ["Tesouro Prefixado", "Tesouro Prefixado com Juros Semestrais"]


def serie_sgs(sgs: pd.DataFrame, nome: str, data: pd.Timestamp) -> pd.Series:
    s = sgs[(sgs["serie"] == nome) & (sgs["data_divulgacao"] <= data)]
    return s.set_index("data")["valor"].sort_index()


def ultimo(s: pd.Series, antes_de: pd.Timestamp | None = None) -> float:
    if antes_de is not None:
        s = s[s.index <= antes_de]
    return float(s.iloc[-1]) if len(s) else float("nan")


def macro_em(arm: Armazem, data: pd.Timestamp, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = cfg or carregar()
    sgs = arm.ate("macro_sgs", data)
    focus = arm.ate("focus", data)
    tes = arm.ate("tesouro", data) if arm.existe("tesouro") else arm.ate("ntnb", data)
    r = cfg["macro"]["regimes"]
    jan = pd.DateOffset(months=r["juros"]["janela_meses"])

    selic = serie_sgs(sgs, "selic_meta", data) / 100
    m: dict[str, Any] = {"data": data, "selic": ultimo(selic), "selic_6m_atras": ultimo(selic, data - jan)}
    m["selic_var_6m"] = m["selic"] - m["selic_6m_atras"]
    m["selic_esperada_12m"] = focus_12m(focus, "Selic", data)
    m["ipca_esperado_12m"] = focus_12m(focus, "IPCA", data)
    ipca = serie_sgs(sgs, "ipca_mensal", data) / 100
    m["ipca_12m"] = float((1 + ipca.iloc[-12:]).prod() - 1) if len(ipca) >= 12 else float("nan")
    cdi = serie_sgs(sgs, "cdi_anual", data) / 100
    m["cdi"] = ultimo(cdi)
    m["cdi_liquido"] = m["cdi"] * (1 - cfg["fundo"]["ir_cdi"])
    m["juro_real_longo"] = taxa_por_prazo(tes, data, NTNB, None)
    m["ntnb_10a"] = taxa_por_prazo(tes, data, NTNB, 10)
    m["pre_curto"] = taxa_por_prazo(tes, data, PRE, 1.5)
    m["pre_longo"] = taxa_por_prazo(tes, data, PRE, 8)
    m["inclinacao_curva"] = m["pre_longo"] - m["pre_curto"]

    # Crédito do sistema
    jc = pd.DateOffset(months=r["credito"]["janela_meses"])
    for nome in ("inadimplencia_total", "inadimplencia_pf", "inadimplencia_pj"):
        s = serie_sgs(sgs, nome, data) / 100
        m[nome] = ultimo(s)
        if len(s):
            m[f"{nome}_var_6m"] = ultimo(s) - ultimo(s, s.index[-1] - jc)
    saldo = serie_sgs(sgs, "credito_saldo_total", data)
    m["credito_cresc_12m"] = float(saldo.iloc[-1] / saldo.iloc[-13] - 1) if len(saldo) >= 13 else float("nan")

    m["regime_juros"] = regime_juros(m["selic"], m["selic_var_6m"], m["selic_esperada_12m"],
                                     r["juros"]["limiar_pp"] / 100)
    m["regime_credito"] = regime_credito(m.get("inadimplencia_total_var_6m", float("nan")),
                                         r["credito"]["limiar_pp"] / 100)
    return m


def regime_juros(selic: float, var_6m: float, esperada_12m: float, limiar: float) -> str:
    """subindo / caindo pela variação em 6 meses; parado mas com queda esperada pelo Focus = 'no pico'."""
    if var_6m > limiar:
        return "subindo"
    if var_6m < -limiar:
        return "caindo"
    if not np.isnan(esperada_12m) and esperada_12m < selic - limiar:
        return "no pico"
    return "estável"


def regime_credito(var_inad_6m: float, limiar: float) -> str:
    if var_inad_6m > limiar:
        return "deteriorando"
    return "melhorando" if var_inad_6m < -limiar else "estável"


def historico_macro(arm: Armazem, datas: list[pd.Timestamp]) -> pd.DataFrame:
    return pd.DataFrame([macro_em(arm, d) for d in datas])
