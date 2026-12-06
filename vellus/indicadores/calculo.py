"""Cálculo dos indicadores numa data (point-in-time) → tabela `indicadores` no armazém + Excel.

Para cada empresa do universo do dia:
  1. fundamentos trimestrais (bancos: IF.data; transmissão e holdings: CVM) com as 4 leituras;
  2. valuation mensal (P/VP, P/L, DY, spread DY − NTN-B) com 10 anos de histórico para o z-score;
  3. mercado (liquidez, risco, momentum, retornos);
  4. checagem de valores absurdos (vira alerta e o número é descartado — falha alto, nunca inventa).
"""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.config import carregar
from vellus.indicadores import contabil, leituras, macro
from vellus.indicadores.precos import Precos, acoes_em, valor_de_mercado
from vellus.indicadores.setores import bancos, transmissao

IND_BANCOS = ["roe_12m", "roe_tri_anualizado", "roa_12m", "margem_financeira", "custo_do_risco", "eficiencia",
              "servicos_receita", "basileia", "cet1", "alavancagem", "folga_basileia", "capacidade_payout",
              "credito_depositos", "depositos_captacoes", "custo_captacao_pct_cdi", "credito_cresc_12m", "npl",
              "inad_90d", "cobertura", "formacao_npl_12m"]
IND_MODALIDADES = ["atraso_15d_pf", "atraso_15d_pj", "maior_modalidade_part", "part_pf"]
IND_CVM = ["lucro_12m", "roe_12m", "ebitda_12m", "margem_ebitda", "dl_ebitda", "dl_fco", "custo_divida",
           "payout_caixa", "equivalencia_lucro"]
IND_HOLDING = ["lucro_12m", "roe_12m", "payout_caixa", "equivalencia_lucro"]  # dívida/EBITDA não faz sentido aqui
IND_VALUATION = ["pvp", "pl_preco_lucro", "dy_12m", "spread_dy_ntnb"]
LIMITES = {"roe": ["roe_12m"], "pvp": ["pvp"], "dy": ["dy_12m", "dy_12m_liquido"], "basileia": ["basileia"]}


@dataclass
class Resultado:
    data: pd.Timestamp
    macro: dict[str, Any]
    macro_hist: pd.DataFrame
    empresas: pd.DataFrame          # uma linha por empresa, nível de todos os indicadores (larga)
    leituras: pd.DataFrame          # longa: empresa × indicador × 4 leituras
    alertas: list[str] = field(default_factory=list)
    saude: pd.DataFrame = field(default_factory=pd.DataFrame)


def universo_em(arm: Armazem, data: pd.Timestamp) -> pd.DataFrame:
    u = arm.ler("universo")
    u = u[u["data_universo"] <= data]
    if not len(u):
        raise RuntimeError(f"sem universo salvo até {data:%d/%m/%Y}")
    u = u[(u["data_universo"] == u["data_universo"].max()) & (u["motivo_fora"] == "")]
    return u[u["setor"].isin(["bancos", "holding_banco", "transmissao"])].reset_index(drop=True)


def classes(r: pd.Series) -> dict[str, str | None]:
    """Representante de cada classe (ON, PN, UNT), na ordem de liquidez em que o universo guardou."""
    todos = [r["ticker"]] + [t for t in str(r.get("outras_classes") or "").split(",") if t]
    on = next((t for t in todos if t.endswith("3")), None)
    pn = next((t for t in todos if t[-1] in "456" and not t.endswith("11")), None)
    unt = next((t for t in todos if t.endswith("11")), None)
    return {"ON": on, "PN": pn, "UNT": unt}


