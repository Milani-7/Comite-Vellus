"""Indicadores de bancos a partir do IF.data (BCB), trimestrais e point-in-time.

O IF.data muda de nome de conta com a Res. 4.966 (2025): cada campo abaixo aceita o nome antigo e o novo
(sem o código entre parênteses). Dados de resultado (relatório 4) são SEMESTRAIS acumulados:
março e setembro já são o trimestre; junho e dezembro são o semestre → trimestre = semestre − trimestre anterior.

Inadimplência: até 2024 usa a carteira E–H (relatório 8, risco); de 2025 em diante usa "Ativos problemáticos"
(relatório 16). As duas séries NÃO são comparáveis: o regime contábil viaja junto e as leituras de tendência e
z-score nunca misturam regimes.
"""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

# relatório → {campo: [nomes aceitos, já sem "(x) = ..."]}
ESTOQUES: dict[str, dict[str, list[str]]] = {
    "1": {
        "ativo_total": ["Ativo Total"],
        "pl": ["Patrimônio Líquido"],
        "carteira": ["Carteira de Crédito Classificada", "Carteira de Crédito"],
        "captacoes": ["Captações"],
    },
    "2": {"provisao_estoque": ["Provisão sobre Operações de Crédito", "Perda Esperada"]},
    "3": {"depositos": ["Depósito Total", "Depósitos"]},
    "5": {
        "basileia": ["Índice de Basileia"],
        "cet1": ["Índice de Capital Principal"],
        "alavancagem": ["Razão de Alavancagem"],
        "rwa": ["Ativos Ponderados pelo Risco (RWA)", "Ativos Ponderados pelo Risco"],
        "capital_principal": ["Capital Principal para Comparação com RWA"],
    },
}
FLUXOS: dict[str, list[str]] = {  # relatório 4
    "lucro": ["Lucro Líquido"],
    "rif": ["Resultado de Intermediação Financeira"],
    "provisao_despesa": ["Resultado de Provisão para Créditos de Difícil Liquidação", "Resultado com Perda Esperada"],
    "rendas_credito": ["Rendas de Operações de Crédito"],
    "despesa_captacao": ["Despesas de Captação", "Despesa de Juros com Captações"],
    "servicos": [
        "Rendas de Prestação de Serviços",
        "Rendas de Tarifas Bancárias",
        "Outras Rendas de Prestação de Serviços",
        "Resultado com Serviços por Transações de Pagamento",
    ],
    "pessoal": ["Despesas de Pessoal"],
    "administrativas": ["Despesas Administrativas"],
}
RISCO_EH = ["E", "F", "G", "H"]
GRUPO = {"provisao_estoque": r"^Operações de Crédito$", "depositos": r"^Captações - Dep"}  # campos dentro de grupos


def nome_base(coluna: str) -> str:
    """'Lucro Líquido (z) = (w) + (x)' → 'Lucro Líquido'."""
    return re.sub(r"\s*\([a-z]{1,2}\d?\)(\s*=.*)?$", "", str(coluna)).strip()


def ultimas_versoes(ifd: pd.DataFrame) -> pd.DataFrame:
    """Se o BCB revisou um número, vale a última coleta."""
    ifd = ifd.sort_values("coletado_em")
    return ifd.drop_duplicates(["cnpj", "periodo", "relatorio", "grupo", "coluna"], keep="last")


