"""Descoberta automática do universo — sem lista fixa de tickers.

1. Cadastro CVM: companhias ativas cujo setor bate com `universo.setores_cvm_candidatos`.
2. Site da B3: só as listadas; confirma o setor pela classificação oficial e pega as classes (ON/PN/units).
3. COTAHIST: classes negociadas nos últimos 63 pregões; a mais líquida representa a empresa.
4. Bancos: subgrupo (estatal / grande / médio-nicho) e holding de banco.
   Transmissão: % de ativos de transmissão estimado pela DFP (ANEEL indisponível → ver docs).
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

import pandas as pd

from vellus.config import carregar
from vellus.fontes import b3, cvm

RE_TICKER = re.compile(r"^[A-Z]{4}(3|4|5|6|7|8|11)$")
RE_ATIVO_CONTRATO = (
    r"ativos? (?:de |da )?contrat|ativo contratual|ativos? (?:de |da )concess[aã]o$|"
    r"ativos? da concess[aã]o(?! - financ)"
)


def candidatos(cad: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    linhas = []
    for setor, padroes in cfg["universo"]["setores_cvm_candidatos"].items():
        m = cad["setor_cvm"].str.contains("|".join(padroes), regex=True) & cad["situacao"].str.upper().eq("ATIVO")
        linhas.append(cad[m].assign(setor_candidato=setor))
    return pd.concat(linhas, ignore_index=True)


def classificar_b3(cand: pd.DataFrame, listadas: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """Junta com o site da B3, busca classificação setorial e classes. Descarta o que não é listado."""
    df = cand.merge(listadas[["codigo_cvm", "emissor", "nome_pregao", "tipo_bdr"]], on="codigo_cvm")
    det = pd.DataFrame([b3.detalhe(c) for c in df["codigo_cvm"]])
    df = df.merge(det, on="codigo_cvm")
    cls = cfg["universo"]["classificacao_b3"]

    def setor(r: pd.Series) -> str | None:
        c = r["classificacao_b3"]
        holding = r["setor_cvm"].startswith("Emp. Adm. Part")
        if r["setor_candidato"] == "bancos":
            if cls["bancos"] in c:
                return "holding_banco" if holding else "bancos"
            if cls["holdings_banco"] in c and holding:
                return "holding_banco"
            return None
        if r["setor_candidato"] == "transmissao" and cls["transmissao"] in c:
            return "energia"  # vira transmissão (ou sai) depois da análise da DFP
        return None

    df["setor"] = df.apply(setor, axis=1)
    if cfg["universo"]["excluir_bdrs"]:
        df = df[~df["bdr"] & df["tipo_bdr"].fillna("").eq("")]
    return df[df["setor"].notna()].reset_index(drop=True)


def liquidez(cot: pd.DataFrame, dias: int = 63) -> pd.DataFrame:
    """Volume financeiro médio (21 e 63 pregões) e último negócio, por ticker."""
    if not len(cot):
        return pd.DataFrame(columns=["ticker", "vol_21d", "vol_63d", "ultimo_negocio"])
    datas = sorted(cot["data"].unique())
    ult63, ult21 = set(datas[-dias:]), set(datas[-21:])
    g63 = cot[cot["data"].isin(ult63)].groupby("ticker")
    out = pd.DataFrame(
        {"vol_63d": g63["volume"].sum() / len(ult63), "ultimo_negocio": cot.groupby("ticker")["data"].max()}
    )
    out["vol_21d"] = cot[cot["data"].isin(ult21)].groupby("ticker")["volume"].sum() / len(ult21)
    return out.fillna({"vol_21d": 0, "vol_63d": 0}).reset_index()


def escolher_classes(df: pd.DataFrame, liq: pd.DataFrame, fca: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """Para cada empresa: classes negociadas e a mais líquida como representante."""
    liq = liq.set_index("ticker")
    limite = pd.Timestamp(dt.date.today() - dt.timedelta(days=cfg["universo"]["dias_sem_negocio_deslistada"]))
    rep, outras, vols = [], [], []
    for _, r in df.iterrows():
        codigos = set(r["codigos"]) | set(fca.loc[fca["cnpj"] == r["cnpj"], "ticker"])
        validos = [
            t for t in codigos if RE_TICKER.match(t) and t in liq.index and liq.loc[t, "ultimo_negocio"] >= limite
        ]
        validos.sort(key=lambda t: -liq.loc[t, "vol_63d"])
        rep.append(validos[0] if validos else None)
        outras.append(validos[1:])
        vols.append(liq.loc[validos[0], "vol_21d"] if validos else 0.0)
    return df.assign(ticker=rep, outras_classes=outras, vol_21d=vols)


def perfil_transmissao(cnpjs: set[str], ano: int) -> pd.DataFrame:
    """Estimativa do peso de transmissão pela DFP mais recente (sem ANEEL):
    (ativo de contrato de concessão + participações em coligadas) / (ativo total − caixa e aplicações)."""
    d = pd.DataFrame()
    for a in (ano, ano - 1):
        d = cvm.demonstracoes("DFP", a, cnpjs)
        if len(d) and d["cnpj"].nunique() >= len(cnpjs) * 0.7:
            break
    if not len(d):
        return pd.DataFrame(columns=["cnpj", "ativo_contrato_pct", "pct_transmissao"])
    d = d[d["ordem"] == "atual"]
    d = d[d["versao"] == d.groupby(["cnpj", "dt_refer"])["versao"].transform("max")]
    d = d[d["dt_refer"] == d.groupby("cnpj")["dt_refer"].transform("max")]
    linhas = []
    for cnpj, g in d[d["demonstrativo"] == "BPA"].groupby("cnpj"):
        at = g.loc[g["conta"] == "1", "valor"].sum()
        caixa = g.loc[g["conta"].isin(["1.01.01", "1.01.02"]), "valor"].sum()
        desc = g["descricao"].str.lower()
        ca = g.loc[desc.str.contains(RE_ATIVO_CONTRATO, regex=True) & ~desc.str.contains("financeir"), "valor"].sum()
        part = g.loc[
            g["conta"].str.fullmatch(r"1\.02\.0[23](\.0\d)?") & desc.str.contains(r"participa|coligad|controlad|joint"),
            "valor",
        ].sum()
        base = at - caixa
        linhas.append(
            {
                "cnpj": cnpj,
                "dfp_referencia": g["dt_refer"].max(),
                "ativo_contrato_pct": ca / at if at else None,
                "pct_transmissao": min(1.0, (ca + part) / base) if base > 0 else None,
            }
        )
    return pd.DataFrame(linhas)


def subgrupo_banco(r: pd.Series, ativo_total: float | None, cfg: dict[str, Any]) -> str:
    if r["setor"] == "holding_banco":
        return "holding de banco"
    if str(r["controle"]).upper().startswith("ESTATAL"):
        return "público/estadual"
    if ativo_total and ativo_total >= cfg["universo"]["bancos_grande_ativo_min"]:
        return "grande de varejo"
    return "médio/nicho"


def descobrir(cot: pd.DataFrame, ativos_bancos: dict[str, float] | None = None) -> pd.DataFrame:
    """Universo do dia. `cot`: COTAHIST recente (≥ 63 pregões). `ativos_bancos`: CNPJ → ativo total (IF.data)."""
    cfg = carregar()
    cad = cvm.cadastro()
    df = classificar_b3(candidatos(cad, cfg), b3.empresas_listadas(), cfg)
    df = escolher_classes(df, liquidez(cot), cvm.valores_mobiliarios(), cfg)
    df["motivo_fora"] = ""
    df.loc[df["ticker"].isna(), "motivo_fora"] = "sem negócios recentes (deslistada ou ilíquida)"

    # Transmissão
    ene = df["setor"] == "energia"
    perf = perfil_transmissao(set(df.loc[ene, "cnpj"]), dt.date.today().year - 1)
    df = df.merge(perf, on="cnpj", how="left")
    minimo = cfg["universo"]["transmissao_min_ativo_contrato"]
    eh_trans = ene & (df["ativo_contrato_pct"].fillna(0) >= minimo)
    df.loc[eh_trans, "setor"] = "transmissao"
    df.loc[ene & ~eh_trans, "motivo_fora"] = "energia sem transmissão relevante"
    df.loc[ene & ~eh_trans, "setor"] = "energia_outros"
    pure = cfg["universo"]["pure_play_transmissao"]
    df["perfil"] = ""
    df.loc[eh_trans, "perfil"] = df.loc[eh_trans, "pct_transmissao"].map(
        lambda p: "pure play" if p is not None and p >= pure else "misto"
    )

    # Bancos
    banc = df["setor"].isin(["bancos", "holding_banco"])
    ativos_bancos = ativos_bancos or {}
    df.loc[banc, "perfil"] = df[banc].apply(lambda r: subgrupo_banco(r, ativos_bancos.get(r["cnpj"]), cfg), axis=1)

    # Situação especial (RJ, liquidação, intervenção) — vira filtro de exclusão na pontuação
    df["situacao_especial"] = df["situacao_emissor"].str.contains(
        r"RECUPERA|LIQUIDA|INTERVEN|FAL[EÊ]NCIA|REGIME ESPECIAL", case=False, regex=True
    )
    df["data_divulgacao"] = pd.Timestamp(dt.date.today())
    df["data_universo"] = pd.Timestamp(dt.date.today())
    colunas = [
        "data_universo",
        "setor",
        "perfil",
        "ticker",
        "outras_classes",
        "vol_21d",
        "cnpj",
        "codigo_cvm",
        "nome",
        "nome_pregao",
        "emissor",
        "setor_cvm",
        "classificacao_b3",
        "controle",
        "situacao_emissor",
        "situacao_especial",
        "ativo_contrato_pct",
        "pct_transmissao",
        "motivo_fora",
        "site_ri",
        "data_divulgacao",
    ]
    return df[[c for c in colunas if c in df.columns]].sort_values(["setor", "vol_21d"], ascending=[True, False])