class Mercado:
    """Preços e valor de mercado em qualquer data (até a data de corte)."""

    def __init__(self, arm: Armazem, data: pd.Timestamp, uni: pd.DataFrame) -> None:
        self.p = Precos(arm, data)
        self.p.registrar_nomes(dict(zip(uni["ticker"].str[:4], uni["nome_pregao"], strict=False)))
        self.acoes = arm.ate("acoes_emitidas", data) if arm.existe("acoes_emitidas") else pd.DataFrame()
        self.acoes_b3 = arm.ler("acoes_b3") if arm.existe("acoes_b3") else pd.DataFrame(columns=["emissor", "total"])

    def preco(self, ticker: str | None, cnpj: str, d: pd.Timestamp) -> float | None:
        if not ticker:
            return None
        s = self.p.bruta(ticker, cnpj)["fechamento"].loc[:d]
        if not len(s) or s.index[-1] < d - pd.Timedelta(days=30):
            return None
        return float(s.iloc[-1])

    def valor(self, r: pd.Series, d: pd.Timestamp) -> float:
        if not len(self.acoes):
            return float("nan")
        q = acoes_em(self.acoes, self.acoes_b3, r["cnpj"], r["emissor"], d)
        if q is None:
            return float("nan")
        c = classes(r)
        p_on, p_pn = self.preco(c["ON"], r["cnpj"], d), self.preco(c["PN"], r["cnpj"], d)
        p_unt = self.preco(c["UNT"], r["cnpj"], d) if c["UNT"] and (p_on is None or p_pn is None) else None
        k = self.p.acoes_por_unit(c["UNT"]) if p_unt and c["UNT"] else None
        return valor_de_mercado(q[0], q[1], p_on, p_pn, p_unt, k)


def ultimo_ate(df: pd.DataFrame, d: pd.Timestamp, col_data: str = "data_divulgacao") -> pd.Series | None:
    x = df[df[col_data] <= d]
    return x.iloc[-1] if len(x) else None


def participacao_economica(acion: pd.DataFrame, holding: str, empresa: str) -> float:
    """Participação econômica da `holding` na `empresa` pelo FRE mais recente: direta + via sociedades
    intermediárias (ex.: Itaúsa → IUPAR → Itaú)."""
    a = acion[acion["cnpj"] == empresa]
    if not len(a):
        return 0.0
    ref = a[["dt_refer", "versao"]].drop_duplicates().sort_values(["dt_refer", "versao"]).iloc[-1]
    a = a[(a["dt_refer"] == ref["dt_refer"]) & (a["versao"] == ref["versao"])].set_index("id_acionista")

    def peso(i: str, prof: int = 0) -> float:
        if i not in a.index or prof > 5:
            return 0.0
        r = a.loc[i]
        if isinstance(r, pd.DataFrame):
            r = r.iloc[0]
        p = float(r["pct_total"]) if not pd.isna(r["pct_total"]) else 0.0
        return p if not r["id_relacionado"] else p * peso(r["id_relacionado"], prof + 1)

    return sum(peso(i) for i in a.index[a["cnpj_acionista"] == holding])


