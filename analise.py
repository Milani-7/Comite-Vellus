"""
ANÁLISE — transforma dados brutos em indicadores e o comitê em nota.

1) Indicadores: últimos 12 meses (soma de 4 trimestres da CVM), tendências (agora vs 1 ano
   atrás) e múltiplos históricos (P/VP e EV/EBITDA de cada trimestre dos últimos 5 anos).
2) Pontuação híbrida: cada indicador vale 0-2 pontos pela régua absoluta (config.yaml) e
   pela posição relativa entre os pares do setor; a nota final é a média das duas.
3) Classificação com vetos: sem solidez ou sem liquidez, não há COMPRAR.
"""

import pandas as pd

import fontes_mercado as fm

ALIQUOTA_IR = 0.34
FAIXAS_SANAS = {  # valores fora disso são tratados como erro de dado
    "roe": (-1, 1), "margem_ebitda": (-1, 1), "roic": (-1, 1.5), "eficiencia": (0.1, 1.5),
    "basileia": (0.05, 0.6), "capital_principal": (0.03, 0.5), "dy": (0, 0.5), "pvp": (0.01, 20),
    "ev_ebitda": (0.1, 100), "cresc_receita": (-0.9, 5),
}


# =============================================================
# 1. INDICADORES
# =============================================================
def _consecutivos(datas):
    d = list(pd.to_datetime(datas))
    return all((b.year * 12 + b.month) - (a.year * 12 + a.month) == 3 for a, b in zip(d, d[1:]))


def ttm(f, campo, i, absoluto=False):
    """Soma dos 4 trimestres terminados na linha i (None se faltar algum)."""
    col = f"{campo}_q"
    if i < 3 or col not in f.columns:
        return None
    janela = f.iloc[i - 3:i + 1]
    if janela[col].isna().any() or not _consecutivos(janela["data"]):
        return None
    v = janela[col].abs() if absoluto else janela[col]
    return float(v.sum())


def _v(f, campo, i):
    if i < 0 or campo not in f.columns:
        return None
    x = f.iloc[i][campo]
    return None if pd.isna(x) else float(x)


def _soma(*xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) if xs else None


def _div(a, b):
    return a / b if a is not None and b not in (None, 0) else None


def _metricas_trimestre(setor, f, i):
    """Métricas de fundamentos na linha i (sem preço)."""
    r = {}
    pl, pl_ant = _v(f, "pl", i), _v(f, "pl", i - 4)
    lucro = ttm(f, "lucro", i)
    r["lucro_ttm"] = lucro
    r["pl"] = pl
    if setor == "bancos":
        pl_med = _soma(pl, pl_ant) / 2 if pl is not None and pl_ant is not None else pl
        r["roe"] = _div(lucro, pl_med)
        pdd = ttm(f, "pdd", i, absoluto=True)
        rec_int = ttm(f, "receita_interm", i)
        r["custo_credito"] = _div(pdd, rec_int)
        desp = _soma(ttm(f, "desp_pessoal", i, True), ttm(f, "desp_adm", i, True))
        receitas = _soma(ttm(f, "res_bruto_interm", i), pdd, ttm(f, "rec_servicos", i))
        r["eficiencia"] = _div(desp, receitas)
    else:
        receita = ttm(f, "receita", i)
        ebit = ttm(f, "ebit", i)
        da = ttm(f, "da", i, absoluto=True)
        ebitda = _soma(ebit, da) if ebit is not None else None
        divida = _soma(_v(f, "divida_cp", i), _v(f, "divida_lp", i)) or 0.0
        caixa = _soma(_v(f, "caixa", i), _v(f, "aplic_cp", i)) or 0.0
        r.update(receita=receita, ebit=ebit, ebitda=ebitda, divida=divida, caixa=caixa)
        r["margem_ebitda"] = _div(ebitda, receita)
        # Capital investido = PL + dívida líquida; com muito caixa, usa no mínimo metade do PL
        cap_inv = max((pl or 0) + divida - caixa, 0.5 * (pl or 0))
        r["roic"] = ebit * (1 - ALIQUOTA_IR) / cap_inv if ebit is not None and cap_inv > 0 else None
        if ebitda is not None:
            r["div_ebitda"] = (divida - caixa) / ebitda if ebitda > 0 else 99.0
        juros = ttm(f, "desp_fin", i, absoluto=True)
        if ebit is not None and juros is not None:
            r["cobertura_juros"] = ebit / juros if juros > 0 else 99.0
        fcf = _soma(ttm(f, "cfo", i), ttm(f, "capex", i))
        r["conversao_caixa"] = fcf / lucro if fcf is not None and lucro and lucro > 0 else None
    return r


def indice_corte(f, data_corte=None):
    """Última linha com resultado disponível (no backtest, só o que já tinha sido divulgado)."""
    if f is None or not len(f):
        return None
    ok = f["lucro_q"].notna() if "lucro_q" in f.columns else pd.Series(False, index=f.index)
    if data_corte is not None:
        ok &= pd.to_datetime(f["data"]) <= pd.Timestamp(data_corte)
    idx = [k for k, v in enumerate(ok) if v]
    return idx[-1] if idx else None


