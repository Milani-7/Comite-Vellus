"""Preços e indicadores de mercado, point-in-time.

- Série contínua por empresa e CLASSE de ação: liga códigos renomeados (ex.: ELET3 → AXIA3, TRPL4 → ISAE4) pelo
  histórico de tickers da CVM (mesmo CNPJ, mesma classe: o código antigo para quando o novo começa).
- Ajuste de desdobramento/grupamento/bonificação pelos eventos oficiais da B3, CONFERIDOS contra o salto real do
  preço na data ex (o formato do fator na B3 é ambíguo; o robô escolhe a leitura que bate com o mercado).
- Retorno total = preço ajustado + proventos reinvestidos na data ex (dia útil seguinte à data-com).
- Valor de mercado = Σ (ações da classe × preço da classe), ações pela CVM (escala calibrada pela B3).
"""

from __future__ import annotations

import itertools
import math
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from vellus.armazenamento.armazem import Armazem

CLASSE = {"3": "ON", "4": "PN", "5": "PN", "6": "PN", "7": "PN", "8": "PN", "11": "UNT"}
# rótulo dos proventos na B3 por sufixo do ticker (o primeiro que existir)
CLASSE_PROVENTO = {"3": ["ON"], "4": ["PN", "PNA"], "5": ["PNA", "PN"], "6": ["PNB", "PN"], "7": ["PNC", "PN"],
                   "8": ["PND", "PN"], "11": ["UNT"]}
RAZOES = sorted({r for b in (2, 3, 4, 5, 8, 10, 20, 25, 50, 100) for r in (b, 1 / b)})
ALERTA_SALTO_DIAS = 400  # saltos sem explicação mais antigos que isso não afetam os indicadores atuais


def classe_do_ticker(ticker: str) -> str:
    m = re.match(r"^[A-Z]{4}(\d{1,2})$", ticker or "")
    return CLASSE.get(m.group(1), "?") if m else "?"