def campos(ifd: pd.DataFrame) -> pd.DataFrame:
    """Tabela larga por (cnpj, periodo) com os campos padronizados (estoques, fluxos semestrais e risco)."""
    ifd = ultimas_versoes(ifd).copy()
    ifd["nome"] = ifd["coluna"].map(nome_base)
    ifd["sem_grupo"] = ifd["grupo"].fillna("").eq("")
    chave = ["cnpj", "periodo"]
    partes = []
    for rel, mapa in ESTOQUES.items():
        r = ifd[ifd["relatorio"] == rel].sort_values("sem_grupo", ascending=False)
        for campo, nomes in mapa.items():
            v = r[r["nome"].isin(nomes)]
            if campo in GRUPO:
                v = v[v["grupo"].fillna("").str.contains(GRUPO[campo], regex=True)]
            v = v.drop_duplicates(chave)
            partes.append(v.set_index(chave)["valor"].rename(campo))
    r4 = ifd[ifd["relatorio"] == "4"]  # contas do resultado vêm dentro de grupos (receitas, despesas...)
    for campo, nomes in FLUXOS.items():
        v = r4[r4["nome"].isin(nomes)].drop_duplicates(chave + ["nome"]).groupby(chave)["valor"].sum(min_count=1)
        partes.append(v.rename(campo + "_sem"))
    # risco: relatório 8 (até 2024) e 16 (2025+), carteira doméstica = Total Geral − Total Exterior
    for rel, col_npl in (("8", None), ("16", "Ativos problemáticos")):
        r = ifd[(ifd["relatorio"] == rel) & ifd["sem_grupo"]]
        if not len(r):
            continue
        p = r.pivot_table(index=chave, columns="coluna", values="valor", aggfunc="first")
        exterior = p["Total Exterior"].fillna(0) if "Total Exterior" in p else 0.0
        dom = p.get("Total Geral", np.nan) - exterior  # banco sem operação no exterior não tem a coluna
        npl = p[[c for c in RISCO_EH if c in p.columns]].sum(axis=1, min_count=1) if col_npl is None else p.get(col_npl)
        partes.append(pd.Series(npl, index=p.index, name=f"npl_saldo_{rel}"))
        partes.append(pd.Series(dom, index=p.index, name=f"carteira_risco_{rel}"))
        if rel == "16" and "Inadimplência" in p.columns:
            partes.append((p["Inadimplência"] / dom).rename("inad_90d"))
    df = pd.concat(partes, axis=1).reset_index()
    for c in ("npl_saldo_8", "npl_saldo_16", "carteira_risco_8", "carteira_risco_16", "inad_90d"):
        if c not in df:
            df[c] = np.nan
    df["npl_saldo"] = df["npl_saldo_16"].fillna(df["npl_saldo_8"])
    df["carteira_risco"] = df["carteira_risco_16"].where(df["npl_saldo_16"].notna(), df["carteira_risco_8"])
    reg = ifd.drop_duplicates(chave).set_index(chave)["regime_contabil"]
    df = df.merge(reg.reset_index(), on=chave, how="left")
    df["data_base"] = pd.to_datetime(df["periodo"].astype(str), format="%Y%m") + pd.offsets.MonthEnd(0)
    return df.sort_values(chave).reset_index(drop=True)


def trimestralizar(df: pd.DataFrame) -> pd.DataFrame:
    """Fluxos semestrais acumulados → trimestre. Março/setembro = trimestre; junho/dezembro = semestre − anterior."""
    df = df.sort_values(["cnpj", "periodo"]).copy()
    mes = df["periodo"] % 100
    for campo in FLUXOS:
        sem = df[f"{campo}_sem"]
        ant = df.groupby("cnpj")[f"{campo}_sem"].shift(1)
        ant_per = df.groupby("cnpj")["periodo"].shift(1)
        contiguo = (df["periodo"] - ant_per).isin([3, 91])  # 202603→202606 = 3; 202512→202603 = 91
        q = np.where(mes.isin([3, 9]), sem, np.where(contiguo, sem - ant, np.nan))
        df[f"{campo}_tri"] = q
        df[f"{campo}_12m"] = df.groupby("cnpj")[f"{campo}_tri"].transform(lambda s: s.rolling(4, min_periods=4).sum())
    return df


def _media(df: pd.DataFrame, col: str, k: int = 4) -> pd.Series:
    """Média do saldo no início e no fim da janela (k trimestres atrás e hoje)."""
    return (df[col] + df.groupby("cnpj")[col].shift(k)) / 2


