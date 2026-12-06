"""FONTES do setor elétrico: ONS (dados abertos, acessível) e ANEEL (RAP; bloqueia acesso de fora do Brasil?).

ONS: linhas de transmissão por agente proprietário (km, tensão, entrada em operação) e indisponibilidade
das funções de transmissão (proxy de parcela variável). ANEEL: RAP por concessão — testado também no runner.
"""

from __future__ import annotations

import pandas as pd

from vellus.fontes.base import Verificacao, get, medir

ONS_LINHAS = "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/linha_transmissao/LINHA_TRANSMISSAO.parquet"
ONS_CKAN = "https://dados.ons.org.br/api/3/action/package_show?id={id}"
ANEEL_CKAN = "https://dadosabertos.aneel.gov.br/api/3/action/package_search"


def ons_linhas() -> pd.DataFrame:
    df = pd.read_parquet(ONS_LINHAS)
    out = pd.DataFrame(
        {
            "agente": df["nom_agenteproprietario"].str.strip(),
            "linha": df["nom_linhadetransmissao"].str.strip(),
            "codigo": df["cod_equipamento"].str.strip(),
            "tensao_kv": df["val_niveltensao_kv"],
            "km": df["val_comprimento"],
            "rede": df["nom_tipoderede"].str.strip(),
            "entrada_operacao": pd.to_datetime(df["dat_entradaoperacao"], errors="coerce"),
            "desativacao": pd.to_datetime(df["dat_desativacao"], errors="coerce"),
            "prevista": pd.to_datetime(df["dat_prevista"], errors="coerce"),
        }
    )
    out["data_divulgacao"] = out["entrada_operacao"].fillna(pd.Timestamp.today().normalize())
    return out


def ons_arquivos(dataset: str) -> list[str]:
    r = get(ONS_CKAN.format(id=dataset))
    r.raise_for_status()
    return [x["url"] for x in r.json()["result"]["resources"] if x["format"].upper() == "PARQUET"]


def aneel_buscar(termo: str) -> list[dict]:
    r = get(ANEEL_CKAN, params={"q": termo, "rows": 50}, timeout=40, tentativas=2)
    r.raise_for_status()
    return r.json()["result"]["results"]


def verificar() -> list[Verificacao]:
    out = []

    def v_ons(x: Verificacao) -> None:
        df = ons_linhas()
        x.colunas, x.linhas = list(df.columns), len(df)
        x.ultimo_dado = str(df["entrada_operacao"].max().date())
        x.historico_desde = str(df["entrada_operacao"].min().date())
        top = df.groupby("agente")["km"].sum().sort_values(ascending=False).head(5)
        x.uso += " · maiores (km): " + ", ".join(f"{a} {k:,.0f}" for a, k in top.items())
        disp = ons_arquivos("ind_disponibilidade_ft_trlt")
        x.uso += f" · disponibilidade FT: {len(disp)} arquivos anuais"

    out.append(
        medir(
            "ONS · transmissão",
            "linhas por agente, entrada em operação, disponibilidade (≈ parcela variável)",
            ONS_LINHAS,
            "mensal",
            v_ons,
        )
    )

    def v_aneel(x: Verificacao) -> None:
        res = aneel_buscar("receita anual permitida transmissão")
        x.linhas = len(res)
        x.colunas = [r["name"] for r in res[:10]]
        if not res:
            x.detalhe = "acessível, mas a busca por RAP não retornou conjuntos"

    out.append(
        medir(
            "ANEEL · dados abertos",
            "RAP por concessão, reajustes, vencimentos, leilões",
            ANEEL_CKAN,
            "anual (reajuste em julho)",
            v_aneel,
        )
    )
    return out
