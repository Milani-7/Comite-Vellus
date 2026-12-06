"""Leitura padronizada das demonstrações da CVM (ITR/DFP), point-in-time.

- Versão: para cada (empresa, data de referência) vale a última versão já divulgada na data de corte;
  reapresentações posteriores não vazam para o passado.
- Fluxos: a CVM publica o acumulado do ano (ITR: jan–mar, jan–jun, jan–set; DFP: ano inteiro).
  12 meses = acumulado do ano + ano anterior inteiro − acumulado do mesmo período do ano anterior.
- Contas: códigos fixos do plano da CVM quando existem; descrição (regex) quando a empresa abre a conta do seu jeito.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

RE_DA = (r"^(?:despesas? (?:de|com) )?deprecia[çc][aãoõ]+(?:es)?(?: e amortiza[çc][aãoõ]+(?:es)?)?$"
         r"|^amortiza[çc][aã]o e deprecia")
RE_DIVIDENDO = r"dividend|juros sobre (?:o )?capital|jcp"
RE_LUCRO = r"lucro|preju[ií]zo"


def versoes_ate(dem: pd.DataFrame, data: pd.Timestamp) -> pd.DataFrame:
    """Linhas da última versão de cada (cnpj, tipo, dt_refer) divulgada até `data`."""
    d = dem[dem["data_divulgacao"] <= data]
    if not len(d):
        return d
    ult = d.groupby(["cnpj", "tipo", "dt_refer"])["versao"].transform("max")
    d = d[d["versao"] == ult]
    # mesma data em ITR e DFP (raro): fica a DFP
    d = d.assign(_p=d["tipo"].eq("DFP"))
    melhor = d.groupby(["cnpj", "dt_refer"])["_p"].transform("max")
    return d[d["_p"] == melhor].drop(columns="_p")


def _ytd(d: pd.DataFrame) -> pd.DataFrame:
    """Só as linhas de acumulado do ano (início em 1º de janeiro e fim na data de referência)."""
    dt_ini = pd.to_datetime(d["dt_ini"])
    return d[(dt_ini.dt.month == 1) & (dt_ini.dt.day == 1) & (pd.to_datetime(d["dt_fim"]) == d["dt_refer"])]


def campos(dem: pd.DataFrame) -> pd.DataFrame:
    """Tabela larga por (cnpj, dt_refer): estoques do balanço e fluxos acumulados no ano."""
    k = ["cnpj", "dt_refer"]
    bp = dem[dem["demonstrativo"].isin(["BPA", "BPP"])]
    dre = _ytd(dem[dem["demonstrativo"] == "DRE"])
    dfc = _ytd(dem[dem["demonstrativo"].str.startswith("DFC")])
    desc = lambda x: x["descricao"].str.lower().str.strip()  # noqa: E731

    def conta(df: pd.DataFrame, codigo: str, rotulo: str | None = None) -> pd.Series:
        x = df[df["conta"] == codigo]
        if rotulo:
            x = x[desc(x).str.contains(rotulo, regex=True)]
        return x.groupby(k)["valor"].sum(min_count=1)

    partes = {
        "ativo": conta(bp, "1"),
        "caixa": conta(bp, "1.01.01").add(conta(bp, "1.01.02", "aplica"), fill_value=0),
        "divida": conta(bp, "2.01.04", "empr[eé]stimo|financiamento|deb[eê]nture").add(
            conta(bp, "2.02.01", "empr[eé]stimo|financiamento|deb[eê]nture"), fill_value=0),
        "pl_total": conta(bp, "2.03", "patrim"),
        "pl_nao_controladores": conta(bp, "2.03.09", "n[aã]o controlad"),
        "receita": conta(dre, "3.01"),
        "ebit": conta(dre, "3.05", "antes do resultado financeiro"),
        "equivalencia": dre[(dre["conta"].str.match(r"^3\.04\.\d\d$")) & desc(dre).str.contains("equival")]
        .groupby(k)["valor"].sum(min_count=1),
        "despesa_financeira": conta(dre, "3.06.02"),
        "fco": dfc[dfc["conta"] == "6.01"].groupby(k)["valor"].sum(min_count=1),
        "da": dfc[dfc["conta"].str.match(r"^6\.01\.01\.\d\d$") & desc(dfc).str.contains(RE_DA, regex=True)]
        .groupby(k)["valor"].sum(min_count=1),
        "dividendos_pagos": -dfc[dfc["conta"].str.match(r"^6\.03\.\d\d$")
                                 & desc(dfc).str.contains(RE_DIVIDENDO, regex=True)
                                 & ~desc(dfc).str.contains("recebid")].groupby(k)["valor"].sum(min_count=1),
    }
    # lucro: última conta de 2º nível da DRE com "lucro/prejuízo ... período"; parcela dos controladores se houver
    l2 = dre[dre["conta"].str.match(r"^3\.\d\d$") & desc(dre).str.contains(RE_LUCRO)
             & desc(dre).str.contains("per[ií]odo|exerc")]
    l2 = l2.sort_values("conta").groupby(k).tail(1)
    partes["lucro_total"] = l2.set_index(k)["valor"]
    ctrl = dre.merge(l2[k + ["conta"]].rename(columns={"conta": "pai"}), on=k)
    ctrl = ctrl[(ctrl["conta"] == ctrl["pai"] + ".01") & desc(ctrl).str.contains("controlador")]
    partes["lucro_controladores"] = ctrl.groupby(k)["valor"].sum(min_count=1)
    df = pd.concat([s.rename(n) for n, s in partes.items()], axis=1).reset_index()
    # algumas empresas preenchem a linha dos controladores com 0: usa o total
    lc = df["lucro_controladores"]
    df["lucro"] = lc.where(lc.notna() & (lc != 0), df["lucro_total"])
    nc = df["pl_nao_controladores"].fillna(0)
    df["pl"] = df["pl_total"] - nc
    df["ebitda"] = df["ebit"] + df["da"].fillna(0)
    div = dem.groupby(k)["data_divulgacao"].max().rename("data_divulgacao")
    return df.merge(div.reset_index(), on=k, how="left").sort_values(k).reset_index(drop=True)


FLUXOS_CVM = ["receita", "ebit", "ebitda", "equivalencia", "despesa_financeira", "fco", "da", "dividendos_pagos",
              "lucro", "lucro_total"]


def doze_meses(df: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta <fluxo>_12m: YTD + ano anterior inteiro − YTD do mesmo período do ano anterior."""
    df = df.copy()
    idx = df.set_index(["cnpj", "dt_refer"])
    for f in FLUXOS_CVM:
        s = idx[f]
        vals = []
        for (cnpj, d), v in s.items():
            if d.month == 12:
                vals.append(v)
                continue
            ano_ant = pd.Timestamp(d.year - 1, 12, 31)
            mesmo_ant = d - pd.DateOffset(years=1) + pd.offsets.MonthEnd(0)
            fy, ytd_ant = s.get((cnpj, ano_ant), np.nan), s.get((cnpj, mesmo_ant), np.nan)
            vals.append(v + fy - ytd_ant)
        df[f"{f}_12m"] = vals
    return df