def indicadores(ifd: pd.DataFrame, cdi_12m: pd.Series | None = None, cfg: dict[str, Any] | None = None
                ) -> pd.DataFrame:
    """Uma linha por (cnpj, data-base) com todos os indicadores fundamentalistas de banco.
    `cdi_12m`: CDI acumulado em 12 meses indexado pela data-base (para custo de captação em % do CDI)."""
    cfg = cfg or {}
    b = cfg.get("bancos", {})
    df = trimestralizar(campos(ifd))
    g = df.groupby("cnpj")
    pl_m, at_m, cart_m = _media(df, "pl"), _media(df, "ativo_total"), _media(df, "carteira")
    nii_12m = df["rif_12m"] - df["provisao_despesa_12m"]  # margem antes da provisão (RIF já vem líquido dela)
    receita = nii_12m + df["servicos_12m"]

    out = df[["cnpj", "periodo", "data_base", "regime_contabil"]].copy()
    out["lucro_12m"] = df["lucro_12m"]
    out["lucro_tri"] = df["lucro_tri"]
    out["pl"] = df["pl"]
    out["roe_12m"] = df["lucro_12m"] / pl_m
    out["roe_tri_anualizado"] = df["lucro_tri"] * 4 / ((df["pl"] + g["pl"].shift(1)) / 2)
    out["roa_12m"] = df["lucro_12m"] / at_m
    out["margem_financeira"] = nii_12m / at_m  # NIM aproximado sobre o ativo total
    out["custo_do_risco"] = -df["provisao_despesa_12m"] / cart_m
    out["eficiencia"] = -(df["pessoal_12m"] + df["administrativas_12m"]) / receita
    out["servicos_receita"] = df["servicos_12m"] / receita
    # capital
    out["basileia"] = df["basileia"]
    out["cet1"] = df["cet1"]
    out["alavancagem"] = df["alavancagem"]
    out["folga_basileia"] = df["basileia"] - b.get("basileia_minima", 0.105)
    alvo = b.get("cet1_minimo", 0.07) + b.get("cet1_colchao_gestao", 0.015)
    out["capital_excedente"] = (df["cet1"] - alvo) * df["rwa"]
    out["capacidade_payout"] = (out["capital_excedente"].clip(lower=0) + df["lucro_12m"].clip(lower=0) * (
        1 - b.get("retencao_para_crescer", 0.5))) / df["lucro_12m"].where(df["lucro_12m"] > 0)
    # funding
    out["credito_depositos"] = df["carteira"] / df["depositos"]
    out["depositos_captacoes"] = df["depositos"] / df["captacoes"]
    custo = -df["despesa_captacao_12m"] / _media(df, "captacoes")
    out["custo_captacao"] = custo
    if cdi_12m is not None and len(cdi_12m):
        cdi = cdi_12m.reindex(df["data_base"], method="ffill").to_numpy()
        out["custo_captacao_pct_cdi"] = custo / cdi
    # crédito
    out["credito_cresc_12m"] = df["carteira"] / g["carteira"].shift(4) - 1
    out["carteira_ativo"] = df["carteira"] / df["ativo_total"]
    out["npl"] = df["npl_saldo"] / df["carteira_risco"]
    out["inad_90d"] = df["inad_90d"]
    out["cobertura"] = df["provisao_estoque"].abs() / df["npl_saldo"]
    # formação de inadimplência (estimada): Δ saldo problemático + baixas; baixas = despesa − Δ estoque de provisão
    baixas = -df["provisao_despesa_tri"] - (df["provisao_estoque"].abs() - g["provisao_estoque"].shift(1).abs())
    out["baixas_tri"] = baixas
    form = (df["npl_saldo"] - g["npl_saldo"].shift(1) + baixas) / g["carteira_risco"].shift(1)
    mesmo = df["regime_contabil"].eq(g["regime_contabil"].shift(1))
    out["formacao_npl_tri"] = form.where(mesmo)
    out["formacao_npl_12m"] = out.groupby("cnpj")["formacao_npl_tri"].transform(
        lambda s: s.rolling(4, min_periods=4).sum())
    # regime dos indicadores que mudam de definição com a 4.966
    out["regime"] = df["regime_contabil"]
    return out


INDICADORES_COM_QUEBRA = {"npl", "cobertura", "formacao_npl_12m", "custo_do_risco", "credito_cresc_12m", "eficiencia",
                          "servicos_receita",
                          "custo_captacao", "custo_captacao_pct_cdi", "margem_financeira"}


def modalidades(ifd: pd.DataFrame) -> pd.DataFrame:
    """Relatórios 11 (PF) e 13 (PJ): saldo e atraso > 15 dias por modalidade, concentração e crescimento."""
    r = ultimas_versoes(ifd[ifd["relatorio"].isin(["11", "13"]) & ifd["grupo"].fillna("").ne("")])
    if not len(r):
        return pd.DataFrame()
    r = r.assign(col=r["coluna"].str.lower())
    tot = r[r["col"].eq("total")].groupby(["cnpj", "periodo", "relatorio", "grupo"])["valor"].sum()
    venc = r[r["col"].str.startswith("vencido a partir de 15")].groupby(
        ["cnpj", "periodo", "relatorio", "grupo"])["valor"].sum()
    m = pd.concat([tot.rename("saldo"), venc.rename("vencido_15d")], axis=1).reset_index()
    m["publico"] = m["relatorio"].map({"11": "PF", "13": "PJ"})
    m["participacao"] = m["saldo"] / m.groupby(["cnpj", "periodo"])["saldo"].transform("sum")
    m = m.sort_values("periodo")
    m["cresc_12m"] = m["saldo"] / m.groupby(["cnpj", "relatorio", "grupo"])["saldo"].shift(4) - 1
    return m


