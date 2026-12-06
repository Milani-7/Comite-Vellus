"""Carteira: transações (via Telegram), teses, gatilhos e watchlist — guardadas cifradas no branch `vigia`.

Posição, preço médio e proventos são CALCULADOS a partir das transações (nada é digitado duas vezes):
- preço médio: custo de compra (com custos) / quantidade; venda não muda o preço médio;
- proventos: quantidade em carteira na data-com × valor por ação da B3 (JCP com 15% de IR), creditados na data-com.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.carteira import cofre

TABELA = "carteira"


@dataclass
class Carteira:
    transacoes: list[dict[str, Any]] = field(default_factory=list)  # data, tipo, ticker, quantidade, preco, custos
    teses: dict[str, str] = field(default_factory=dict)
    gatilhos: dict[str, list[str]] = field(default_factory=dict)
    watchlist: list[str] = field(default_factory=list)

    def tickers(self) -> list[str]:
        p = posicoes(self)
        return list(p["ticker"]) if len(p) else []

    def tese_por_ticker(self) -> dict[str, str]:
        return {t: self.teses.get(t, "") for t in self.tickers()}


def carregar(arm: Armazem) -> Carteira:
    d = cofre.ler(arm, TABELA, {})
    return Carteira(**{k: v for k, v in d.items() if k in Carteira.__dataclass_fields__})


def salvar(arm: Armazem, c: Carteira) -> None:
    cofre.gravar(arm, TABELA, asdict(c))


def transacoes_df(c: Carteira) -> pd.DataFrame:
    cols = ["data", "tipo", "ticker", "quantidade", "preco", "custos"]
    df = pd.DataFrame(c.transacoes, columns=cols)
    if not len(df):
        return df
    df["data"] = pd.to_datetime(df["data"])
    df["custos"] = df["custos"].fillna(0.0)
    return df.sort_values("data", kind="stable").reset_index(drop=True)


def posicoes(c: Carteira, ate: pd.Timestamp | None = None) -> pd.DataFrame:
    """ticker, quantidade, preco_medio, custo_total, data_entrada (primeira compra da posição atual),
    lucro_realizado (vendas: (preço − médio) × quantidade − custos)."""
    tr = transacoes_df(c)
    if ate is not None and len(tr):
        tr = tr[tr["data"] <= ate]
    pos: dict[str, dict[str, Any]] = {}
    for t in tr.itertuples(index=False):
        p = pos.setdefault(t.ticker, {"quantidade": 0.0, "preco_medio": 0.0, "data_entrada": t.data,
                                      "lucro_realizado": 0.0})
        if t.tipo == "compra":
            if p["quantidade"] <= 0:
                p["data_entrada"] = t.data
            nq = p["quantidade"] + t.quantidade
            p["preco_medio"] = (p["quantidade"] * p["preco_medio"] + t.quantidade * t.preco + t.custos) / nq
            p["quantidade"] = nq
        else:
            q = min(t.quantidade, p["quantidade"])
            p["lucro_realizado"] += (t.preco - p["preco_medio"]) * q - t.custos
            p["quantidade"] -= q
    linhas = [{"ticker": k, **v, "custo_total": v["quantidade"] * v["preco_medio"]}
              for k, v in pos.items() if v["quantidade"] > 0]
    return pd.DataFrame(linhas, columns=["ticker", "quantidade", "preco_medio", "data_entrada", "lucro_realizado",
                                         "custo_total"])


def quantidade_em(c: Carteira, ticker: str, data: pd.Timestamp) -> float:
    p = posicoes(c, data)
    q = p.loc[p["ticker"] == ticker, "quantidade"]
    return float(q.iloc[0]) if len(q) else 0.0


def vendas_no_mes(c: Carteira, data: pd.Timestamp) -> float:
    """Total vendido (R$) no mês de `data`: base da isenção de IR de R$ 20 mil/mês em ações."""
    tr = transacoes_df(c)
    if not len(tr):
        return 0.0
    v = tr[(tr["tipo"] == "venda") & (tr["data"].dt.to_period("M") == pd.Timestamp(data).to_period("M"))]
    return float((v["quantidade"] * v["preco"]).sum())