def calcular(data: str | dt.date | pd.Timestamp | None = None, arm: Armazem | None = None,
             universo: pd.DataFrame | None = None) -> Resultado:
    """`universo`: só no backtest (universo com deslistadas, para não ter viés de sobrevivência)."""
    cfg = carregar()
    arm = arm or Armazem()
    data = pd.Timestamp(data or dt.date.today()).normalize()
    alertas: list[str] = []
    uni = universo if universo is not None else universo_em(arm, data)
    mkt = Mercado(arm, data, uni)

    # ---------------------------------------------------------------- macro
    m = macro.macro_em(arm, data, cfg)
    meses = pd.date_range(data - pd.DateOffset(months=cfg["mercado"]["historico_valuation_meses"]), data, freq="ME")
    datas_hist = [*meses[meses < data], data]
    tes = arm.ate("tesouro", data) if arm.existe("tesouro") else arm.ate("ntnb", data)
    tes = tes[tes["titulo"].isin(macro.NTNB)]
    ntnb10 = {d: macro.taxa_por_prazo(tes, d, macro.NTNB, 10) for d in datas_hist}
    macro_hist = macro.historico_macro(arm, [d for d in datas_hist if d >= data - pd.DateOffset(months=36)])

    # ------------------------------------------------------ fundamentos
    sgs = arm.ate("macro_sgs", data)
    cdi_d = sgs[sgs["serie"] == "cdi_diario"].set_index("data")["valor"].sort_index() / 100
    cdi_12m = (1 + cdi_d).rolling(252, min_periods=200).apply(np.prod, raw=True) - 1
    ifd = arm.ate("ifdata", data)
    ind_b = bancos.indicadores(ifd, cdi_12m, cfg)
    ind_b["data_divulgacao"] = ind_b["data_base"] + pd.Timedelta(days=cfg["dados"]["ifdata_atraso_dias"])
    mod = bancos.resumo_modalidades(bancos.modalidades(ifd))
    if len(mod):
        ind_b = ind_b.merge(mod, on=["cnpj", "periodo"], how="left")
    conglo = ifd.drop_duplicates("cnpj").set_index("cnpj")["cod_inst"]
    dem = arm.sql("select * from demonstracoes where cnpj in (select unnest(?))", [list(uni["cnpj"])])
    ind_c = contabil.indicadores_basicos(dem, data)
    acion = arm.ate("acionistas", data) if arm.existe("acionistas") else pd.DataFrame()
    ibov = arm.ate("indices", data)
    ibov_s = ibov[ibov["indice"] == "IBOV"].set_index("data")["fechamento"].sort_index() if len(ibov) else None

    linhas, longo_tri, longo_mes = [], [], []
    for _, r in uni.iterrows():
        cnpj, setor = r["cnpj"], r["setor"]
        e: dict[str, Any] = {"ticker": r["ticker"], "nome": r["nome_pregao"], "setor": setor, "perfil": r["perfil"],
                             "cnpj": cnpj, "controle": r.get("controle"), "pct_transmissao": r.get("pct_transmissao")}
        usa_ifdata = setor == "bancos" and cnpj in set(ind_b["cnpj"])
        if usa_ifdata:
            f = ind_b[(ind_b["cnpj"] == cnpj) & (ind_b["data_divulgacao"] <= data)].sort_values("periodo")
            fonte_fund, cols = "IF.data", IND_BANCOS + [c for c in IND_MODALIDADES if c in f.columns]
            col_data = "data_base"
            if len(f):
                ult = f.iloc[-1]
                e |= {c: ult.get(c) for c in cols} | {"data_ref": ult["data_base"], "pl": ult["pl"],
                                                       "lucro_12m": ult["lucro_12m"]}
                e["maior_modalidade"] = ult.get("maior_modalidade")
                e["modalidade_mais_cresce"] = ult.get("modalidade_mais_cresce")
                e["alerta_concentracao"] = ult.get("alerta_concentracao")
                e["perfil"] = bancos.subgrupo_corrigido(r["perfil"], ult.get("part_pf"), ult.get("carteira_ativo"), cfg)
                irmaos = [c for c, k in conglo.items() if k == conglo.get(cnpj) and c != cnpj and c in set(uni["cnpj"])]
                if irmaos:
                    nomes = ", ".join(uni.loc[uni["cnpj"].isin(irmaos), "ticker"])
                    e["aviso"] = f"mesmo conglomerado prudencial de {nomes}: números do IF.data são do grupo todo"
        else:
            f = ind_c[(ind_c["cnpj"] == cnpj) & (ind_c["data_divulgacao"] <= data)].sort_values("dt_refer")
            fonte_fund, col_data = "CVM", "dt_refer"
            cols = IND_HOLDING if setor == "holding_banco" else IND_CVM
            if len(f):
                ult = f.iloc[-1]
                e |= {c: ult.get(c) for c in cols} | {
                    "data_ref": ult["dt_refer"], "pl": ult["pl"], "divida_liquida": ult["divida_liquida"],
                    "pl_nao_controladores": ult["pl_nao_controladores"], "fco_12m": ult["fco_12m"]}
        e["fonte_fundamentos"] = fonte_fund
        if not len(f):
            alertas.append(f"{r['ticker']}: sem fundamentos ({fonte_fund}) até {data:%d/%m/%Y}")
        else:
            idade = (data - e["data_ref"]).days
            if idade > 200:
                alertas.append(f"{r['ticker']}: último balanço é de {e['data_ref']:%d/%m/%Y} ({idade} dias)")
            for c in cols:
                if c in f.columns:
                    reg = f["regime"] if usa_ifdata and c in bancos.INDICADORES_COM_QUEBRA | set(IND_MODALIDADES) \
                        else "unico"
                    longo_tri.append(pd.DataFrame({"cnpj": cnpj, "setor": setor, "indicador": c, "data": f[col_data],
                                                   "valor": pd.to_numeric(f[c], errors="coerce"), "regime": reg}))

        # ------------------------------------------------------ mercado
        mm = mkt.p.mercado(r["ticker"], cnpj, ibov_s)
        e |= {k: v for k, v in mm.items()}
        e["valor_mercado"] = mkt.valor(r, data)
        e |= mkt.p.cortes_dividendo(r["ticker"], cnpj)
        if not mm:
            alertas.append(f"{r['ticker']}: menos de 30 pregões de histórico")
        elif mm.get("dy_12m") == 0:
            alertas.append(f"{r['ticker']}: nenhum provento com data-com nos últimos 12 meses (B3)")

        # ------------------------------------------------- valuation mensal
        serie = []
        df_aj = mkt.p.ajustada(r["ticker"], cnpj)
        for d in datas_hist:
            if not len(df_aj) or df_aj.index[0] > d:
                continue
            vm = mkt.valor(r, d)
            fd = ultimo_ate(f, d) if len(f) else None
            if fd is None or math.isnan(vm):
                continue
            dy = mkt.p.dy(r["ticker"], cnpj, df_aj, d)["dy_12m"]
            pl_ = fd.get("pl", np.nan)
            lucro = fd["lucro_12m"]
            serie.append({"data": d, "pvp": vm / pl_ if pl_ and pl_ > 0 else np.nan,
                          "pl_preco_lucro": vm / lucro if lucro and lucro > 0 else np.nan, "dy_12m": dy,
                          "spread_dy_ntnb": dy - ntnb10[d] if not math.isnan(ntnb10[d]) else np.nan})
        if serie:
            sv = pd.DataFrame(serie)
            for c in IND_VALUATION:
                longo_mes.append(pd.DataFrame({"cnpj": cnpj, "setor": setor, "indicador": c, "data": sv["data"],
                                               "valor": sv[c], "regime": "unico"}))
            ult = sv.iloc[-1]
            e |= {"pvp": ult["pvp"], "pl_preco_lucro": ult["pl_preco_lucro"], "spread_dy_ntnb": ult["spread_dy_ntnb"]}
        if e.get("aviso", "").startswith("mesmo conglomerado") and e["ticker"] != _lider(uni, conglo, cnpj, mkt, data):
            for c in ("pvp", "pl_preco_lucro"):
                e[c] = np.nan  # valor de mercado da empresa ≠ patrimônio do conglomerado inteiro
        if setor == "transmissao" and not math.isnan(e.get("valor_mercado", np.nan)):
            e |= transmissao.valuation(e["valor_mercado"], e.get("lucro_12m", np.nan), e.get("pl", np.nan),
                                       e.get("divida_liquida", np.nan), e.get("pl_nao_controladores", np.nan),
                                       e.get("ebitda_12m", np.nan), e.get("fco_12m", np.nan),
                                       e.get("dy_12m", np.nan), m["ntnb_10a"])
        if setor == "transmissao":
            # retorno de triagem (aproximação sem RAP): DY líquido + inflação esperada (receita corrigida por índice,
            # crescimento real zero). Sinalizado como aproximação no dicionário.
            e["retorno_implicito"] = e.get("dy_12m_liquido", np.nan) + m["ipca_esperado_12m"]
            e["retorno_vs_cdi"] = e["retorno_implicito"] - m["cdi_liquido"]
        linhas.append(e)

    emp = pd.DataFrame(linhas)
    _valuation_bancos(emp, ind_b, m, cfg)
    _holdings(emp, uni, acion, mkt, data)
    _mercado_relativo(emp, cfg)
    alertas += _absurdos(emp, cfg)
    alertas += [a for a in dict.fromkeys(mkt.p.alertas)]

    # ---------------------------------------------------------------- leituras
    lt = leituras.aplicar(pd.concat(longo_tri, ignore_index=True)) if longo_tri else pd.DataFrame()
    lm = leituras.aplicar(pd.concat(longo_mes, ignore_index=True), passos_ano=12, janela=120, passos_tri=3) \
        if longo_mes else pd.DataFrame()
    lt["frequencia"], lm["frequencia"] = "trimestral", "mensal"
    lei = pd.concat([lt, lm], ignore_index=True)
    lei = lei.merge(emp[["cnpj", "ticker", "perfil"]], on="cnpj", how="left")
    # o nível final de valuation é o do dia (já descartados os absurdos)
    for c in IND_VALUATION:
        mapa = emp.set_index("cnpj")[c] if c in emp else None
        if mapa is not None:
            sel = lei["indicador"] == c
            if sel.any():
                lei.loc[sel, "nivel"] = pd.to_numeric(lei.loc[sel, "cnpj"].map(mapa), errors="coerce").astype(float)
    # indicadores de mercado (sem histórico próprio): só nível e percentil entre pares
    merc_cols = ["liquidez_21d", "volatilidade_1a", "beta_1a", "retorno_1m", "retorno_3m", "retorno_12m",
                 "momentum_12_1", "momentum_rel_setor", "drawdown_52s", "dy_12m_liquido", "valor_mercado",
                 "pvp_justo", "gap_pvp", "retorno_implicito", "retorno_vs_cdi", "desconto_holding", "ev_ebitda",
                 "ev_fco", "cortes_dividendo_5a", "anos_pagando_5a", "div_cresc_medio_5a", "pct_transmissao"]
    extra = emp.melt(id_vars=["cnpj", "ticker", "setor", "perfil"], value_vars=[c for c in merc_cols if c in emp],
                     var_name="indicador", value_name="nivel").dropna(subset=["nivel"])
    extra["data"], extra["frequencia"] = data, "diária"
    extra["pct_pares"] = extra.groupby(["setor", "indicador"])["nivel"].rank(pct=True)
    extra["n_pares"] = extra.groupby(["setor", "indicador"])["nivel"].transform("count")
    lei = pd.concat([lei, extra], ignore_index=True)
    lei["data_calculo"] = data

    saude = _saude(arm, data)
    return Resultado(data, m, macro_hist, emp, lei, alertas, saude)