def resumo_modalidades(m: pd.DataFrame, limiar_part: float = 0.05) -> pd.DataFrame:
    """Por (cnpj, periodo): maior modalidade, concentração (HHI), atraso 15d PF/PJ e a modalidade relevante que
    mais cresce. Alerta de concentração: modalidade com > 10% da carteira crescendo mais que o dobro da
    carteira E mais de 25 p.p. acima dela (base mínima 5%)."""
    if not len(m):
        return pd.DataFrame()
    totais = m.groupby(["cnpj", "periodo"])["saldo"].sum()
    cresc_tot = totais.groupby(level=0).pct_change(4)
    linhas = []
    for (cnpj, per), g in m.groupby(["cnpj", "periodo"]):
        tot = g["saldo"].sum()
        maior = g.loc[g["saldo"].idxmax()]
        d = {"cnpj": cnpj, "periodo": per, "maior_modalidade": f"{maior['publico']} · {maior['grupo']}",
             "maior_modalidade_part": maior["participacao"], "hhi_modalidades": float((g["participacao"] ** 2).sum()),
             "part_pf": g.loc[g["publico"] == "PF", "saldo"].sum() / tot if tot else np.nan}
        for pub in ("PF", "PJ"):
            x = g[g["publico"] == pub]
            d[f"atraso_15d_{pub.lower()}"] = x["vencido_15d"].sum() / x["saldo"].sum() if x["saldo"].sum() else np.nan
        rel = g[(g["participacao"] >= limiar_part) & g["cresc_12m"].notna()]
        d["alerta_concentracao"] = False
        if len(rel):
            rapida = rel.loc[rel["cresc_12m"].idxmax()]
            d["modalidade_mais_cresce"] = f"{rapida['publico']} · {rapida['grupo']}"
            d["modalidade_mais_cresce_12m"] = rapida["cresc_12m"]
            ct = cresc_tot.get((cnpj, per), np.nan)
            base = max(ct, 0.05) if not pd.isna(ct) else 0.05
            d["alerta_concentracao"] = bool(rapida["participacao"] > 0.10
                                            and rapida["cresc_12m"] > max(2 * base, base + 0.25))
        linhas.append(d)
    return pd.DataFrame(linhas).sort_values(["cnpj", "periodo"]).reset_index(drop=True)


# ------------------------------------------------------------------ valuation
def pvp_justo(roe: float, g: float, ke: float) -> float:
    """P/VP justificado (Gordon): (ROE − g) / (Ke − g). Sem sentido se Ke ≤ g."""
    if ke <= g or any(pd.isna(x) for x in (roe, g, ke)):
        return float("nan")
    return (roe - g) / (ke - g)


def retorno_implicito(roe: float, pvp: float, payout: float, g: float) -> float:
    """Retorno anual implícito para quem compra hoje: rendimento do lucro × payout + crescimento.
    (ROE / P/VP = lucro sobre o preço; a parte retida cresce o patrimônio a g.)"""
    if not pvp or pd.isna(pvp) or pvp <= 0:
        return float("nan")
    return roe / pvp * payout + g


def ke_nominal(juro_real_longo: float, ipca_esperado: float, premio: float) -> float:
    """Custo de capital nominal = (1 + juro real longo) × (1 + IPCA esperado) − 1 + prêmio de ações."""
    return (1 + juro_real_longo) * (1 + ipca_esperado) - 1 + premio


def subgrupo_corrigido(perfil: str, part_pf: float | None, carteira_ativo: float | None,
                       cfg: dict[str, Any]) -> str:
    """Banco grande que não vive de crédito de varejo vira 'grande de atacado' (ex.: BTG): pouca pessoa física
    na carteira OU carteira de crédito pequena perto do ativo (banco de investimento/tesouraria)."""
    b = cfg.get("bancos", {})
    if perfil != "grande de varejo":
        return perfil
    pouca_pf = part_pf is not None and not pd.isna(part_pf) and part_pf < b.get("varejo_min_pf", 0.35)
    pouco_credito = carteira_ativo is not None and not pd.isna(carteira_ativo) and \
        carteira_ativo < b.get("varejo_min_carteira_ativo", 0.32)
    return "grande de atacado" if pouca_pf or pouco_credito else perfil
