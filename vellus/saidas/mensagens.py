"""Textos do Telegram: comitê diário (curto, para celular) e relatório de sábado."""

from __future__ import annotations

from typing import Any

import pandas as pd

from vellus.pontuacao.motor import ROTULO_QUADRANTE
from vellus.saidas.telegram import esc

REGIME = {"no pico": "no pico", "subindo": "subindo", "caindo": "caindo", "estável": "estável"}


def pct(v: float, sinal: bool = True) -> str:
    if v is None or pd.isna(v):
        return "n/d"
    return (f"{v:+.1%}" if sinal else f"{v:.1%}").replace(".", ",")


def _top(notas: pd.DataFrame, n: int) -> list[str]:
    t = notas[notas["rank_geral"].notna() & notas["no_top"]].sort_values("rank_geral").head(n)
    if not len(t):
        t = notas[notas["rank_geral"].notna()].sort_values("rank_geral").head(n)
    out = []
    for r in t.itertuples():
        q = ROTULO_QUADRANTE.get(r.quadrante, r.quadrante.lower())
        out.append(f"{int(r.rank_geral)}. <b>{r.ticker}</b> {r.nota:.0f} | {r.confianca} | {q}"
                   f"{' | bate CDI ✅' if r.bate_cdi else ''}")
    return out


def _eventos_do_dia(ev: pd.DataFrame, data: pd.Timestamp) -> tuple[str, list[str]]:
    if not len(ev):
        return "Eventos: nenhum", []
    d = ev[(ev["data_divulgacao"] >= data.normalize()) & (ev["data_divulgacao"] < data.normalize()
                                                          + pd.Timedelta(days=1))]
    cvm = d[d["fonte"].astype(str).str.startswith("CVM")]
    fr = cvm[cvm["categoria_cvm"].astype(str).str.lower().str.startswith("fato relevante")]
    mat = d[d["materialidade"] >= 4]
    linhas = []
    for r in d[d["materialidade"] >= 3].sort_values("materialidade", ascending=False).head(5).itertuples():
        seta = {1: "⬆️", -1: "⬇️"}.get(int(r.direcao), "•")
        linhas.append(f"{seta} {r.ticker}: {esc(str(r.resumo)[:110])}")
    resumo = (f"Eventos hoje: {len(fr)} fato(s) relevante(s), {len(cvm)} documento(s) na CVM, "
              f"{(d['fonte'] == 'Google News').sum()} notícia(s) ({len(mat)} material(is))")
    return resumo, linhas


def diario(res: Any, notas: Any, mon: Any, ev: pd.DataFrame, cal: pd.DataFrame, resultados: pd.DataFrame,
           cfg: dict[str, Any]) -> str:
    m = res.macro
    data = pd.Timestamp(res.data)
    L = [f"<b>Comitê Vellus — {data:%d/%m}</b>",
         f"Regime: juros {m['regime_juros']} (Selic {m['selic']:.2%}) | crédito {m['regime_credito']}"]
    # carteira
    if mon is not None and len(mon.posicoes):
        cont = mon.contagem()
        mes = mon.desempenho.set_index("periodo").loc["mês"]
        L.append(f"Carteira: 🟢{cont.get('🟢', 0)} 🟡{cont.get('🟡', 0)} 🔴{cont.get('🔴', 0)} | "
                 f"mês: {pct(mes['carteira'])} vs CDI líq. {pct(mes['cdi_liquido'])} · Ibov {pct(mes['ibovespa'])}")
        L.append(f"Valor: R$ {mon.totais['valor']:,.0f} · proventos recebidos R$ {mon.totais['proventos']:,.0f}"
                 .replace(",", "."))
        destaques = mon.posicoes[mon.posicoes["status"] != "🟢"].sort_values("status")
        if len(destaques):
            L.append("")
            for r in destaques.itertuples():
                L.append(f"{r.status} <b>{r.ticker}</b> — {esc(r.motivos[:180])}")
        for x in (mon.politica + mon.trocas)[:4]:
            L.append(f"⚖️ {esc(x)}")
    else:
        L.append("Carteira: vazia (registre com /compra TICKER QTD PREÇO)")
    # ranking
    L += ["", "<b>Top oportunidades</b> (nota | conf. | quadrante)", *_top(notas.notas, 5)]
    if notas.mudancas:
        L += ["", "<b>O que mudou</b>", *[f"• {esc(x)}" for x in notas.mudancas[:5]]]
    # resultados e eventos
    if resultados is not None and len(resultados):
        L += ["", "<b>Resultados divulgados</b>", *[f"📊 {esc(t[:300])}" for t in resultados["texto"].head(5)]]
    resumo, linhas = _eventos_do_dia(ev, data)
    L += ["", resumo, *linhas]
    # agenda dos próximos 7 dias
    if cal is not None and len(cal):
        prox = cal[(cal["data"] > data) & (cal["data"] <= data + pd.Timedelta(days=7))]
        if len(prox):
            L += ["", "<b>Próximos 7 dias</b>"]
            for r in prox.head(8).itertuples():
                L.append(f"🗓️ {r.data:%d/%m} {r.evento}{' ' + r.ticker if r.ticker else ''}"
                         f"{' (estimada)' if r.estimada else ''}")
    n_al = len(res.alertas) + len(notas.alertas)
    L += ["", f"Saúde: {n_al} aviso(s) de dados (aba Saúde) · Excel completo em anexo"]
    return "\n".join(L)