def calcular(setor, f, m, cap=None, data_corte=None, data_preco=None):
    """Todos os indicadores de uma empresa. f = trimestres da CVM; m = dados de mercado;
    cap = Basileia/Capital Principal (bancos). Devolve (indicadores, avisos)."""
    ind, avisos = {}, []
    f = f.reset_index(drop=True) if f is not None else pd.DataFrame()
    i = indice_corte(f, data_corte)
    data_preco = pd.Timestamp(data_preco) if data_preco is not None else (m["fech"].index[-1] if m else None)

    if m:
        ind["preco"] = fm.preco_em(m["fech"], data_preco)
        ind["dy"] = fm.dividend_yield(m, data_preco)
        f_liq = m["fech"][m["fech"].index <= data_preco]
        v_liq = m["volume"][m["volume"].index <= data_preco]
        ind["liquidez"] = fm.liquidez_media({"fech": f_liq, "volume": v_liq})
    if i is None:
        return ind, avisos

    agora = _metricas_trimestre(setor, f, i)
    um_ano = _metricas_trimestre(setor, f, i - 4) if i >= 4 else {}
    ind.update({k: v for k, v in agora.items()})
    ind["trimestre"] = pd.Timestamp(f.iloc[i]["data"]).strftime("%m/%Y")
    ind["lucro_ultimo_tri"] = _v(f, "lucro_q", i)

    # Tendências: hoje contra 1 ano atrás
    if setor == "bancos":
        if agora.get("roe") is not None and um_ano.get("roe") is not None:
            ind["roe_tend"] = agora["roe"] - um_ano["roe"]
        if agora.get("custo_credito") and um_ano.get("custo_credito"):
            ind["custo_credito_tend"] = agora["custo_credito"] / um_ano["custo_credito"] - 1
        cc = [_metricas_trimestre(setor, f, j).get("custo_credito") if j >= 3 else None for j in (i - 2, i - 1, i)]
        ind["custo_credito_subindo_2tri"] = None not in cc and cc[2] > cc[1] > cc[0]
    else:
        if agora.get("receita") and um_ano.get("receita") and um_ano["receita"] > 0:
            ind["cresc_receita"] = agora["receita"] / um_ano["receita"] - 1
        if agora.get("margem_ebitda") is not None and um_ano.get("margem_ebitda") is not None:
            ind["margem_tend"] = agora["margem_ebitda"] - um_ano["margem_ebitda"]
        fcf = [_soma(_v(f, "cfo_q", j), _v(f, "capex_q", j)) for j in (i - 1, i)]
        ind["fcf_negativo_2tri"] = None not in fcf and all(x < 0 for x in fcf)

    # Múltiplos: hoje e histórico de 5 anos (preço de fim de cada trimestre)
    if m and m.get("acoes_implicitas"):
        n_acoes = m["acoes_implicitas"]
        hist_mult, mult_atual = [], None
        for j in range(max(0, i - 20), i + 1):
            mt = agora if j == i else _metricas_trimestre(setor, f, j)
            data_j = data_preco if j == i else pd.Timestamp(f.iloc[j]["data"])
            p = fm.preco_em(m["fech"], data_j)
            if p is None:
                continue
            mcap = p * n_acoes
            if setor == "bancos":
                mult = mcap / mt["pl"] if mt.get("pl") and mt["pl"] > 0 else None
            else:
                eb = mt.get("ebitda")
                mult = (mcap + mt.get("divida", 0) - mt.get("caixa", 0)) / eb if eb and eb > 0 else None
            if mult is not None and mult > 0:
                if j == i:
                    mult_atual = mult
                else:
                    hist_mult.append(mult)
        campo = "pvp" if setor == "bancos" else "ev_ebitda"
        ind[campo] = mult_atual
        if len(hist_mult) >= 8:  # pelo menos 2 anos de histórico para a média valer
            ind[campo + "_media"] = float(pd.Series(hist_mult).mean())

    # Checagem de qualidade: valores absurdos viram "sem dado" e geram aviso
    for campo, (lo, hi) in FAIXAS_SANAS.items():
        v = ind.get(campo)
        if v is not None and not lo <= v <= hi:
            avisos.append(f"{campo} = {v:.3g} fora do normal; ignorado")
            ind[campo] = None
    if m and m.get("roe_yahoo") is not None and ind.get("roe") is not None and \
            abs(m["roe_yahoo"] - ind["roe"]) > 0.08:
        avisos.append(f"ROE diverge entre CVM ({ind['roe']:.1%}) e Yahoo ({m['roe_yahoo']:.1%})")
    return ind, avisos


def anexar_capital(ind, cap):
    """Junta Basileia e Capital Principal (IF.data) aos indicadores do banco."""
    if cap is not None:
        for k in ("basileia", "capital_principal"):
            v = cap.get(k)
            if v is not None and v == v:
                lo, hi = FAIXAS_SANAS[k]
                ind[k] = v if lo <= v <= hi else None
        ind["periodo_ifdata"] = cap.get("periodo")
    return ind


