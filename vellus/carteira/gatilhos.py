"""Gatilhos de quebra de tese, escritos em português e avaliados todo dia.

Formas aceitas (maiúsculas/acentos tanto faz):
  <indicador> <comparação> <número>[%|x|pp] [por N trimestres]
     ex.: "roe < 15% por 2 trimestres", "npl > 6%", "spread < 1 pp", "p/vp > 2,5x", "nota < 40"
  comparações: <, >, <=, >=, abaixo de, acima de, menor que, maior que
  e frases fixas: "corte de dividendo", "mudança de controle", "rebaixamento", "armadilha", "reapresentação"

Indicadores: qualquer nome do dicionário (Excel → aba Dicionário) ou os apelidos abaixo.
"por N trimestres" usa o nível atual e os anteriores (nível − variação do trimestre).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from vellus.eventos.classificador import normalizar
from vellus.indicadores.dicionario import FORMATO, D

APELIDOS = {
    "roe": "roe_12m", "roe recorrente": "roe_12m", "roe 12m": "roe_12m", "roa": "roa_12m",
    "npl": "npl", "inadimplencia": "npl", "estagio 3": "npl", "ativos problematicos": "npl",
    "cobertura": "cobertura", "basileia": "basileia", "cet1": "cet1", "capital principal": "cet1",
    "eficiencia": "eficiencia", "custo do risco": "custo_do_risco", "margem financeira": "margem_financeira",
    "nim": "margem_financeira", "p/vp": "pvp", "pvp": "pvp", "p/l": "pl_preco_lucro", "pl": "pl_preco_lucro",
    "dy": "dy_12m", "dividend yield": "dy_12m", "dy liquido": "dy_12m_liquido",
    "spread": "spread_dy_ntnb", "spread dy - ntn-b": "spread_dy_ntnb", "spread dy-ntnb": "spread_dy_ntnb",
    "spread dy ntnb": "spread_dy_ntnb", "dl/ebitda": "dl_ebitda", "divida liquida/ebitda": "dl_ebitda",
    "alavancagem": "dl_ebitda", "ev/ebitda": "ev_ebitda", "retorno implicito": "retorno_implicito",
    "retorno vs cdi": "retorno_vs_cdi", "preco": "preco", "nota": "nota", "queda 52 semanas": "drawdown_52s",
    "desconto da holding": "desconto_holding", "payout": "payout_caixa", "margem ebitda": "margem_ebitda",
}
FIXOS = {
    "corte de dividendo": "corte_dividendo", "corte de dividendos": "corte_dividendo",
    "corte de provento": "corte_dividendo", "mudanca de controle": "mudanca_controle",
    "rebaixamento": "rebaixamento", "rebaixamento de rating": "rebaixamento", "armadilha": "armadilha",
    "armadilha de valor": "armadilha", "reapresentacao": "reapresentacao",
}
OPS = {"<=": np.less_equal, ">=": np.greater_equal, "<": np.less, ">": np.greater}
OPS_TEXTO = {"abaixo de": "<", "menor que": "<", "menor do que": "<", "acima de": ">", "maior que": ">",
             "maior do que": ">", "ate": "<=", "no minimo": ">="}
RE = re.compile(r"^(?P<ind>.+?)\s*(?P<op><=|>=|<|>)\s*(?P<num>-?\d+(?:[.,]\d+)?)\s*(?P<un>%|x|pp|p\.p\.)?"
                r"(?:\s*por\s+(?P<n>\d+)\s*(?P<per>trimestres?|tri|rodadas?|dias?))?\s*$")


@dataclass
class Gatilho:
    texto: str
    tipo: str  # "regra" ou um dos FIXOS
    indicador: str | None = None
    op: str | None = None
    limite: float | None = None
    periodos: int = 1


class GatilhoInvalido(ValueError):
    pass


def _canon(s: str) -> str:
    return re.sub(r"\s+", " ", normalizar(s).replace("-", " ").replace("−", " ")).strip()


_APELIDOS = {_canon(k): v for k, v in APELIDOS.items()}


def interpretar(texto: str) -> Gatilho:
    t = normalizar(texto).replace("−", "-")
    if t in FIXOS:
        return Gatilho(texto, FIXOS[t])
    for k, v in OPS_TEXTO.items():
        t = t.replace(f" {k} ", f" {v} ")
    m = RE.match(t)
    if not m:
        raise GatilhoInvalido(f"não entendi “{texto}”. Ex.: roe < 15% por 2 trimestres · spread < 1 pp · "
                              f"corte de dividendo")
    nome = _canon(m["ind"])
    ind = _APELIDOS.get(nome) or (m["ind"].strip() if m["ind"].strip() in D or nome == "nota" else None)
    if ind is None:
        por_nome = {_canon(v[0]): k for k, v in D.items()}
        ind = por_nome.get(nome)
    if ind is None:
        raise GatilhoInvalido(f"indicador “{m['ind']}” desconhecido. Use, por exemplo: roe, npl, cobertura, "
                              f"basileia, p/vp, dy, spread, dl/ebitda, nota")
    num = float(m["num"].replace(",", "."))
    fmt = FORMATO.get(ind, "num")
    if m["un"] in ("%", "pp", "p.p.") or (fmt == "pct" and m["un"] is None and abs(num) > 1):
        num /= 100
    return Gatilho(texto, "regra", ind, m["op"], num, int(m["n"] or 1))


def _valores(ind: str, cnpj: str, emp: pd.DataFrame, lei: pd.DataFrame, n: int) -> list[float]:
    """Valor atual e, se n > 1, os n−1 trimestres anteriores (nível − Δ trimestre, encadeado pela tabela)."""
    atual = emp.loc[emp["cnpj"] == cnpj, ind] if ind in emp.columns else pd.Series(dtype=float)
    v0 = float(atual.iloc[0]) if len(atual) and pd.notna(atual.iloc[0]) else np.nan
    vals = [v0]
    if n > 1:
        li = lei[(lei["cnpj"] == cnpj) & (lei["indicador"] == ind)]
        if len(li) and pd.notna(li["delta_tri"].iloc[0]):
            vals.append(float(li["nivel"].iloc[0] - li["delta_tri"].iloc[0]))
    return vals


def avaliar(g: Gatilho, ticker: str, cnpj: str, ctx: dict[str, Any]) -> dict[str, Any]:
    """ctx: empresas (Resultado.empresas + nota), leituras, eventos (7 dias), notas (do dia), cortes (ticker→bool),
    reapresentacoes (cnpjs). Devolve {atingido, valor, explicacao}."""
    emp, lei = ctx["empresas"], ctx["leituras"]
    if g.tipo == "regra":
        assert g.indicador and g.op and g.limite is not None
        vals = _valores(g.indicador, cnpj, emp, lei, g.periodos)
        fmt = FORMATO.get(g.indicador, "num")
        def f(v: float) -> str:
            if pd.isna(v):
                return "n/d"
            return (f"{v:.1%}" if fmt == "pct" else f"{v:.2f}x" if fmt == "x" else f"{v:,.2f}").replace(".", ",")
        if pd.isna(vals[0]):
            return {"atingido": False, "valor": np.nan, "explicacao": f"{g.texto}: sem dado hoje"}
        ok = [bool(OPS[g.op](v, g.limite)) for v in vals if pd.notna(v)]
        completo = len(ok) >= g.periodos
        atingido = completo and all(ok[: g.periodos])
        perto = bool(OPS[g.op](vals[0], g.limite)) and not atingido
        hist = f" (antes {f(vals[1])})" if len(vals) > 1 else ""
        return {"atingido": atingido, "perto": perto, "valor": vals[0],
                "explicacao": f"{g.texto}: hoje {f(vals[0])}{hist}"}
    ev = ctx["eventos"]
    ev = ev[ev["cnpj"] == cnpj] if len(ev) else ev
    if g.tipo == "corte_dividendo":
        neg = len(ev) and ((ev["categoria"] == "dividendos/JCP") & (ev["direcao"] < 0)).any()
        corte = bool(ctx.get("cortes", {}).get(ticker)) or bool(neg)
        return {"atingido": corte, "valor": np.nan, "explicacao": "corte de dividendo " +
                ("detectado (proventos 12m > 30% abaixo dos 12m anteriores ou comunicado negativo)" if corte
                 else "não detectado")}
    if g.tipo in ("mudanca_controle", "rebaixamento"):
        cat = "governança/controle" if g.tipo == "mudanca_controle" else "rating"
        hit = bool(len(ev) and ((ev["categoria"] == cat) & (ev["materialidade"] >= (4 if cat != "rating" else 3))
                                & (ev["direcao"] <= (0 if cat != "rating" else -1))).any())
        return {"atingido": hit, "valor": np.nan, "explicacao": f"{g.texto}: {'evento recente' if hit else 'nada'}"}
    if g.tipo == "armadilha":
        q = ctx["notas"].loc[ctx["notas"]["cnpj"] == cnpj, "quadrante"]
        hit = bool(len(q) and q.iloc[0] == "ARMADILHA DE VALOR")
        return {"atingido": hit, "valor": np.nan, "explicacao": f"quadrante: {q.iloc[0] if len(q) else 'n/d'}"}
    if g.tipo == "reapresentacao":
        hit = cnpj in ctx.get("reapresentacoes", set())
        return {"atingido": hit, "valor": np.nan, "explicacao": "reapresentação " + ("recente" if hit else "não")}
    return {"atingido": False, "valor": np.nan, "explicacao": f"{g.texto}: tipo desconhecido"}