@dataclass
class Precos:
    """Carrega uma vez as tabelas de mercado do armazém e responde perguntas até a data `ate`."""

    arm: Armazem
    ate: pd.Timestamp

    def __post_init__(self) -> None:
        self.cot = self.arm.sql("select ticker, data, fechamento, volume, isin from cotacoes where data <= ?",
                                [self.ate])
        self.tick = self.arm.ler("tickers_cvm")
        prov = self.arm.ler("proventos")
        self.prov = prov[prov["data_divulgacao"] <= self.ate] if len(prov) else prov
        ev = self.arm.ler("eventos_acoes")
        self.eventos = ev[ev["data_divulgacao"] <= self.ate] if len(ev) else ev
        self.alertas: list[str] = []
        self._cache: dict[str, pd.DataFrame] = {}

    # ---------------------------------------------------------------- séries
    def cadeia(self, ticker: str, cnpj: str) -> list[str]:
        """Códigos da mesma empresa e classe que antecederam `ticker` (renomeações)."""
        sufixo = re.sub(r"^[A-Z]{4}", "", ticker)
        todos = set(self.tick.loc[self.tick["cnpj"] == cnpj, "ticker"]) if len(self.tick) else set()
        cands = [t for t in todos if re.sub(r"^[A-Z]{4}", "", t) == sufixo and t != ticker]
        datas = self.cot[self.cot["ticker"].isin(cands + [ticker])].groupby("ticker")["data"].agg(["min", "max"])
        if ticker not in datas.index:
            return [ticker]
        cadeia, inicio = [ticker], datas.loc[ticker, "min"]
        while True:
            ant = datas[(datas["max"] < inicio) & (datas["max"] >= inicio - pd.Timedelta(days=15))
                        & ~datas.index.isin(cadeia)]
            if not len(ant):
                return cadeia
            t = ant["max"].idxmax()
            cadeia.append(t)
            inicio = datas.loc[t, "min"]

    def bruta(self, ticker: str, cnpj: str) -> pd.DataFrame:
        """Fechamento e volume diários, emendando códigos antigos da mesma classe."""
        chave = f"{cnpj}:{ticker}"
        if chave not in self._cache:
            cad = self.cadeia(ticker, cnpj)
            df = self.cot[self.cot["ticker"].isin(cad) & (self.cot["fechamento"] > 0)].sort_values("data")
            df = df.drop_duplicates("data", keep="last").set_index("data")
            self._cache[chave] = df[["ticker", "fechamento", "volume", "isin"]]
        return self._cache[chave]

    def fatores_split(self, df: pd.DataFrame) -> pd.Series:
        """Fator acumulado para trazer preços antigos à base de ações de hoje (preço_ajustado = preço × fator).

        1. Eventos oficiais da B3 (desdobramento, grupamento, bonificação). Eventos na mesma data são combinados
           (ex.: grupamento 100:1 + desdobramento 1:199). O fator da B3 tem formatos ambíguos (% ou razão): vale a
           leitura que bate com o salto real do preço na data ex (tolerância de 25%).
        2. Salto de preço de um dia para o outro numa razão "redonda" (2, 3, 4, 5, 10...) sem evento oficial:
           desdobramento inferido pelo preço — aplicado e registrado como alerta (a B3 nem sempre lista
           eventos de códigos antigos, ex.: TRPL4 em 2019)."""
        fator = pd.Series(1.0, index=df.index)
        if not len(df):
            return fator
        usados: set[pd.Timestamp] = set()
        ev = self.eventos.iloc[0:0] if not len(self.eventos) else self.eventos[
            self.eventos["isin"].isin(set(df["isin"])) & self.eventos["tipo"].str.contains("DESDOBR|GRUPAM|BONIF")]
        for data_com, grupo in ev.groupby("data_com"):
            depois = df.index[df.index > data_com]
            antes = df.index[df.index <= data_com]
            if not len(depois) or not len(antes):
                continue
            obs = df.at[antes[-1], "fechamento"] / df.at[depois[0], "fechamento"]  # quanto o preço "caiu"
            leituras = [[1 + f / 100, f, 1 / f if f else math.nan, 1 / (1 + f / 100)] for f in grupo["fator"]]
            combos = [math.prod(c) for c in itertools.product(*leituras)]
            melhor = min(combos, key=lambda c: abs(math.log(c / obs)) if c and c > 0 else 9e9)
            if abs(math.log(melhor / obs)) > math.log(1.25):
                self.alertas.append(f"{df['ticker'].iloc[-1]}: evento {'+'.join(grupo['tipo'])} em "
                                    f"{data_com:%d/%m/%Y} (fator {list(grupo['fator'])}) não bate com o preço "
                                    f"(salto observado {obs:.2f}x) — ignorado")
                continue
            fator.loc[antes] /= melhor
            usados.add(depois[0])
        # desdobramentos/grupamentos que a B3 não listou
        f = df["fechamento"]
        salto = f.shift(1) / f
        for d in salto.index[(salto > 1.4) | (salto < 1 / 1.4)]:
            if any(abs((d - u).days) <= 5 for u in usados):
                continue
            i = df.index.get_loc(d)
            antes_, depois_ = f.iloc[max(0, i - 5):i], f.iloc[i:i + 6]
            if len(antes_) < 3 or len(depois_) < 3 or antes_.max() / antes_.min() > 1.15 \
                    or depois_.max() / depois_.min() > 1.15:
                continue  # nível novo precisa se sustentar dos dois lados (senão é só papel ilíquido oscilando)
            obs = salto[d]
            redondo = min(RAZOES, key=lambda r: abs(math.log(r / obs)))
            if abs(math.log(redondo / obs)) <= math.log(1.04):
                fator.loc[df.index < d] /= redondo
                self.alertas.append(f"{df['ticker'].iloc[-1]}: desdobramento/grupamento inferido pelo preço em "
                                    f"{d:%d/%m/%Y} (razão {redondo:g}; não consta nos eventos da B3)")
        return fator

    def ajustada(self, ticker: str, cnpj: str) -> pd.DataFrame:
        """Preço ajustado por eventos de ações e índice de retorno total (com proventos)."""
        df = self.bruta(ticker, cnpj).copy()
        if not len(df):
            return df
        df["fator"] = self.fatores_split(df)
        df["fech_aj"] = df["fechamento"] * df["fator"]
        # proventos da classe (por ação, na base de hoje) — data ex = 1º pregão depois da data-com
        p = self.prov_classe(ticker)
        df["provento"] = 0.0
        for _, r in p.iterrows():
            ex = df.index[df.index > r["data_com"]]
            if len(ex):
                df.at[ex[0], "provento"] += r["valor_por_acao"]
        df["provento_aj"] = df["provento"] * df["fator"]  # provento antigo na base de ações de hoje
        ret = (df["fech_aj"] + df["provento_aj"]) / df["fech_aj"].shift(1) - 1
        df["ret"] = ret
        df["indice_rt"] = (1 + ret.fillna(0)).cumprod()
        sem = (df["ret"].abs() > 0.4) & (df.index >= self.ate - pd.Timedelta(days=ALERTA_SALTO_DIAS))
        for d in df.index[sem]:
            self.alertas.append(f"{ticker}: variação de {df.at[d, 'ret']:+.0%} em {d:%d/%m/%Y} sem evento que explique")
        return df

    def prov_classe(self, cnpj_ticker: str, classe: str = "") -> pd.DataFrame:
        """Proventos em dinheiro da classe do ticker (pelo nome de pregão da B3 e pelo sufixo: 5 = PNA, 6 = PNB...)."""
        if not len(self.prov):
            return self.prov
        nome = self._nome_pregao.get(cnpj_ticker[:4]) if hasattr(self, "_nome_pregao") else None
        p = self.prov[self.prov["nome_pregao"] == nome] if nome else self.prov.iloc[0:0]
        for c in CLASSE_PROVENTO.get(re.sub(r"^[A-Z]{4}", "", cnpj_ticker), [classe]):
            if (p["classe"] == c).any():
                return p[p["classe"] == c]
        return p.iloc[0:0]

    def acoes_por_unit(self, ticker_unit: str) -> float | None:
        """Quantas ações equivalem a uma unit, pela razão provento da UNT / provento da ON no mesmo evento
        (ex.: TAEE11 = 3). Usado quando só a unit negocia."""
        nome = getattr(self, "_nome_pregao", {}).get(ticker_unit[:4])
        p = self.prov[self.prov["nome_pregao"] == nome]
        u = p[p["classe"] == "UNT"].groupby(["data_com", "tipo"])["valor_por_acao"].sum()
        o = p[p["classe"] == "ON"].groupby(["data_com", "tipo"])["valor_por_acao"].sum()
        r = (u / o).dropna()
        r = r[(r > 0.5) & (r < 20)]
        return round(float(r.median()), 2) if len(r) >= 2 else None

    def registrar_nomes(self, raiz_para_nome: dict[str, str]) -> None:
        self._nome_pregao = raiz_para_nome

    # ------------------------------------------------------------ indicadores
    def mercado(self, ticker: str, cnpj: str, ibov: pd.Series | None = None) -> dict[str, float]:
        """Liquidez, volatilidade, beta, momentum 12-1, drawdown 52s, retornos 1/3/12m e DY 12m."""
        df = self.ajustada(ticker, cnpj)
        if len(df) < 30:
            return {}
        r = df["ret"].dropna()
        ult = df.iloc[-1]
        volfin = df["fechamento"] * 0 + df["volume"]
        out = {"preco": float(ult["fechamento"]), "data_preco": df.index[-1],
               "liquidez_21d": float(volfin.iloc[-21:].mean()), "liquidez_63d": float(volfin.iloc[-63:].mean()),
               "volatilidade_1a": float(r.iloc[-252:].std() * np.sqrt(252))}
        ir = df["indice_rt"]

        def ret(n: int, pulo: int = 0) -> float:
            if len(ir) <= n:
                return float("nan")
            return float(ir.iloc[-1 - pulo] / ir.iloc[-1 - n] - 1)

        out |= {"retorno_1m": ret(21), "retorno_3m": ret(63), "retorno_12m": ret(252), "momentum_12_1": ret(252, 21)}
        alta = df["fech_aj"].iloc[-252:].max()
        out["drawdown_52s"] = float(df["fech_aj"].iloc[-1] / alta - 1)
        if ibov is not None and len(ibov):
            ri = ibov.pct_change()
            junto = pd.concat([r, ri], axis=1, join="inner").dropna().iloc[-252:]
            if len(junto) > 120:
                c = np.cov(junto.iloc[:, 0], junto.iloc[:, 1])
                out["beta_1a"] = float(c[0, 1] / c[1, 1])
        out |= self.dy(ticker, cnpj, df)
        return out

    def dy(self, ticker: str, cnpj: str, df: pd.DataFrame | None = None, data: pd.Timestamp | None = None) -> dict:
        """Dividend yield 12m (bruto e líquido de IR do JCP) da classe do ticker."""
        df = df if df is not None else self.ajustada(ticker, cnpj)
        data = data or df.index[-1]
        preco = float(df.loc[:data, "fechamento"].iloc[-1])
        p = self.prov_classe(ticker)
        p = p[(p["data_com"] > data - pd.Timedelta(days=365)) & (p["data_com"] <= data)]
        jcp = p["tipo"].str.contains("JRS|JUROS", regex=True)
        bruto = float(p["valor_por_acao"].sum())
        liquido = float(p.loc[~jcp, "valor_por_acao"].sum() + p.loc[jcp, "valor_por_acao"].sum() * 0.85)
        return {"dy_12m": bruto / preco if preco else float("nan"),
                "dy_12m_liquido": liquido / preco if preco else float("nan"),
                "proventos_12m_por_acao": bruto}

    def cortes_dividendo(self, ticker: str, cnpj: str, anos: int = 5, queda: float = 0.30) -> dict[str, float]:
        """Histórico de proventos por ação (na base de hoje) por ano-calendário fechado: quantos cortes de mais de
        `queda` houve nos últimos `anos` anos e a variação média anual."""
        df = self.ajustada(ticker, cnpj)
        if not len(df):
            return {}
        por_ano = df["provento_aj"].groupby(df.index.year).sum()
        ult_ano = self.ate.year - 1
        por_ano = por_ano.reindex(range(ult_ano - anos, ult_ano + 1)).fillna(0.0)
        if df.index[0].year > ult_ano - anos:
            por_ano = por_ano[por_ano.index > df.index[0].year]  # ano incompleto de histórico não conta
        var = por_ano.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
        cortes = int(((por_ano.shift(1) > 0) & (por_ano < por_ano.shift(1) * (1 - queda))).sum())
        return {"cortes_dividendo_5a": float(cortes), "anos_pagando_5a": float((por_ano.iloc[-anos:] > 0).sum()),
                "div_cresc_medio_5a": float(var.median()) if len(var) else float("nan")}

    def serie_mensal(self, ticker: str, cnpj: str) -> pd.Series:
        """Fechamento (não ajustado) no último pregão de cada mês — para valuation histórico."""
        df = self.bruta(ticker, cnpj)
        return df["fechamento"].groupby(df.index.to_period("M")).last()