def _lider(uni: pd.DataFrame, conglo: pd.Series, cnpj: str, mkt: Mercado, data: pd.Timestamp) -> str:
    """No conglomerado com mais de uma listada, a de maior valor de mercado carrega o valuation."""
    grupo = uni[uni["cnpj"].map(conglo) == conglo.get(cnpj)]
    vals = {r["ticker"]: mkt.valor(r, data) for _, r in grupo.iterrows()}
    vals = {k: v for k, v in vals.items() if not math.isnan(v)}
    return max(vals, key=vals.__getitem__) if vals else ""


def _valuation_bancos(emp: pd.DataFrame, ind_b: pd.DataFrame, m: dict[str, Any], cfg: dict[str, Any]) -> None:
    """P/VP justo, gap e retorno implícito (bancos com IF.data)."""
    ke = bancos.ke_nominal(m["juro_real_longo"], m["ipca_esperado_12m"], cfg["macro"]["ke_premio"])
    g = (1 + cfg["macro"]["g_perpetuo_real"]) * (1 + m["ipca_esperado_12m"]) - 1
    n = cfg["bancos"]["roe_sustentavel_trimestres"]
    haircut = cfg["macro"]["roe_sustentavel_haircut"]
    for i, r in emp.iterrows():
        if r["fonte_fundamentos"] != "IF.data":
            continue
        hist = ind_b[(ind_b["cnpj"] == r["cnpj"]) & (ind_b["data_base"] <= r.get("data_ref"))]["roe_12m"].dropna()
        roe_s = float(hist.iloc[-n:].median()) * (1 - haircut) if len(hist) else np.nan
        justo = bancos.pvp_justo(roe_s, g, ke)
        payout_s = 1 - g / roe_s if roe_s and roe_s > g else np.nan
        emp.loc[i, ["ke", "g", "roe_sustentavel", "pvp_justo"]] = [ke, g, roe_s, justo]
        pvp = r.get("pvp")
        if pvp and not pd.isna(pvp):
            emp.loc[i, "gap_pvp"] = justo / pvp - 1
            ri = bancos.retorno_implicito(roe_s, pvp, payout_s, g)
            emp.loc[i, "retorno_implicito"] = ri
            emp.loc[i, "retorno_vs_cdi"] = ri - m["cdi_liquido"]


