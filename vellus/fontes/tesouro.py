"""FONTE: Tesouro Transparente — preços e taxas do Tesouro Direto (inclui NTN-B = Tesouro IPCA+).

Usado para o juro real longo (Ke) e para o spread de dividend yield sobre a NTN-B (transmissão).
Point-in-time: coluna `Data Base`.
"""

from __future__ import annotations

import pandas as pd

from vellus.fontes.base import Verificacao, baixar, medir

URL = (
    "https://www.tesourotransparente.gov.br/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/resource/"
    "796d2059-14e9-44e3-80c9-2d9e30b405c1/download/PrecoTaxaTesouroDireto.csv"
)
NTNB = ("Tesouro IPCA+", "Tesouro IPCA+ com Juros Semestrais")


def taxas(somente_ntnb: bool = True) -> pd.DataFrame:
    caminho, _ = baixar(URL, "tesouro_precotaxa.csv", max_idade_h=12)
    df = pd.read_csv(caminho, sep=";", decimal=",", dtype={"Tipo Titulo": str})
    df = df.rename(
        columns={
            "Tipo Titulo": "titulo",
            "Data Vencimento": "vencimento",
            "Data Base": "data",
            "Taxa Compra Manha": "taxa_compra",
            "Taxa Venda Manha": "taxa_venda",
            "PU Base Manha": "pu",
        }
    )
    df["vencimento"] = pd.to_datetime(df["vencimento"], dayfirst=True)
    df["data"] = pd.to_datetime(df["data"], dayfirst=True)
    if somente_ntnb:
        df = df[df["titulo"].isin(NTNB)]
    df["taxa_compra"] = df["taxa_compra"] / 100
    df["taxa_venda"] = df["taxa_venda"] / 100
    df["prazo_anos"] = (df["vencimento"] - df["data"]).dt.days / 365.25
    df["data_divulgacao"] = df["data"]
    return df[["titulo", "vencimento", "data", "taxa_compra", "taxa_venda", "pu", "prazo_anos", "data_divulgacao"]]


def verificar() -> list[Verificacao]:
    def v(x: Verificacao) -> None:
        df = taxas()
        x.colunas, x.linhas = list(df.columns), len(df)
        x.historico_desde = str(df["data"].min().date())
        x.ultimo_dado = str(df["data"].max().date())
        ult = df[df["data"] == df["data"].max()].sort_values("vencimento")
        longa = ult.iloc[-1]
        x.uso += f" · NTN-B mais longa ({longa['vencimento']:%Y}): {longa['taxa_compra']:.2%} a.a. real"
        if not 0.0 < longa["taxa_compra"] < 0.2:
            x.detalhe = "taxa real fora do esperado"

    return [medir("Tesouro · NTN-B", "juro real (Ke) e spread DY − NTN-B", URL, "diária (D+0)", v)]