def semanal(arm: Any, notas: Any, mon: Any, data: pd.Timestamp) -> str:
    """Sábado: ranking completo, mudanças da semana, armadilhas, carteira na semana, saúde dos dados."""
    h = arm.ler("notas")
    h = h[h["data_calculo"] <= data]
    L = [f"<b>Comitê Vellus — semana até {data:%d/%m}</b>", "", "<b>Ranking completo</b>"]
    n = notas.notas
    for r in n[n["rank_geral"].notna()].sort_values("rank_geral").itertuples():
        L.append(f"{int(r.rank_geral)}. {r.ticker} {r.nota:.0f} | {ROTULO_QUADRANTE.get(r.quadrante, r.quadrante)}"
                 f"{' ✅' if r.bate_cdi else ''}")
    exc = n[n["excluido"]]
    if len(exc):
        L.append(f"<i>Fora do ranking ({len(exc)}): " + ", ".join(exc["ticker"].astype(str)) + "</i>")
    # mudanças da semana
    datas = sorted(h["data_calculo"].unique())
    ini = [d for d in datas if d <= data - pd.Timedelta(days=7)]
    if ini:
        a = h[h["data_calculo"] == ini[-1]].set_index("ticker")["nota"]
        b = n.set_index("ticker")["nota"]
        d = (b - a).dropna().sort_values()
        sobe = [f"{t} {v:+.0f}" for t, v in d[d >= 5].iloc[::-1].items()]
        cai = [f"{t} {v:+.0f}" for t, v in d[d <= -5].items()]
        L += ["", "<b>Mudanças da semana</b>", f"⬆️ {', '.join(sobe) or 'nenhuma alta ≥ 5'}",
              f"⬇️ {', '.join(cai) or 'nenhuma queda ≥ 5'}"]
    arm_ = n[n["quadrante"] == "ARMADILHA DE VALOR"]
    L += ["", "<b>Armadilhas de valor</b> (baratas, mas piorando)",
          ", ".join(arm_["ticker"].astype(str)) or "nenhuma"]
    if mon is not None and len(mon.posicoes):
        L += ["", "<b>Carteira</b>"]
        for r in mon.desempenho.itertuples():
            L.append(f"{r.periodo}: {pct(r.carteira)} | CDI líq. {pct(r.cdi_liquido)} | Ibov {pct(r.ibovespa)} | "
                     f"setor {pct(r.setor)}")
        for r in mon.posicoes.itertuples():
            L.append(f"{r.status} {r.ticker}: {pct(r.resultado_pct)} · peso {pct(r.peso, False)}")
    L += ["", f"Saúde dos dados: {len(notas.alertas)} aviso(s) — detalhes na aba Saúde do Excel"]
    return "\n".join(L)