def acoes_em(arm_acoes: pd.DataFrame, acoes_b3: pd.DataFrame, cnpj: str, emissor: str,
             data: pd.Timestamp) -> tuple[float, float] | None:
    """(ON, PN) em circulação na última composição de capital conhecida até `data`.
    A escala (unidades ou milhares) é calibrada pela quantidade atual informada pela B3."""
    a = arm_acoes[(arm_acoes["cnpj"] == cnpj) & (arm_acoes["data_divulgacao"] <= data)]
    if not len(a):
        return None
    a = a.sort_values(["dt_refer", "versao"]).iloc[-1]
    on = a["on"] - a["on_tesouraria"]
    pn = a["pn"] - a["pn_tesouraria"]
    total_cvm = a["on"] + a["pn"]
    ref = acoes_b3.loc[acoes_b3["emissor"] == emissor, "total"]
    if len(ref) and total_cvm > 0 and ref.iloc[-1] > 0:
        k = round(math.log10(ref.iloc[-1] / total_cvm) / 3) * 3  # 0 (unidades) ou 3 (milhares)
        if k in (3, 6):
            on, pn = on * 10**k, pn * 10**k
    return float(on), float(pn)


def valor_de_mercado(on: float, pn: float, preco_on: float | None, preco_pn: float | None,
                     preco_unit: float | None = None, acoes_por_unit: float | None = None) -> float:
    """Σ ações × preço por classe. Classe sem preço próprio: usa a outra classe (ou a unit / ações por unit)."""
    por_acao_unit = preco_unit / acoes_por_unit if preco_unit and acoes_por_unit else None
    p_on = preco_on or por_acao_unit or preco_pn
    p_pn = preco_pn or por_acao_unit or preco_on
    if p_on is None and p_pn is None:
        return float("nan")
    return on * (p_on or 0) + pn * (p_pn or 0)
