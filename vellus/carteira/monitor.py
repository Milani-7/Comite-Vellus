"""Monitor diário da carteira: valor em R$, proventos, desempenho, status da tese, política, correlação e trocas.

Nunca executa nada: só recomenda e explica.
- Valor e proventos: transações (Telegram) × preços e proventos oficiais da B3, com desdobramentos ajustados.
- Desempenho: retorno ponderado no tempo (cota), comparado ao CDI líquido de IR, ao Ibovespa e ao setor
  (média simples do retorno total das ações do universo do mesmo setor); atribuição por posição (preço × proventos).
- Status: 🔴 REVER AGORA (gatilho atingido, evento material negativo, corte de dividendo, reapresentação,
  rebaixamento), 🟡 ATENÇÃO (quadrante virou armadilha/evitar, nota caiu forte, gatilho perto) ou 🟢 OK.
- Troca: só quando um candidato supera a posição por `margem_nota` pontos em `rodadas_seguidas` rodadas seguidas,
  já descontado o custo (corretagem + IR sobre o ganho, lembrando a isenção de vendas até R$ 20 mil/mês).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.carteira import gatilhos as gt
from vellus.carteira import posicoes as ps
from vellus.eventos.alertas import Alerta
from vellus.eventos.coleta import todos as todos_eventos
from vellus.indicadores.calculo import Mercado, Resultado
from vellus.indicadores.macro import serie_sgs

STATUS = {"🔴": "REVER AGORA", "🟡": "ATENÇÃO", "🟢": "OK"}


@dataclass
class Monitor:
    data: pd.Timestamp
    posicoes: pd.DataFrame = field(default_factory=pd.DataFrame)
    totais: dict[str, float] = field(default_factory=dict)
    desempenho: pd.DataFrame = field(default_factory=pd.DataFrame)  # período × (carteira, cdi_liq, ibov, setor)
    atribuicao: pd.DataFrame = field(default_factory=pd.DataFrame)
    gatilhos: pd.DataFrame = field(default_factory=pd.DataFrame)
    politica: list[str] = field(default_factory=list)
    trocas: list[str] = field(default_factory=list)
    alertas: list[Alerta] = field(default_factory=list)
    proventos: pd.DataFrame = field(default_factory=pd.DataFrame)

    def contagem(self) -> dict[str, int]:
        if not len(self.posicoes):
            return {}
        return self.posicoes["status"].value_counts().to_dict()


def _serie_cdi(arm: Armazem, data: pd.Timestamp, ir: float) -> pd.Series:
    """Índice do CDI líquido de IR (base 1), dia a dia."""
    sgs = arm.ler("macro_sgs")
    s = serie_sgs(sgs, "cdi_diario", data) / 100
    return (1 + s * (1 - ir)).cumprod()


def _ret_periodo(idx: pd.Series, ini: pd.Timestamp, fim: pd.Timestamp) -> float:
    s = idx.dropna()
    a, b = s.loc[:ini], s.loc[:fim]
    if not len(a) or not len(b):
        return float("nan")
    return float(b.iloc[-1] / a.iloc[-1] - 1)


def _cortes(m: Mercado, ticker: str, cnpj: str, data: pd.Timestamp) -> bool:
    """Proventos por ação dos últimos 12m > 30% abaixo dos 12m anteriores (base de ações de hoje)."""
    df = m.p.ajustada(ticker, cnpj)
    if not len(df):
        return False
    p = df["provento_aj"]
    ult = p.loc[data - pd.Timedelta(days=365): data].sum()
    ant = p.loc[data - pd.Timedelta(days=730): data - pd.Timedelta(days=365)].sum()
    return bool(ant > 0 and ult < 0.7 * ant)


def monitorar(arm: Armazem, res: Resultado, notas: pd.DataFrame, cfg: dict[str, Any],
              carteira: ps.Carteira | None = None) -> Monitor:
    data = pd.Timestamp(res.data)
    c = carteira or ps.carregar(arm)
    mon = Monitor(data)
    pos = ps.posicoes(c, data)
    if not len(pos):
        return mon
    emp = res.empresas
    uni = emp.set_index("ticker")
    m = Mercado(arm, data, arm.ler("universo").dropna(subset=["ticker"]).drop_duplicates("ticker"))
    tr = ps.transacoes_df(c)
    tr = tr[tr["data"] <= data]

    # ---------------- série diária de cada ação, em unidades "de hoje" (desdobramentos ajustados)
    cnpj_de = {t: (uni.loc[t, "cnpj"] if t in uni.index else _cnpj_por_ticker(arm, t)) for t in set(tr["ticker"])}
    series = {t: m.p.ajustada(t, str(cnpj_de[t])) if cnpj_de[t] else pd.DataFrame() for t in cnpj_de}
    inicio = tr["data"].min()
    dias = pd.DatetimeIndex(sorted({d for s in series.values() if len(s) for d in s.index if inicio <= d <= data}))
    unid = pd.DataFrame(0.0, index=dias, columns=sorted(series))
    fluxo = pd.Series(0.0, index=dias)
    for t in tr.itertuples(index=False):
        s = series.get(t.ticker)
        if s is None or not len(s):
            continue
        f0 = s["fator"].loc[:t.data]
        f0 = float(f0.iloc[-1]) if len(f0) else 1.0
        u = t.quantidade / f0
        sinal = 1 if t.tipo == "compra" else -1
        unid.loc[unid.index >= t.data, t.ticker] += sinal * u
        d0 = fluxo.index[fluxo.index >= t.data]
        if len(d0):
            fluxo.loc[d0[0]] += sinal * (t.quantidade * t.preco + (t.custos if sinal > 0 else -t.custos))
    unid = unid.clip(lower=0)
    px = pd.DataFrame({t: s["fech_aj"] for t, s in series.items() if len(s)}).reindex(dias).ffill()
    prov = pd.DataFrame({t: s["provento_aj"] for t, s in series.items() if len(s)}).reindex(dias).fillna(0)
    valor_t = (unid * px).sum(axis=1)
    # unidades no fechamento do dia anterior recebem o provento da data ex
    prov_t = (unid.shift(1).fillna(0) * prov).sum(axis=1)
    # cota (retorno ponderado no tempo; aporte no início do dia, ao preço pago):
    # r_t = (V_t + proventos_t) / (V_{t−1} + fluxo_t) − 1
    base = valor_t.shift(1).fillna(0) + fluxo
    r = ((valor_t + prov_t) / base - 1).where(base > 0, 0.0).fillna(0.0)
    cota = (1 + r).cumprod()
    cota = pd.concat([pd.Series([1.0], index=[inicio - pd.Timedelta(days=1)]), cota])

    # ---------------- posições de hoje
    linhas = []
    total = float(valor_t.iloc[-1]) if len(valor_t) else 0.0
    ev = todos_eventos(arm)
    ev = ev[(ev["data_divulgacao"] > data - pd.Timedelta(days=7))
            & (ev["data_divulgacao"] <= data + pd.Timedelta(days=1))]
    hoje_n = notas.set_index("ticker") if len(notas) else pd.DataFrame()
    hist_n = arm.ler("notas") if arm.existe("notas") else pd.DataFrame()
    reap = set(res.empresas.loc[res.empresas.get("aviso", pd.Series("", index=res.empresas.index)).astype(str)
                                .str.contains("reapresenta", case=False), "cnpj"])
    gat_linhas = []
    ctx = {"empresas": emp.merge(notas[["cnpj", "nota"]], on="cnpj", how="left") if len(notas) else emp,
           "leituras": res.leituras, "eventos": ev, "notas": notas, "reapresentacoes": reap}
    for p in pos.itertuples(index=False):
        t, cnpj = p.ticker, cnpj_de.get(p.ticker)
        s = series.get(t)
        preco = float(s["fechamento"].loc[:data].iloc[-1]) if s is not None and len(s) else float("nan")
        valor = float(unid[t].iloc[-1] * px[t].iloc[-1]) if t in unid and len(unid) else float("nan")
        recebidos = float((unid[t].shift(1).fillna(0) * prov[t]).sum()) if t in prov else 0.0
        q_hoje = float(unid[t].iloc[-1]) if t in unid and len(unid) else p.quantidade  # com bonificações/splits
        motivos_r, motivos_a = [], []
        # gatilhos
        for regra in c.gatilhos.get(t, []):
            try:
                g = gt.interpretar(regra)
            except gt.GatilhoInvalido as e:
                motivos_a.append(str(e))
                continue
            ctx["cortes"] = {t: _cortes(m, t, cnpj, data)} if cnpj else {}
            a = gt.avaliar(g, t, cnpj or "", ctx)
            gat_linhas.append({"ticker": t, "gatilho": regra, "atingido": a["atingido"], "detalhe": a["explicacao"]})
            if a["atingido"]:
                motivos_r.append(f"gatilho “{regra}” atingido ({a['explicacao']})")
                mon.alertas.append(Alerta("🔴", t, f"gatilho de tese atingido: {a['explicacao']}",
                                          f"está na carteira · tese: {c.teses.get(t, '(sem tese)')[:140]}", "",
                                          f"gatilho:{t}:{regra}:{data:%Y-%m}"))
            elif a.get("perto"):
                motivos_a.append(f"gatilho “{regra}”: condição já vale hoje, falta confirmar ({a['explicacao']})")
        # eventos materiais negativos da semana
        neg = ev[(ev["ticker"] == t) & (ev["direcao"] < 0) & (ev["materialidade"] >= 3)]
        if len(neg):
            motivos_r.append(f"evento negativo: {neg.iloc[-1]['resumo'][:120]}")
        if cnpj and _cortes(m, t, cnpj, data):
            motivos_r.append("corte de dividendo (proventos 12m > 30% abaixo dos 12m anteriores)")
        if cnpj in reap:
            motivos_r.append("reapresentação de demonstrações")
        r8 = neg[neg["categoria"] == "rating"] if len(neg) else neg
        if len(r8):
            motivos_r.append("rebaixamento de rating")
        # quadrante e nota
        if t in getattr(hoje_n, "index", []):
            q = hoje_n.loc[t, "quadrante"]
            if q in ("ARMADILHA DE VALOR", "EVITAR"):
                motivos_a.append(f"quadrante: {q}")
            if len(hist_n):
                h = hist_n[(hist_n["ticker"] == t) & (hist_n["data_calculo"] <= data - pd.Timedelta(days=25))]
                if len(h) and hoje_n.loc[t, "nota"] - h.iloc[-1]["nota"] <= -10:
                    motivos_a.append(f"nota caiu {h.iloc[-1]['nota']:.0f} → {hoje_n.loc[t, 'nota']:.0f} no mês")
        status = "🔴" if motivos_r else "🟡" if motivos_a else "🟢"
        linhas.append({
            "ticker": t, "setor": uni.loc[t, "setor"] if t in uni.index else "?", "quantidade": round(q_hoje, 2),
            "preco_medio": p.custo_total / q_hoje if q_hoje else p.preco_medio, "preco": preco, "valor": valor,
            "peso": valor / total if total else np.nan,
            "resultado_pct": valor / p.custo_total - 1 if p.custo_total else np.nan,
            "resultado_rs": valor - p.custo_total, "proventos_recebidos": recebidos,
            "nota": hoje_n.loc[t, "nota"] if t in getattr(hoje_n, "index", []) else np.nan,
            "quadrante": hoje_n.loc[t, "quadrante"] if t in getattr(hoje_n, "index", []) else "",
            "status": status, "motivos": "; ".join(motivos_r + motivos_a) or "tese em dia",
            "tese": c.teses.get(t, ""),
        })
    mon.posicoes = pd.DataFrame(linhas)
    mon.gatilhos = pd.DataFrame(gat_linhas)
    mon.proventos = pd.DataFrame({"data": prov_t.index, "valor": prov_t.values})
    mon.proventos = mon.proventos[mon.proventos["valor"] > 0]
    custo = float(pos["custo_total"].sum())
    mon.totais = {"valor": total, "custo": custo, "proventos": float(prov_t.sum()),
                  "lucro_realizado": float(pos["lucro_realizado"].sum()),
                  "resultado": total - custo + float(prov_t.sum()), "cota": float(cota.iloc[-1]) if len(cota) else 1}

    # ---------------- desempenho vs CDI líquido, Ibovespa e setor
    cdi = _serie_cdi(arm, data, cfg["fundo"]["ir_cdi"])
    ib = arm.ate("indices", data)
    ib = ib[ib["indice"] == "IBOV"].set_index("data")["fechamento"].sort_index() if len(ib) else pd.Series(dtype=float)
    setor = _indice_setor(m, emp, mon.posicoes, dias)
    periodos = {"semana": data - pd.Timedelta(days=7), "mês": data.replace(day=1) - pd.Timedelta(days=1),
                "ano": pd.Timestamp(data.year - 1, 12, 31),
                "12 meses": data - pd.DateOffset(years=1), "desde o início": inicio - pd.Timedelta(days=1)}
    linhas = []
    for nome, ini in periodos.items():
        ini = max(ini, inicio - pd.Timedelta(days=1))
        linhas.append({"periodo": nome, "carteira": _ret_periodo(cota, ini, data),
                       "cdi_liquido": _ret_periodo(cdi, ini, data), "ibovespa": _ret_periodo(ib, ini, data),
                       "setor": _ret_periodo(setor, ini, data)})
    mon.desempenho = pd.DataFrame(linhas)

    # ---------------- atribuição (desde o início): preço × proventos, por posição (R$)
    att = []
    for t in unid.columns:
        ganho_preco = float((unid[t].shift(1).fillna(0) * px[t].diff().fillna(0)).sum())
        att.append({"ticker": t, "preco_rs": ganho_preco, "proventos_rs": float((unid[t].shift(1).fillna(0)
                                                                                 * prov[t]).sum())})
    a = pd.DataFrame(att)
    a["total_rs"] = a["preco_rs"] + a["proventos_rs"]
    mon.atribuicao = a.sort_values("total_rs", ascending=False)

    mon.politica = politica(mon.posicoes, cfg)
    mon.politica += correlacao(unid.columns, px, cfg)
    mon.trocas = trocas(arm, c, mon.posicoes, notas, data, cfg)
    return mon


def _cnpj_por_ticker(arm: Armazem, ticker: str) -> str | None:
    t = arm.ler("tickers_cvm")
    if not len(t):
        return None
    x = t.loc[t["ticker"] == ticker, "cnpj"]
    return str(x.iloc[-1]) if len(x) else None


def _indice_setor(m: Mercado, emp: pd.DataFrame, pos: pd.DataFrame, dias: pd.DatetimeIndex) -> pd.Series:
    """Índice de retorno total do(s) setor(es) da carteira: média simples dos retornos diários das ações do setor,
    ponderada pelo peso de cada setor na carteira hoje."""
    if not len(pos) or not len(dias):
        return pd.Series(dtype=float)
    pesos = pos.groupby("setor")["valor"].sum()
    pesos = pesos / pesos.sum()
    rets = []
    for setor, w in pesos.items():
        es = emp[emp["setor"] == setor]
        r = pd.DataFrame({e.ticker: m.p.ajustada(e.ticker, e.cnpj)["ret"] for e in es.itertuples()
                          if len(m.p.ajustada(e.ticker, e.cnpj))})
        if len(r.columns):
            rets.append(w * r.reindex(dias).mean(axis=1).fillna(0))
    if not rets:
        return pd.Series(dtype=float)
    idx = (1 + sum(rets)).cumprod()
    return pd.concat([pd.Series([1.0], index=[dias[0] - pd.Timedelta(days=1)]), idx / idx.iloc[0]])


def politica(pos: pd.DataFrame, cfg: dict[str, Any]) -> list[str]:
    f = cfg["fundo"]
    out: list[str] = []
    if not len(pos):
        return out
    if len(pos) > f["n_acoes"]:
        out.append(f"{len(pos)} ações na carteira (política: {f['n_acoes']})")
    for r in pos.itertuples():
        if r.peso > f["peso_max_acao"]:
            out.append(f"{r.ticker} pesa {r.peso:.0%} (máximo {f['peso_max_acao']:.0%})")
    for s, w in pos.groupby("setor")["peso"].sum().items():
        if w > f["peso_max_setor"]:
            out.append(f"setor {s} pesa {w:.0%} (máximo {f['peso_max_setor']:.0%})")
    alvo = 1 / max(len(pos), 1)
    for r in pos.itertuples():
        if abs(r.peso - alvo) > f["drift_max"] + 1e-9:
            out.append(f"{r.ticker}: peso {r.peso:.0%} vs alvo {alvo:.0%} (desvio > {f['drift_max']:.0%})")
    return [x.replace(".", ",") for x in out]


def correlacao(tickers: Any, px: pd.DataFrame, cfg: dict[str, Any]) -> list[str]:
    lim = cfg["carteira"]["correlacao_alerta"]
    out: list[str] = []
    r = px[list(tickers)].pct_change().iloc[-252:]
    if r.shape[1] < 2 or len(r.dropna(how="all")) < 60:
        return []
    c = r.corr()
    cols = list(c.columns)
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            if c.loc[a, b] >= lim:
                out.append(f"{a} e {b} andam juntas (correlação {c.loc[a, b]:.2f} em 1 ano): mesmo fator de risco")
    media = c.values[np.triu_indices(len(cols), 1)].mean()
    if media >= lim - 0.15:
        out.append(f"correlação média da carteira {media:.2f}: pouca diversificação")
    return [x.replace(".", ",", 1) if "correlação" in x else x for x in out]


def trocas(arm: Armazem, c: ps.Carteira, pos: pd.DataFrame, notas: pd.DataFrame, data: pd.Timestamp,
           cfg: dict[str, Any]) -> list[str]:
    """Candidato fora da carteira com nota > posição + margem nas últimas N rodadas, já com o custo da troca."""
    tc = cfg["carteira"]["troca"]
    if not len(pos) or not arm.existe("notas"):
        return []
    h = arm.ler("notas")
    h = h[h["data_calculo"] <= data]
    rod = sorted(h["data_calculo"].unique())[-tc["rodadas_seguidas"]:]
    if len(rod) < tc["rodadas_seguidas"]:
        return []
    h = h[h["data_calculo"].isin(rod)]
    elegiveis = h[~h["excluido"] & h["quadrante"].isin(["OPORTUNIDADE", "QUALIDADE"])]
    cand = elegiveis.groupby("ticker").filter(lambda g: len(g) == len(rod))
    cand = cand[~cand["ticker"].isin(pos["ticker"])]
    vendido_mes = ps.vendas_no_mes(c, data)
    out = []
    for p in pos.itertuples():
        hp = h[h["ticker"] == p.ticker].set_index("data_calculo")["nota"]
        if len(hp) < len(rod):
            continue
        melhores = []
        for t, g in cand.groupby("ticker"):
            dif = g.set_index("data_calculo")["nota"] - hp
            if (dif >= tc["margem_nota"]).all():
                melhores.append((t, float(dif.iloc[-1])))
        if not melhores:
            continue
        t, dif = max(melhores, key=lambda x: x[1])
        ganho = max(0.0, (p.preco - p.preco_medio) * p.quantidade)
        isento = vendido_mes + p.valor <= tc["isencao_ir_mensal"]
        ir = 0.0 if isento else ganho * tc["ir_ganho"]
        custo = ir + 2 * tc["corretagem"]
        ir_txt = (f"isento de IR: vendas do mês ≤ R$ {tc['isencao_ir_mensal']:,.0f}" if isento
                  else "IR de 15% sobre o ganho")
        out.append(f"{p.ticker} → {t}: nota {dif:+.0f} pontos há {len(rod)} rodadas; custo da troca R$ {custo:,.0f} "
                   f"({ir_txt})".replace(",", "."))
    return out
