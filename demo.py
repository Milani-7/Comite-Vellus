"""
DADOS FICTÍCIOS para testar o robô inteiro sem internet:  python comite.py --demo
Nada daqui é usado na execução real.
"""

import datetime as dt
import random

import numpy as np
import pandas as pd


def _mercado(tk, setor):
    r = np.random.default_rng(abs(hash(tk)) % 2**32)
    dias = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=252 * 6)
    preco = 20 * np.exp(np.cumsum(r.normal(0.0003, 0.018, len(dias))))
    fech = pd.Series(preco, index=dias)
    div = pd.Series(dtype=float)
    if setor == "bancos":
        datas = dias[::21]
        div = pd.Series(fech.reindex(datas).values * r.uniform(0.004, 0.009), index=datas)
    aj = fech.copy()
    for d, v in div.items():  # ajuste simples por proventos
        aj[aj.index < d] *= 1 - v / fech[d]
    vol = pd.Series(r.uniform(2e4, 4e5, len(dias)) * (0.05 if tk.endswith("4") and r.random() < 0.3 else 1), index=dias)
    return {"nome": f"{tk} (DEMO)", "preco": float(fech.iloc[-1]), "market_cap": float(fech.iloc[-1]) * 1e9,
            "acoes_implicitas": 1e9, "fech": fech, "fech_aj": aj, "volume": vol, "dividendos": div,
            "roe_yahoo": None}


def _fundamentos(cnpj, setor):
    r = random.Random(cnpj)
    datas = pd.date_range(end=pd.Timestamp.today() - pd.Timedelta(days=60), periods=24, freq="QE")
    linhas = []
    base = r.uniform(2e9, 8e9)
    cresc = r.uniform(-0.01, 0.05)
    for k, d in enumerate(datas):
        esc = base * (1 + cresc) ** k * r.uniform(0.93, 1.07)
        if setor == "bancos":
            pl = esc * 8
            linhas.append({"cnpj": cnpj, "data": d, "pl": pl, "lucro_q": pl * r.uniform(0.025, 0.055),
                           "receita_interm_q": esc * 3, "pdd_q": -esc * r.uniform(0.3, 0.7),
                           "res_bruto_interm_q": esc * 1.5, "desp_pessoal_q": -esc * 0.4,
                           "desp_adm_q": -esc * r.uniform(0.3, 0.6), "rec_servicos_q": esc * 0.6})
        else:
            rec = esc / 4
            ebit = rec * r.uniform(0.05, 0.25)
            linhas.append({"cnpj": cnpj, "data": d, "receita_q": rec, "ebit_q": ebit, "da_q": rec * 0.05,
                           "desp_fin_q": -rec * r.uniform(0.005, 0.06), "lucro_q": ebit * r.uniform(-0.2, 0.7),
                           "cfo_q": ebit * r.uniform(0.3, 1.3), "capex_q": -rec * r.uniform(0.02, 0.1),
                           "pl": esc * 2, "divida_cp": esc * r.uniform(0, 0.4), "divida_lp": esc * r.uniform(0, 1),
                           "caixa": esc * r.uniform(0.1, 0.6), "aplic_cp": 0.0})
    return pd.DataFrame(linhas)


def _cdi_dia(desde, ate=None):
    dias = pd.bdate_range(pd.Timestamp(desde), pd.Timestamp(ate or dt.date.today()))
    return pd.Series((1.14) ** (1 / 252) - 1, index=dias)


def dados(cfg, saude):
    uni = pd.read_csv("universo.csv", dtype=str).fillna("")
    empresas = [{"ticker": r["ticker"], "setor": r["setor"], "nome": r["empresa"], "cnpj": f"{k:014d}",
                 "situacao_emissor": "EM RECUPERAÇÃO JUDICIAL" if r["ticker"] == "IFCM3" else "FASE OPERACIONAL",
                 "origem": "lista"} for k, r in uni.iterrows()]
    merc = {e["ticker"]: _mercado(e["ticker"], e["setor"]) for e in empresas}
    fund = {e["cnpj"]: _fundamentos(e["cnpj"], e["setor"]) for e in empresas}
    bancos = [e for e in empresas if e["setor"] == "bancos"]
    hoje = pd.Timestamp.today()
    periodos = [p.year * 100 + p.month for p in pd.date_range(end=hoje - pd.Timedelta(days=100), periods=22, freq="QE")]
    cap_hist = pd.DataFrame([{"cnpj": e["cnpj"], "periodo": p,
                              "basileia": random.Random(e["cnpj"] + str(p)).uniform(0.11, 0.19),
                              "capital_principal": random.Random(e["cnpj"] + "c" + str(p)).uniform(0.08, 0.15)}
                             for e in bancos for p in periodos])
    capital = cap_hist.sort_values("periodo").groupby("cnpj").last()
    trans = pd.DataFrame([
        {"data": hoje.normalize() - pd.Timedelta(days=180), "tipo": "compra", "ticker": "ITUB4", "quantidade": 10, "preco": 20.0},
        {"data": hoje.normalize() - pd.Timedelta(days=120), "tipo": "compra", "ticker": "TOTS3", "quantidade": 5, "preco": 21.0},
    ])
    eventos = [{"tipo": "Fato relevante", "ticker": "BBAS3", "descricao": "Pagamento de juros sobre capital próprio",
                "data": hoje, "link": ""},
               {"tipo": "Resultado novo (ITR)", "ticker": "TOTS3", "descricao": "referência 2026-09-30",
                "data": hoje, "link": ""}]
    for nome in ("CVM · cadastro", "CVM · tickers (FCA)", "Yahoo · preços", "CVM · demonstrações (ITR/DFP)",
                 "Banco Central · IF.data", "Banco Central · CDI"):
        saude.fonte(nome, True, "DEMO")
    return dict(empresas=empresas, recem=[], merc=merc, fund=fund, capital=capital, capital_hist=cap_hist,
                cdi=0.14, eventos=eventos, cdi_dia_fn=_cdi_dia, transacoes=trans)