def _holdings(emp: pd.DataFrame, uni: pd.DataFrame, acion: pd.DataFrame, mkt: Mercado, data: pd.Timestamp) -> None:
    """Desconto de holding: participação econômica nas empresas listadas do universo × valor de mercado delas."""
    if not len(acion):
        return
    vm = emp.set_index("cnpj")["valor_mercado"]
    for i, r in emp[emp["setor"] == "holding_banco"].iterrows():
        nav, partes = 0.0, []
        for _, alvo in uni[uni["cnpj"] != r["cnpj"]].iterrows():
            p = participacao_economica(acion, r["cnpj"], alvo["cnpj"])
            if p > 0.01 and not pd.isna(vm.get(alvo["cnpj"])):
                nav += p * vm[alvo["cnpj"]]
                partes.append(f"{alvo['ticker']} {p:.1%}")
        if nav > 0 and not pd.isna(r["valor_mercado"]):
            emp.loc[i, "desconto_holding"] = 1 - r["valor_mercado"] / nav
            emp.loc[i, "participacoes"] = "; ".join(partes) + " (outros ativos não contados)"


def _mercado_relativo(emp: pd.DataFrame, cfg: dict[str, Any]) -> None:
    grupo = emp["setor"].replace({"holding_banco": "bancos"})
    if "momentum_12_1" in emp:
        emp["momentum_rel_setor"] = emp["momentum_12_1"] - emp.groupby(grupo)["momentum_12_1"].transform("mean")
    if "retorno_3m" in emp:
        emp["faca_caindo"] = (emp["retorno_3m"] < cfg["mercado"]["faca_queda_3m"]) & (emp["retorno_1m"] < 0)