# =============================================================
# 2. PONTUAÇÃO
# =============================================================
MENOR_E_MELHOR = {"menor", "vs_media", "variacao"}


def valor_regra(ind, r):
    """Valor que o indicador usa na régua (ex.: desvio contra a média)."""
    v = ind.get(r["campo"])
    if v is None:
        return None
    if r["tipo"] == "vs_media":
        media = ind.get(r["campo"] + "_media")
        return v / media - 1 if media else None
    return v


def pontos_absolutos(v, r):
    t = r["tipo"]
    if t == "maior":
        a, b = r["limites"]
        return 2 if v >= a else 1 if v >= b else 0
    if t == "menor":
        a, b = r["limites"]
        return 2 if v <= a else 1 if v <= b else 0
    if t == "vs_media":
        lim = r["limite"]
        return 2 if v <= -lim else 1 if v <= lim else 0
    if t == "variacao":      # piora = subir (ex.: custo do crédito)
        f = r["faixa"]
        return 2 if v <= -f else 1 if v < f else 0
    if t == "delta":          # melhora = subir (ex.: ROE, margem)
        f = r["faixa"]
        return 2 if v >= f else 1 if v > -f else 0
    raise ValueError(f"tipo desconhecido: {t}")


def pontuar_setor(empresas, regras, cfg):
    """empresas: {ticker: indicadores}. Devolve {ticker: {indicador: (valor, pontos)}}."""
    modo = cfg.get("modo_pontuacao", "hibrido")
    minimo_pares = cfg.get("minimo_pares_relativo", 5)
    out = {t: {} for t in empresas}
    for r in regras:
        vals = {t: valor_regra(ind, r) for t, ind in empresas.items()}
        validos = {t: v for t, v in vals.items() if v is not None}
        ordem = None
        if modo != "absoluto" and len(validos) >= minimo_pares:
            s = pd.Series(validos)
            ordem = s.rank(pct=True, ascending=r["tipo"] not in MENOR_E_MELHOR)
        for t, v in vals.items():
            if v is None:
                out[t][r["nome"]] = (None, None)
                continue
            pa = pontos_absolutos(v, r)
            if ordem is not None:
                pr = 2 if ordem[t] > 2 / 3 else 1 if ordem[t] > 1 / 3 else 0
                p = pr if modo == "relativo" else (pa + pr) / 2
            else:
                p = pa
            out[t][r["nome"]] = (v, p)
    return out


def nota_e_pilares(pontos, regras, cfg):
    por_pilar = {}
    for r in regras:
        p = pontos[r["nome"]][1]
        if p is not None:
            por_pilar.setdefault(r["pilar"], []).append(p)
    todos = [p for l in por_pilar.values() for p in l]
    nota = round(sum(todos) / (2 * len(todos)) * 10, 1) if len(todos) >= cfg["minimo_indicadores"] else None
    pilares = {k: sum(v) / (2 * len(v)) for k, v in por_pilar.items()}
    return nota, pilares, len(todos)


def alertas(setor, ind, cfg, situacao_emissor=""):
    a, out = cfg["alertas"], []
    if "recupera" in str(situacao_emissor).lower():
        out.append(f"Situação na CVM: {situacao_emissor.title()}")
    if ind.get("lucro_ultimo_tri") is not None and ind["lucro_ultimo_tri"] < 0:
        out.append("Prejuízo no último trimestre")
    if setor == "bancos":
        if ind.get("basileia") is not None and ind["basileia"] < a["basileia_minima"]:
            out.append(f"Basileia abaixo de {a['basileia_minima']:.1%}")
        if ind.get("custo_credito_subindo_2tri"):
            out.append("Custo do crédito subindo há 2 trimestres")
    else:
        if ind.get("cobertura_juros") is not None and ind["cobertura_juros"] < a["cobertura_juros_minima"]:
            out.append(f"Cobertura de juros abaixo de {a['cobertura_juros_minima']}x")
        if ind.get("div_ebitda") is not None and ind["div_ebitda"] > a["div_ebitda_max_tech"]:
            out.append(f"Dív. líq./EBITDA acima de {a['div_ebitda_max_tech']}x")
        if ind.get("fcf_negativo_2tri"):
            out.append("Queima de caixa há 2 trimestres")
    return out


def classificar(nota, pilares, ind, lista_alertas, cfg):
    c = cfg["classificacao"]
    if lista_alertas:
        return "SAIR (ALERTA)"
    if nota is None:
        return "DADOS INSUFICIENTES"
    if nota >= c["comprar"]:
        sol = pilares.get("Solidez")
        if sol is None or sol < c["solidez_minima"]:
            return "MANTER (VETO SOLIDEZ)"
        liq = ind.get("liquidez")
        if liq is None or liq < cfg["liquidez_minima"]:
            return "MANTER (VETO LIQUIDEZ)"
        return "COMPRAR"
    return "MANTER" if nota >= c["manter"] else "SAIR/EVITAR"
