"""
BACKTEST — as regras do comitê teriam funcionado nos últimos 5 anos?

A cada trimestre, o robô "volta no tempo": usa só os resultados que já tinham sido
divulgados (corte no fim do trimestre, decisão 95 dias depois), aplica as mesmas regras do
config.yaml, compra em pesos iguais as ações em COMPRAR e segura até o próximo trimestre.
Sem nenhuma ação em COMPRAR, o dinheiro fica no CDI (como manda a política).

Limitação honesta: o universo é o de hoje (empresas que saíram da bolsa não entram),
o que tende a deixar o resultado um pouco otimista.
"""

import pandas as pd

import analise
import fontes_mercado as fm

DIAS_ATE_DECISAO = 95


def _retorno(m, ini, fim):
    a0, a1 = fm.preco_em(m["fech_aj"], ini), fm.preco_em(m["fech_aj"], fim)
    return a1 / a0 - 1 if a0 and a1 else None


def _cdi_periodo(cdi_dia, ini, fim):
    if cdi_dia is None or not len(cdi_dia):
        return None
    j = cdi_dia[(cdi_dia.index > pd.Timestamp(ini)) & (cdi_dia.index <= pd.Timestamp(fim))]
    return float((1 + j).prod() - 1)


def rodar(empresas, fund, merc, capital_hist, cfg, cdi_dia, anos=5):
    """empresas: lista de dicts {ticker, setor, cnpj}. Devolve (tabela por trimestre, resumo)."""
    hoje = pd.Timestamp.today().normalize()
    fins = pd.date_range(end=hoje - pd.Timedelta(days=DIAS_ATE_DECISAO), periods=anos * 4 + 1, freq="QE")
    decisoes = [(q, q + pd.Timedelta(days=DIAS_ATE_DECISAO)) for q in fins]
    linhas = []
    for (q, d), (_, d_prox) in zip(decisoes, decisoes[1:] + [(None, hoje)]):
        escolhidas, universo_ret = [], []
        for setor, sc in cfg["setores"].items():
            inds = {}
            for e in [x for x in empresas if x["setor"] == setor]:
                m = merc.get(e["ticker"])
                if not m or e["cnpj"] not in fund:
                    continue
                ind, _ = analise.calcular(setor, fund[e["cnpj"]], m, data_corte=q, data_preco=d)
                if setor == "bancos" and capital_hist is not None and len(capital_hist):
                    cap = capital_hist[(capital_hist["cnpj"] == e["cnpj"]) &
                                       (capital_hist["periodo"] == q.year * 100 + q.month)]
                    analise.anexar_capital(ind, cap.iloc[0].to_dict() if len(cap) else None)
                if ind.get("preco") is None:
                    continue
                inds[e["ticker"]] = ind
                r = _retorno(m, d, d_prox)
                if r is not None:
                    universo_ret.append(r)
            pts = analise.pontuar_setor(inds, sc["indicadores"], cfg)
            for tk, ind in inds.items():
                nota, pil, _ = analise.nota_e_pilares(pts[tk], sc["indicadores"], cfg)
                classe = analise.classificar(nota, pil, ind, analise.alertas(setor, ind, cfg), cfg)
                if classe == "COMPRAR":
                    escolhidas.append(tk)
        rets = [r for r in (_retorno(merc[t], d, d_prox) for t in escolhidas) if r is not None]
        cdi = _cdi_periodo(cdi_dia, d, d_prox)
        ret_c = sum(rets) / len(rets) if rets else cdi
        linhas.append({"Decisão": d.date(), "Até": d_prox.date(), "Ações em COMPRAR": ", ".join(escolhidas) or "(CDI)",
                       "Retorno Comitê": ret_c, "Retorno CDI": cdi,
                       "Retorno universo (pesos iguais)": sum(universo_ret) / len(universo_ret) if universo_ret else None})
    tab = pd.DataFrame(linhas)
    if not len(tab):
        return tab, {}

    def acum(col):
        s = tab[col].dropna()
        return float((1 + s).prod() - 1) if len(s) else None

    anos_efetivos = max((pd.Timestamp(tab["Até"].iloc[-1]) - pd.Timestamp(tab["Decisão"].iloc[0])).days / 365.25, 0.1)
    resumo = {k: acum(c) for k, c in (("comite", "Retorno Comitê"), ("cdi", "Retorno CDI"),
                                      ("universo", "Retorno universo (pesos iguais)"))}
    resumo["anual"] = {k: (1 + v) ** (1 / anos_efetivos) - 1 if v is not None else None for k, v in resumo.items()}
    validos = tab.dropna(subset=["Retorno Comitê", "Retorno CDI"])
    resumo["acerto"] = float((validos["Retorno Comitê"] > validos["Retorno CDI"]).mean()) if len(validos) else None
    resumo["anos"] = anos_efetivos
    return tab, resumo
