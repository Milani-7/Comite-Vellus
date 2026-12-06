"""Dossiê da oportunidade (top N): JSON com schema estável (entrada do robô de modelagem) + Markdown legível.

Schema `vellus.dossie/1` — campos (nunca renomear; só acrescentar):
  schema, data, ticker, empresa, setor, perfil, rank, nota, confianca, quadrante, bate_cdi, retorno_implicito,
  pilares{pilar: {nota, peso, porque}}, numeros_chave[{indicador, nome, valor, formato, delta_ano, z_hist,
  percentil_pares}], o_que_mudou[str], riscos[str], eventos_recentes[{data, fonte, resumo, materialidade,
  direcao, link}], perguntas[str]
As perguntas são geradas por regras a partir dos números (nenhuma resposta é inventada: são para você responder).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pandas as pd

from vellus.config import RAIZ
from vellus.indicadores.dicionario import FORMATO, NOME
from vellus.pontuacao.motor import PILARES, ROTULO_QUADRANTE

SCHEMA = "vellus.dossie/1"
CHAVE = {
    "bancos": ["roe_12m", "pvp", "pvp_justo", "retorno_implicito", "npl", "cobertura", "formacao_npl_12m",
               "custo_do_risco", "eficiencia", "basileia", "cet1", "credito_cresc_12m", "dy_12m", "momentum_12_1"],
    "holding_banco": ["desconto_holding", "pvp", "dy_12m", "roe_12m", "retorno_implicito", "momentum_12_1"],
    "transmissao": ["ev_ebitda", "dl_ebitda", "dy_12m", "spread_dy_ntnb", "margem_ebitda", "payout_caixa",
                    "custo_divida", "retorno_implicito", "pct_transmissao", "momentum_12_1"],
}


def _limpo(v: Any) -> Any:
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d")
    if hasattr(v, "item"):
        return _limpo(v.item())
    return v


def _fmt(v: Any, ind: str) -> str:
    if v is None:
        return "n/d"
    f = FORMATO.get(ind, "num")
    if f == "pct":
        return f"{v:.1%}".replace(".", ",")
    if f == "x":
        return f"{v:.2f}x".replace(".", ",")
    if f == "brl":
        return f"R$ {v / 1e9:.2f} bi".replace(".", ",")
    return f"{v:.2f}".replace(".", ",")


def perguntas(e: pd.Series, lei: pd.DataFrame, eventos: list[dict], setor: str) -> list[str]:
    """Perguntas qualitativas por regra: aparecem quando um número pede contexto que os dados não dão."""
    P = []
    g = lambda k: e.get(k) if k in e and pd.notna(e.get(k)) else None  # noqa: E731
    dl = {r.indicador: r for r in lei.itertuples()}
    if setor == "bancos":
        if g("modalidade_mais_cresce"):
            P.append(f"O crescimento em {g('modalidade_mais_cresce')} é sustentável ou é apetite de risco fora do "
                     f"ciclo?")
        if (g("credito_cresc_12m") or 0) > 0.15:
            cresc = _fmt(g("credito_cresc_12m"), "credito_cresc_12m")
            P.append(f"A carteira cresceu {cresc} em 12 meses: com que garantias e em que safras?")
        if "npl" in dl and pd.notna(dl["npl"].delta_ano) and dl["npl"].delta_ano > 0.005:
            P.append("A alta da inadimplência é pontual (um setor/cliente) ou espalhada pela carteira?")
        if (g("cobertura") or 9) < 1.5:
            P.append("A cobertura está baixa: o banco precisará reforçar provisão (e cortar lucro) nos próximos tri?")
        if (g("roe_12m") or 0) > 0.2:
            P.append("O ROE acima de 20% tem algo não recorrente (crédito tributário, venda de ativo, reversão)?")
        if g("alerta_concentracao"):
            P.append(f"Concentração: {g('alerta_concentracao')} — qual o plano para esse segmento?")
        if (g("eficiencia") or 0) > 0.5:
            P.append("O índice de eficiência acima de 50%: há plano crível de corte de custos ou ganho de escala?")
    if setor == "transmissao":
        if (g("dl_ebitda") or 0) > 3.5:
            alav = _fmt(g("dl_ebitda"), "dl_ebitda")
            P.append(f"Dívida líquida/EBITDA em {alav}: qual o cronograma de desalavancagem?")
        if (g("payout_caixa") or 0) > 1:
            P.append("O payout está acima do lucro: os dividendos atuais se sustentam sem nova dívida?")
        P.append("Algum projeto em construção está atrasado ou acima do orçamento? (o atraso é estrutural?)")
        P.append("Quais concessões vencem nos próximos 10 anos e qual a chance de renovação/relicitação?")
    if setor == "holding_banco":
        P.append("O desconto da holding tem motivo para fechar (simplificação, recompra, venda de participação)?")
    if str(e.get("controle", "")).lower().startswith("est"):
        P.append("Há risco de uso político (crédito direcionado, dividendos, troca de gestão) no próximo ciclo?")
    for ev in eventos:
        if ev["materialidade"] >= 4 and ev["direcao"] != 1:
            P.append(f"Sobre “{ev['resumo'][:90]}”: o impacto é pontual ou muda a tese?")
            break
    P.append("O que precisaria acontecer para esta ação ser uma armadilha de valor daqui a um ano?")
    return P


def gerar(res: Any, notas: Any, eventos: pd.DataFrame, cfg: dict[str, Any], pasta: Path | None = None) -> list[Path]:
    n = cfg["saidas"]["dossie_top_n"]
    pasta = pasta or RAIZ / "saida" / "dossies"
    pasta.mkdir(parents=True, exist_ok=True)
    data = pd.Timestamp(res.data)
    t = notas.notas[notas.notas["rank_geral"].notna()].sort_values("rank_geral").head(n)
    emp = res.empresas.set_index("cnpj")
    arquivos = []
    for r in t.itertuples():
        e = emp.loc[r.cnpj] if r.cnpj in emp.index else pd.Series(dtype=object)
        lei = res.leituras[res.leituras["cnpj"] == r.cnpj]
        li = lei.set_index("indicador")
        nums = []
        for ind in CHAVE.get(r.setor, []):
            v = _limpo(e.get(ind)) if ind in e else None
            if v is None:
                continue
            nums.append({"indicador": ind, "nome": NOME.get(ind, ind), "valor": v, "formato": FORMATO.get(ind),
                         "delta_ano": _limpo(li.loc[ind, "delta_ano"]) if ind in li.index else None,
                         "z_hist": _limpo(li.loc[ind, "z_hist"]) if ind in li.index else None,
                         "percentil_pares": _limpo(li.loc[ind, "pct_pares"]) if ind in li.index else None})
        ev = eventos[(eventos["cnpj"] == r.cnpj) & (eventos["data_divulgacao"] > data - pd.Timedelta(days=60))
                     & (eventos["materialidade"] >= 2)] if len(eventos) else eventos
        evl = [{"data": _limpo(pd.Timestamp(x.data_divulgacao)), "fonte": x.fonte, "resumo": x.resumo,
                "materialidade": int(x.materialidade), "direcao": int(x.direcao), "link": x.link}
               for x in ev.sort_values("data_divulgacao", ascending=False).head(10).itertuples()]
        linha = notas.notas[notas.notas["cnpj"] == r.cnpj].iloc[0]
        riscos = [x for x in str(linha.get("porque_risco", "")).split("; ") if x]
        riscos += [a for a in res.alertas + notas.alertas if str(r.ticker) in a]
        if r.quadrante == "ARMADILHA DE VALOR":
            riscos.append("quadrante de armadilha de valor: barato, mas piorando")
        d = {
            "schema": SCHEMA, "data": data.strftime("%Y-%m-%d"), "ticker": r.ticker, "empresa": r.nome,
            "setor": r.setor, "perfil": r.perfil, "rank": int(r.rank_geral), "nota": round(float(r.nota), 1),
            "confianca": r.confianca, "quadrante": r.quadrante, "bate_cdi": bool(r.bate_cdi),
            "retorno_implicito": _limpo(r.retorno_implicito),
            "pilares": {p: {"nota": _limpo(linha.get(f"nota_{p}")), "peso": _limpo(linha.get(f"peso_{p}")),
                            "porque": linha.get(f"porque_{p}", "") or ""} for p in PILARES},
            "numeros_chave": nums,
            "o_que_mudou": [m for m in notas.mudancas if str(r.ticker) in m],
            "riscos": riscos, "eventos_recentes": evl,
            "perguntas": perguntas(e, lei, evl, r.setor),
        }
        base = pasta / f"{data:%Y-%m-%d}_{r.ticker}"
        base.with_suffix(".json").write_text(json.dumps(d, ensure_ascii=False, indent=1, default=str))
        base.with_suffix(".md").write_text(markdown(d))
        arquivos += [base.with_suffix(".json"), base.with_suffix(".md")]
    return arquivos


def markdown(d: dict[str, Any]) -> str:
    q = ROTULO_QUADRANTE.get(d["quadrante"], d["quadrante"])
    L = [f"# {d['ticker']} — {d['empresa']}", "",
         f"**#{d['rank']} do ranking em {d['data']}** · nota {d['nota']:.0f} · confiança {d['confianca']} · {q}"
         f"{' · bate o CDI' if d['bate_cdi'] else ''}", "", "## Por que entrou", ""]
    for p, v in d["pilares"].items():
        if v["nota"] is not None:
            porque = v["porque"] or ("saldo dos eventos classificados dos últimos 90 dias" if p == "eventos" else "—")
            L.append(f"- **{p}** {v['nota']:.0f}/100 (peso {v['peso']:.0%}): {porque}")
    L += ["", "## Números-chave e tendência", "", "| Indicador | Valor | Δ 12m | vs histórico (z) | percentil pares |",
          "|---|---|---|---|---|"]
    for x in d["numeros_chave"]:
        z = f"{x['z_hist']:+.1f}".replace(".", ",") if x["z_hist"] is not None else "—"
        pp = f"{x['percentil_pares']:.0%}" if x["percentil_pares"] is not None else "—"
        L.append(f"| {x['nome']} | {_fmt(x['valor'], x['indicador'])} | "
                 f"{_fmt(x['delta_ano'], x['indicador']) if x['delta_ano'] is not None else '—'} | {z} | {pp} |")
    L += ["", "## O que mudou", "", *([f"- {m}" for m in d["o_que_mudou"]] or ["- nada relevante desde a última "
                                                                               "rodada"])]
    L += ["", "## Riscos identificados", "", *([f"- {r}" for r in d["riscos"]] or ["- nenhum sinalizado"])]
    L += ["", "## Eventos recentes (60 dias)", ""]
    L += [f"- {e['data']} [{e['fonte']}] {e['resumo']} (materialidade {e['materialidade']}) — {e['link']}"
          for e in d["eventos_recentes"]] or ["- nenhum"]
    L += ["", "## Perguntas para você responder", "", *[f"{i + 1}. {p}" for i, p in enumerate(d["perguntas"])]]
    return "\n".join(L)
