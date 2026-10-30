"""
FONTE: mercado (Yahoo Finance, via yfinance)

Preço, valor de mercado, volume, dividendos e 6 anos de cotações diárias de cada ação.
Os fundamentos (lucro, dívida, PL...) vêm da CVM; daqui sai só o que é de mercado.
"""

import pandas as pd


def _num(x):
    try:
        x = float(x)
        return None if x != x else x
    except (TypeError, ValueError):
        return None


def dados_mercado(ticker, anos=6):
    """Cotações e dados de mercado de uma ação da B3."""
    import yfinance as yf

    t = yf.Ticker(ticker + ".SA")
    hist = t.history(period=f"{anos}y", auto_adjust=False, actions=True)
    if hist is None or hist.empty or hist["Close"].dropna().empty:
        raise ValueError("sem cotações (pode ter saído da bolsa ou mudado de código)")
    hist.index = pd.to_datetime(hist.index).tz_localize(None).normalize()
    try:
        info = t.info or {}
    except Exception:
        info = {}
    preco = float(hist["Close"].dropna().iloc[-1])
    mcap = _num(info.get("marketCap"))
    return {
        "nome": info.get("longName") or info.get("shortName") or ticker,
        "preco": preco,
        "market_cap": mcap,
        # Quantidade de ações "equivalente ao ticker" (funciona também para units, como SANB11)
        "acoes_implicitas": mcap / preco if mcap and preco else None,
        "fech": hist["Close"].dropna(),
        "fech_aj": hist["Adj Close"].dropna() if "Adj Close" in hist else hist["Close"].dropna(),
        "volume": hist["Volume"].fillna(0),
        "dividendos": hist["Dividends"][hist["Dividends"] > 0] if "Dividends" in hist else pd.Series(dtype=float),
        "roe_yahoo": _num(info.get("returnOnEquity")),
    }


def liquidez_media(m, dias=63):
    """Volume financeiro médio diário (R$) dos últimos ~3 meses."""
    f = (m["fech"] * m["volume"]).dropna().iloc[-dias:]
    return float(f.mean()) if len(f) else None


def dividend_yield(m, data=None):
    """Dividendos pagos nos 12 meses até `data`, divididos pelo preço nessa data."""
    data = pd.Timestamp(data) if data is not None else m["fech"].index[-1]
    div = m["dividendos"]
    if div is None or not len(div):
        soma = 0.0
    else:
        div.index = pd.to_datetime(div.index)
        soma = float(div[(div.index > data - pd.Timedelta(days=365)) & (div.index <= data)].sum())
    preco = preco_em(m["fech"], data)
    return soma / preco if preco else None


def preco_em(serie, data):
    """Último preço disponível até a data."""
    s = serie[serie.index <= pd.Timestamp(data)]
    return float(s.iloc[-1]) if len(s) else None


def variacao_dia(m):
    f = m["fech"]
    return float(f.iloc[-1] / f.iloc[-2] - 1) if len(f) >= 2 else None
