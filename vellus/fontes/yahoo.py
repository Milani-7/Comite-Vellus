"""FONTE: Yahoo Finance (API de gráfico, gratuita, sem chave).

Uso: (1) preço intradiário do vigia (atraso ~15 min); (2) reconciliação de preço e proventos com a B3;
(3) índices de referência (Ibovespa ^BVSP). Nunca é a fonte oficial: a B3 é.
"""

from __future__ import annotations

import pandas as pd

from vellus.fontes.base import Verificacao, get, medir

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{simbolo}"


def simbolo(ticker: str) -> str:
    return ticker if ticker.startswith("^") else f"{ticker}.SA"


def historico(ticker: str, periodo: str = "1y", intervalo: str = "1d") -> tuple[pd.DataFrame, pd.Series]:
    """(cotações, dividendos). Cotações: data, fechamento, fechamento ajustado, volume."""
    r = get(
        URL.format(simbolo=simbolo(ticker)),
        params={"range": periodo, "interval": intervalo, "events": "div"},
        timeout=30,
    )
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    idx = pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert("America/Sao_Paulo")
    q = res["indicators"]["quote"][0]
    aj = res["indicators"].get("adjclose", [{}])[0].get("adjclose")
    df = pd.DataFrame({"fechamento": q["close"], "volume": q["volume"], "fech_ajustado": aj}, index=idx)
    divs = res.get("events", {}).get("dividends", {})
    div = pd.Series({pd.to_datetime(int(k), unit="s"): v["amount"] for k, v in divs.items()}, dtype=float)
    return df.dropna(subset=["fechamento"]), div.sort_index()


def preco_agora(ticker: str) -> dict:
    """Último preço e fechamento anterior (para a queda intradiária do vigia)."""
    r = get(URL.format(simbolo=simbolo(ticker)), params={"range": "1d", "interval": "5m"}, timeout=20)
    r.raise_for_status()
    m = r.json()["chart"]["result"][0]["meta"]
    return {
        "ticker": ticker,
        "preco": m.get("regularMarketPrice"),
        "anterior": m.get("chartPreviousClose"),
        "hora": pd.to_datetime(m.get("regularMarketTime"), unit="s", utc=True),
    }


def verificar() -> list[Verificacao]:
    def v(x: Verificacao) -> None:
        df, div = historico("ITUB4", "10y")
        ib, _ = historico("^BVSP", "5d")
        p = preco_agora("ITUB4")
        x.colunas, x.linhas = list(df.columns), len(df)
        x.historico_desde = str(df.index.min().date())
        x.ultimo_dado = str(df.index.max().date())
        x.uso += f" · ITUB4 agora R$ {p['preco']:.2f}; {len(div)} proventos em 10 anos; Ibovespa ok ({len(ib)} dias)"

    return [medir("Yahoo Finance", "intradiário do vigia, reconciliação, Ibovespa", URL, "~15 min (intradiário)", v)]