def media_saldo(df: pd.DataFrame, col: str, anos: int = 1) -> pd.Series:
    """Média do saldo hoje e um ano antes (mesma data de referência)."""
    idx = df.set_index(["cnpj", "dt_refer"])[col]
    ant = [idx.get((c, d - pd.DateOffset(years=anos) + pd.offsets.MonthEnd(0)), np.nan)
           for c, d in zip(df["cnpj"], df["dt_refer"], strict=False)]
    return (df[col] + pd.Series(ant, index=df.index)) / 2


def indicadores_basicos(dem: pd.DataFrame, data: pd.Timestamp) -> pd.DataFrame:
    """Campos + 12 meses + rentabilidade/alavancagem, com o que se sabia em `data`."""
    df = doze_meses(campos(versoes_ate(dem, data)))
    df["divida_liquida"] = df["divida"].fillna(0) - df["caixa"].fillna(0)
    df["roe_12m"] = df["lucro_12m"] / media_saldo(df, "pl")
    df["dl_ebitda"] = df["divida_liquida"] / df["ebitda_12m"].where(df["ebitda_12m"] > 0)
    df["dl_fco"] = df["divida_liquida"] / df["fco_12m"].where(df["fco_12m"] > 0)
    df["custo_divida"] = -df["despesa_financeira_12m"] / media_saldo(df, "divida")
    df["payout_caixa"] = df["dividendos_pagos_12m"] / df["lucro_12m"].where(df["lucro_12m"] > 0)
    df["margem_ebitda"] = df["ebitda_12m"] / df["receita_12m"]
    df["equivalencia_lucro"] = df["equivalencia_12m"] / df["lucro_12m"].where(df["lucro_12m"] > 0)
    return df


def nome_trimestre(d: pd.Timestamp) -> str:
    return f"{(d.month - 1) // 3 + 1}T{d.year % 100:02d}"