def _absurdos(emp: pd.DataFrame, cfg: dict[str, Any]) -> list[str]:
    """Valor fora da faixa plausível (YAML `dados.limites_absurdos`) é descartado e vira alerta."""
    out = []
    for chave, cols in LIMITES.items():
        lo, hi = cfg["dados"]["limites_absurdos"][chave]
        for c in cols:
            if c not in emp:
                continue
            ruim = emp[c].notna() & ((emp[c] < lo) | (emp[c] > hi))
            for _, r in emp[ruim].iterrows():
                out.append(f"{r['ticker']}: {c} = {r[c]:.4g} fora da faixa [{lo}, {hi}] — descartado")
            emp.loc[ruim, c] = np.nan
    return out


def _saude(arm: Armazem, data: pd.Timestamp) -> pd.DataFrame:
    """Último dado de cada tabela (para ver fonte atrasada)."""
    col = {"cotacoes": "data", "macro_sgs": "data", "focus": "data_divulgacao", "tesouro": "data",
           "ifdata": "data_base",
           "demonstracoes": "dt_refer", "proventos": "data_com", "indices": "data", "eventos_ipe": "data_divulgacao",
           "acoes_emitidas": "dt_refer", "acionistas": "dt_refer"}
    linhas = []
    for t, c in col.items():
        if arm.existe(t):
            r = arm.sql(f"select max({c}) u, count(*) n from {t}")
            u = pd.Timestamp(r["u"][0])
            linhas.append({"tabela": t, "ultimo_dado": u, "dias": (data - u).days, "linhas": int(r["n"][0])})
    return pd.DataFrame(linhas)


def gravar(res: Resultado, arm: Armazem | None = None) -> int:
    """Guarda as leituras do dia na tabela `indicadores` (refaz o dia inteiro se rodar de novo)."""
    arm = arm or Armazem()
    novo = res.leituras.assign(data_divulgacao=res.data,
                               coletado_em=pd.Timestamp(dt.datetime.now(dt.UTC).replace(tzinfo=None)))
    novo["regime"] = novo["regime"].astype(str)
    antigo = arm.ler("indicadores")
    if len(antigo):
        antigo = antigo[antigo["data_calculo"] != res.data]
    arm.substituir("indicadores", pd.concat([antigo, novo], ignore_index=True))
    return len(novo)
