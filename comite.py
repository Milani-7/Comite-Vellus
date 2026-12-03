"""
COMITÊ VELLUS — robô diário de análise de ações (bancos e tecnologia, B3)

    python comite.py              -> execução diária com dados reais
    python comite.py --backtest   -> execução diária + backtest de 5 anos
    python comite.py --demo       -> teste completo com dados fictícios (sem internet)

Nada é digitado à mão: empresas, fundamentos, médias históricas, Basileia, recuperação
judicial, fatos relevantes e preços são buscados sozinhos. Suas compras e vendas chegam
pelo Telegram. O programa é só de análise: não envia ordens nem acessa corretora.
"""

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

import pandas as pd
import yaml

import analise
import backtest
import carteira
import fontes_mercado as fm
import mensageria
from saude import Saude

PASTA = Path(__file__).resolve().parent
DADOS = PASTA / "dados"
SAIDA = PASTA / "saida"
HISTORICO = DADOS / "historico_notas.csv"
ESTADO = DADOS / "estado.json"
DESCOBERTAS = DADOS / "universo_descoberto.csv"
AZUL = "0B1F3A"


def ler_config():
    with open(PASTA / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def ler_estado():
    try:
        return json.loads(ESTADO.read_text())
    except Exception:
        return {}


# =============================================================
# 1. UNIVERSO (semente + descoberta automática pela CVM)
# =============================================================
def montar_universo(cfg, saude, cad, mapa_tk):
    """Junta a lista-semente com as empresas que a CVM classifica nos dois setores."""
    semente = pd.read_csv(PASTA / "universo.csv", dtype=str).fillna("")
    semente["ticker"] = semente["ticker"].str.strip().str.upper()
    tk2cnpj = dict(zip(mapa_tk["ticker"], mapa_tk["cnpj"])) if mapa_tk is not None else {}
    empresas, cnpjs_vistos = [], set()
    sit = cad.set_index("cnpj") if cad is not None else None

    def situacao(cnpj):
        if sit is None or cnpj not in sit.index:
            return "", ""
        r = sit.loc[cnpj]
        return str(r["situacao"]), str(r["situacao_emissor"])

    raiz2cnpj = {}
    for tk, cn in tk2cnpj.items():
        raiz2cnpj.setdefault(tk[:4], cn)
    for _, r in semente.iterrows():
        cnpj = (r.get("cnpj", "").replace(".", "").replace("/", "").replace("-", "").strip()
                or tk2cnpj.get(r["ticker"]) or raiz2cnpj.get(r["ticker"][:4], ""))
        s, se = situacao(cnpj)
        if s and s.upper() != "ATIVO":
            saude.aviso(f"{r['ticker']} saiu do universo: registro na CVM está '{s}'")
            continue
        if cnpj and cnpj in cnpjs_vistos:
            continue  # duas classes da mesma empresa: fica a primeira da lista
        cnpjs_vistos.add(cnpj)
        empresas.append({"ticker": r["ticker"], "setor": r["setor"], "nome": r.get("empresa", ""),
                         "cnpj": cnpj, "situacao_emissor": se, "origem": "lista"})

    # Descoberta: companhias ativas na CVM, do setor, com ação negociada e ainda fora da lista
    novas = []
    if cad is not None and mapa_tk is not None:
        for setor, sc in cfg["setores"].items():
            cand = cad[cad["setor_cvm"].str.contains(sc["cvm_setor"], case=False, regex=True, na=False)
                       & cad["situacao"].str.upper().eq("ATIVO")]
            for _, c in cand.iterrows():
                if c["cnpj"] in cnpjs_vistos:
                    continue
                tks = sorted(mapa_tk.loc[mapa_tk["cnpj"] == c["cnpj"], "ticker"])
                tks = [t for t in tks if re.fullmatch(r"[A-Z]{4}(3|4|5|6|11)", t)]
                if not tks:
                    continue
                tk = next((t for t in tks if t.endswith("11")), None) or next((t for t in tks if t.endswith("3")), tks[0])
                cnpjs_vistos.add(c["cnpj"])
                empresas.append({"ticker": tk, "setor": setor, "nome": c["nome"].title(), "cnpj": c["cnpj"],
                                 "situacao_emissor": c["situacao_emissor"], "origem": "descoberta CVM"})
                novas.append(tk)
    ja_avisadas = set(pd.read_csv(DESCOBERTAS)["ticker"]) if DESCOBERTAS.exists() else set()
    recem = [t for t in novas if t not in ja_avisadas]
    if novas:
        DADOS.mkdir(exist_ok=True)
        pd.DataFrame({"ticker": sorted(set(novas) | ja_avisadas)}).to_csv(DESCOBERTAS, index=False)
    return empresas, recem


# =============================================================
# 2. COLETA DE DADOS
# =============================================================
def coletar(cfg, saude, modo_demo, fazer_backtest):
    if modo_demo:
        import demo
        return demo.dados(cfg, saude)

    import fontes_bcb
    import fontes_cvm

    cad = mapa = None
    try:
        cad = fontes_cvm.cadastro()
        saude.fonte("CVM · cadastro", True, f"{len(cad)} companhias")
    except Exception as e:
        saude.falha("CVM · cadastro", e)
    mapa_salvo = DADOS / "mapa_tickers.csv"
    try:
        mapa = fontes_cvm.tickers()
        saude.fonte("CVM · tickers (FCA)", len(mapa) > 0, f"{len(mapa)} códigos")
        if len(mapa):
            DADOS.mkdir(exist_ok=True)
            mapa.to_csv(mapa_salvo, index=False)
    except Exception as e:
        saude.falha("CVM · tickers (FCA)", e)
    if (mapa is None or not len(mapa)) and mapa_salvo.exists():  # plano B: último mapa que funcionou
        mapa = pd.read_csv(mapa_salvo, dtype=str)
        saude.aviso("Usando o último mapa de tickers salvo (CVM indisponível hoje)")
    empresas, recem = montar_universo(cfg, saude, cad, mapa)

    merc, sem = {}, []
    for e in empresas:
        try:
            merc[e["ticker"]] = fm.dados_mercado(e["ticker"])
        except Exception:
            sem.append(e["ticker"])
    saude.fonte("Yahoo · preços", len(merc) > 0, f"{len(merc)}/{len(empresas)} ações")
    if sem and len(merc):  # se nenhuma veio, a falha da fonte já diz tudo
        estado = ler_estado()
        ja = set(estado.get("sem_cotacao", []))
        novos = [t for t in sem if t not in ja]
        if novos:
            saude.aviso(f"Sem cotação (saiu da bolsa ou mudou de código; fica fora da análise): {', '.join(novos)}")
        saude.detalhe(f"Sem cotação hoje: {', '.join(sem)}")
        estado["sem_cotacao"] = sorted(set(sem))
        DADOS.mkdir(exist_ok=True)
        ESTADO.write_text(json.dumps(estado, indent=1))

    cnpjs = [e["cnpj"] for e in empresas if e["cnpj"]]
    fund = {}
    try:
        linhas = fontes_cvm.demonstracoes(cnpjs, anos=6, saude=saude)
        tab = fontes_cvm.series_trimestrais(linhas)
        fund = {c: g.reset_index(drop=True) for c, g in tab.groupby("cnpj")} if len(tab) else {}
        if len(tab):
            DADOS.mkdir(exist_ok=True)
            tab.to_csv(DADOS / "fundamentos.csv", index=False)
        saude.fonte("CVM · demonstrações (ITR/DFP)", len(fund) > 0, f"{len(fund)}/{len(cnpjs)} empresas com histórico")
    except Exception as e:
        saude.falha("CVM · demonstrações (ITR/DFP)", e)

    bancos = [e["cnpj"] for e in empresas if e["setor"] == "bancos" and e["cnpj"]]
    capital = capital_hist = None
    try:
        capital_hist = fontes_bcb.capital_bancos(bancos, n_trimestres=22 if fazer_backtest else 2, saude=saude)
        capital = capital_hist.sort_values("periodo").groupby("cnpj").last() if len(capital_hist) else None
    except Exception as e:
        saude.falha("Banco Central · IF.data", e)

    try:
        cdi = fontes_bcb.cdi_anual()
        saude.fonte("Banco Central · CDI", True, f"{cdi:.2%}")
    except Exception as e:
        cdi = cfg["cdi_reserva"]
        saude.falha("Banco Central · CDI", e)

    estado = ler_estado()
    desde = dt.date.fromisoformat(estado.get("ultima_execucao", str(dt.date.today() - dt.timedelta(days=7))))
    eventos = []
    por_cnpj = {e["cnpj"]: e["ticker"] for e in empresas}
    try:
        fr = fontes_cvm.fatos_relevantes(cnpjs, desde)
        eventos += [{"tipo": "Fato relevante", "ticker": por_cnpj.get(r["cnpj"], r["cnpj"]),
                     "descricao": r["assunto"], "data": r["data"], "link": r["link"]} for _, r in fr.iterrows()]
        rs = fontes_cvm.resultados_novos(cnpjs, desde)
        eventos += [{"tipo": f"Resultado novo ({r['tipo']})", "ticker": por_cnpj.get(r["cnpj"], r["cnpj"]),
                     "descricao": f"referência {r['referencia']}", "data": r["recebido"], "link": r["link"]}
                    for _, r in rs.iterrows()]
        saude.fonte("CVM · fatos relevantes e resultados", True, f"{len(eventos)} evento(s) desde {desde:%d/%m}")
    except Exception as e:
        saude.falha("CVM · fatos relevantes e resultados", e)

    return dict(empresas=empresas, recem=recem, merc=merc, fund=fund, capital=capital,
                capital_hist=capital_hist, cdi=cdi, eventos=eventos, cdi_dia_fn=fontes_bcb.cdi_diario)


# =============================================================
# 3. COMITÊ
# =============================================================
def avaliar_setores(cfg, saude, d):
    resultados, inds_todos = {}, {}
    for setor, sc in cfg["setores"].items():
        regras = sc["indicadores"]
        emps = [e for e in d["empresas"] if e["setor"] == setor and e["ticker"] in d["merc"]]
        inds = {}
        for e in emps:
            f = d["fund"].get(e["cnpj"])
            if f is None:
                saude.aviso(f"{e['ticker']}: sem demonstrações na CVM ({'CNPJ não encontrado' if not e['cnpj'] else 'CNPJ ' + e['cnpj']})")
            ind, avisos = analise.calcular(setor, f, d["merc"][e["ticker"]])
            if setor == "bancos":
                cap = d["capital"].loc[e["cnpj"]].to_dict() if d["capital"] is not None and e["cnpj"] in d["capital"].index else None
                analise.anexar_capital(ind, cap)
            for a in avisos:
                saude.detalhe(f"{e['ticker']}: {a}")
            inds[e["ticker"]] = ind
        pts = analise.pontuar_setor(inds, regras, cfg)
        linhas = []
        for e in emps:
            tk, ind = e["ticker"], inds[e["ticker"]]
            nota, pil, n = analise.nota_e_pilares(pts[tk], regras, cfg)
            al = analise.alertas(setor, ind, cfg, e["situacao_emissor"])
            classe = analise.classificar(nota, pil, ind, al, cfg)
            linha = {"Ticker": tk, "Empresa": e["nome"] or d["merc"][tk]["nome"], "Origem": e["origem"],
                     "Trimestre": ind.get("trimestre", "-")}
            for r in regras:
                v, p = pts[tk][r["nome"]]
                saude.contar(setor, r["nome"], v is not None)
                linha[r["nome"]] = v if v is not None else "SEM DADO"
                linha[r["nome"] + " (pts)"] = p if p is not None else "-"
            for nome_p in dict.fromkeys(r["pilar"] for r in regras):
                linha[f"Pilar {nome_p}"] = pil.get(nome_p, "-")
            linha.update({"Liquidez (R$/dia)": ind.get("liquidez"), "Indicadores c/ dado": f"{n}/{len(regras)}",
                          "Nota": nota if nota is not None else "-", "Classificação": classe,
                          "Alertas": "; ".join(al)})
            linhas.append(linha)
        df = pd.DataFrame(linhas)
        if len(df):
            df = df.assign(_o=pd.to_numeric(df["Nota"], errors="coerce")).sort_values("_o", ascending=False).drop(columns="_o")
        resultados[setor] = df
        inds_todos.update(inds)
    return resultados, inds_todos


def mudancas_e_historico(resultados, modo_demo):
    hoje = str(dt.date.today())
    partes = [df.assign(setor=s)[["Ticker", "setor", "Nota", "Classificação"]] for s, df in resultados.items() if len(df)]
    novo = pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()
    if len(novo):
        novo.columns = ["ticker", "setor", "nota", "classificacao"]
    hist = pd.read_csv(HISTORICO) if HISTORICO.exists() else None
    mud = pd.DataFrame(columns=["Ticker", "Antes", "Agora"])
    if hist is not None and len(novo):
        ant = hist[hist["data"] < hoje]
        if len(ant):
            ant = ant[ant["data"] == ant["data"].max()].set_index("ticker")["classificacao"]
            mud = pd.DataFrame([{"Ticker": r["ticker"], "Antes": ant[r["ticker"]], "Agora": r["classificacao"]}
                                for _, r in novo.iterrows() if r["ticker"] in ant.index and ant[r["ticker"]] != r["classificacao"]],
                               columns=["Ticker", "Antes", "Agora"])
    if not modo_demo and len(novo):
        DADOS.mkdir(exist_ok=True)
        base = hist[hist["data"] != hoje] if hist is not None else None
        pd.concat([base, novo.assign(data=hoje)]).to_csv(HISTORICO, index=False)
    return mud


# =============================================================
# 4. CARTEIRA
# =============================================================
def acompanhar_carteira(cfg, saude, d, modo_demo):
    trans = d.get("transacoes") if modo_demo else carteira.ler_transacoes()
    pos = carteira.posicoes(trans) if trans is not None and len(trans) else {}
    precos, fech, fech_aj = {}, {}, {}
    for tk in pos:
        m = d["merc"].get(tk)
        if m is None and not modo_demo:
            try:
                m = d["merc"][tk] = fm.dados_mercado(tk)
            except Exception as e:
                saude.aviso(f"Carteira: sem preço de {tk} ({str(e)[:50]})")
        if m:
            precos[tk] = (float(m["fech"].iloc[-1]), float(m["fech"].iloc[-2]) if len(m["fech"]) > 1 else None)
            fech[tk], fech_aj[tk] = m["fech"], m["fech_aj"]
    df, total = carteira.avaliar(pos, precos)
    cota = None
    if pos:
        try:
            ini = trans["data"].min().date()
            cdi_dia = d["cdi_dia_fn"](ini)
            cota = carteira.cota_vs_cdi(trans, fech, fech_aj, cdi_dia)
        except Exception as e:
            saude.falha("Carteira · cota vs CDI", e)
    return df, total, cota


# =============================================================
# 5. MENSAGEM
# =============================================================
def pct(x, casas=1):
    return "s/ dado" if x is None or x != x else f"{x:+.{casas}%}".replace(".", ",")


def brl(x):
    return f"R$ {x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def montar_mensagem(cfg, saude, d, resultados, mud, cart, total, cota, bt_resumo, modo_demo):
    a = cfg["alertas"]
    m = [f"🐑 <b>Comitê Vellus — {dt.date.today():%d/%m/%Y}</b>" + (" (DEMO)" if modo_demo else "")]
    pos = set(cart["Ticker"]) if len(cart) else set()

    m.append("\n<b>💼 Carteira</b>")
    if total["valor"]:
        m.append(f"{brl(total['valor'])} · hoje {pct(total['var_dia'])} · desde a compra {pct(total['retorno'])}")
        for _, p in cart.iterrows():
            m.append(f"  {p['Ticker']}: {pct(p['Var. dia'])} hoje · {pct(p['Retorno total'])} total")
        if cota:
            rel = f" ({cota['pct_cdi']:.0%} do CDI)" if cota.get("pct_cdi") is not None else ""
            m.append(f"📏 Cota desde {cota['inicio']:%d/%m/%Y}: {pct(cota['retorno'])} vs CDI {pct(cota['cdi'])}{rel}")
    else:
        m.append("Carteira vazia. Registre suas compras com /compra TICKER QTD PREÇO")

    alertas = []
    if total["var_dia"] is not None and total["var_dia"] <= -a["queda_dia_carteira"]:
        alertas.append(f"Carteira caiu {pct(total['var_dia'])} hoje")
    for _, p in cart.iterrows():
        if p["Var. dia"] is not None and p["Var. dia"] == p["Var. dia"] and p["Var. dia"] <= -a["queda_dia_acao"]:
            alertas.append(f"{p['Ticker']} caiu {pct(p['Var. dia'])} hoje")
    for df in resultados.values():
        if len(df):
            for _, r in df[df["Ticker"].isin(pos)].iterrows():
                if r["Classificação"].startswith("SAIR") or "VETO" in r["Classificação"]:
                    motivo = r["Alertas"] or f"nota {r['Nota']}"
                    alertas.append(f"{r['Ticker']} (sua) está em {r['Classificação']}: {motivo}")
    analisadas = sum(len(df) for df in resultados.values())
    if analisadas == 0:
        alertas.insert(0, "⚠️ Nenhuma empresa pôde ser analisada hoje (veja Saúde do robô). Tento de novo no próximo dia útil.")
    m.append("\n<b>🚨 Alertas</b>")
    m.extend(f"• {x}" for x in alertas) if alertas else m.append("Nenhum.")

    novas = set(mud.loc[mud["Agora"] == "COMPRAR", "Ticker"]) if len(mud) else set()
    ops = []
    for setor, df in resultados.items():
        if len(df):
            for _, r in df[(df["Classificação"] == "COMPRAR") & ~df["Ticker"].isin(pos)].iterrows():
                ops.append((r["Ticker"] not in novas, -float(r["Nota"]),
                            f"{'🆕 ' if r['Ticker'] in novas else ''}{r['Ticker']} ({setor}) · nota {r['Nota']}"))
    m.append("\n<b>🎯 Oportunidades (COMPRAR)</b>")
    m.extend(f"• {t}" for *_, t in sorted(ops)) if ops else m.append("Nenhuma hoje.")

    if len(mud):
        m.append("\n<b>🔄 Mudanças</b>")
        m.extend(f"• {r['Ticker']}: {r['Antes']} → {r['Agora']}" for _, r in mud.iterrows())

    if d.get("eventos"):
        m.append("\n<b>📰 Eventos na CVM</b>")
        for ev in sorted(d["eventos"], key=lambda x: str(x["data"]))[-15:]:
            link = f' <a href="{ev["link"]}">abrir</a>' if ev.get("link") else ""
            marca = "⭐ " if ev["ticker"] in pos else ""
            m.append(f"• {marca}{ev['ticker']} · {ev['tipo']}: {str(ev['descricao'])[:80]}{link}")

    if d.get("recem"):
        m.append("\n<b>🆕 Empresas novas no universo</b>")
        m.append(", ".join(d["recem"]) + " (descobertas no cadastro da CVM)")

    if bt_resumo:
        an = bt_resumo["anual"]
        m.append(f"\n<b>🧪 Backtest ({bt_resumo['anos']:.1f} anos)</b>")
        m.append(f"Comitê {pct(an['comite'])} a.a. · CDI {pct(an['cdi'])} a.a. · universo {pct(an['universo'])} a.a.")
        if bt_resumo.get("acerto") is not None:
            m.append(f"Bateu o CDI em {bt_resumo['acerto']:.0%} dos trimestres")

    probs = saude.problemas(cfg.get("cobertura_minima", 0.6))
    m.append("\n<b>🩺 Saúde do robô</b>")
    if probs:
        m.extend(f"• {p}" for p in probs[:12])
        if len(probs) > 12:
            m.append(f"• … e mais {len(probs) - 12} (aba Saúde do Excel)")
    else:
        m.append("✅ Todas as fontes e indicadores OK")
    m.append(f"\nCDI {d['cdi']:.2%}".replace(".", ",") + " · Excel completo anexo")
    return "\n".join(m)


# =============================================================
# 6. EXCEL
# =============================================================
def salvar_excel(cfg, saude, resultados, mud, cart, cota, eventos, bt_tab, modo_demo):
    SAIDA.mkdir(exist_ok=True)
    arq = SAIDA / f"comite_{dt.date.today()}{'_DEMO' if modo_demo else ''}.xlsx"
    crit = [{"Setor": s, "Pilar": r["pilar"], "Indicador": r["nome"], "Tipo": r["tipo"],
             "Régua": str(r.get("limites", r.get("limite", r.get("faixa"))))}
            for s, sc in cfg["setores"].items() for r in sc["indicadores"]]
    resumo = []
    for s, df in resultados.items():
        cont = df["Classificação"].value_counts() if len(df) else {}
        resumo.append({"Setor": s.capitalize(), "Empresas": len(df),
                       **{c: int(cont.get(c, 0)) for c in ["COMPRAR", "MANTER", "MANTER (VETO SOLIDEZ)",
                                                           "MANTER (VETO LIQUIDEZ)", "SAIR/EVITAR", "SAIR (ALERTA)",
                                                           "DADOS INSUFICIENTES"]}})
    with pd.ExcelWriter(arq, engine="openpyxl") as w:
        pd.DataFrame(resumo).to_excel(w, sheet_name="Resumo", index=False)
        cart.to_excel(w, sheet_name="Carteira", index=False)
        if cota:
            cota["serie"].to_excel(w, sheet_name="Cota vs CDI", index=False)
        for s, df in resultados.items():
            df.to_excel(w, sheet_name=s.capitalize(), index=False)
        mud.to_excel(w, sheet_name="Mudanças", index=False)
        pd.DataFrame(eventos or [], columns=["tipo", "ticker", "descricao", "data", "link"]).to_excel(w, sheet_name="Eventos", index=False)
        if bt_tab is not None and len(bt_tab):
            bt_tab.to_excel(w, sheet_name="Backtest", index=False)
        pd.DataFrame(saude.tabela()).to_excel(w, sheet_name="Saúde", index=False)
        pd.DataFrame(crit).to_excel(w, sheet_name="Critérios", index=False)
    _formatar(arq, cfg)
    return arq


def _formatar(arq, cfg):
    from openpyxl import load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = load_workbook(arq)
    cores = {"COMPRAR": "C6EFCE", "MANTER": "FFEB9C", "MANTER (VETO SOLIDEZ)": "FCD5B4",
             "MANTER (VETO LIQUIDEZ)": "FCD5B4", "SAIR/EVITAR": "FFC7CE", "SAIR (ALERTA)": "FF9999",
             "OK": "C6EFCE", "FALHA": "FF9999"}
    regras = [r for sc in cfg["setores"].values() for r in sc["indicadores"]]
    vezes = {r["nome"] for r in regras if r["campo"] in ("div_ebitda", "cobertura_juros")}
    pct_cols = ({r["nome"] for r in regras} - vezes) | {"Var. dia", "Retorno total", "Peso", "Retorno Comitê",
                                                        "Retorno CDI", "Retorno universo (pesos iguais)"} | \
               {f"Pilar {r['pilar']}" for r in regras}
    for ws in wb.worksheets:
        for c in ws[1]:
            c.fill, c.font = PatternFill("solid", fgColor=AZUL), Font(bold=True, color="FFFFFF")
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.freeze_panes = "B2"
        tit = [c.value for c in ws[1]]
        for linha in ws.iter_rows(min_row=2):
            for c in linha:
                t = tit[c.column - 1]
                if isinstance(c.value, float):
                    c.number_format = ("0.0" if t == "Nota" else "0.0%" if t in pct_cols else '0.0"x"' if t in vezes
                                       else "#,##0" if t == "Liquidez (R$/dia)" else "0.00")
                if c.value in cores and t in ("Classificação", "Agora", "Status"):
                    c.fill, c.font = PatternFill("solid", fgColor=cores[c.value]), Font(bold=True)
        for col in ws.columns:
            larg = max(len(str(c.value or "")) for c in col)
            ws.column_dimensions[col[0].column_letter].width = min(max(10, larg + 2), 45)
    wb.save(arq)


# =============================================================
# 7. EXECUÇÃO
# =============================================================
def rodar(modo_demo=False, fazer_backtest=False):
    cfg = ler_config()
    saude = Saude()
    print(f"\nCOMITÊ VELLUS — {dt.date.today()}{' (DEMO)' if modo_demo else ''}\n")
    d = coletar(cfg, saude, modo_demo, fazer_backtest)
    resultados, _ = avaliar_setores(cfg, saude, d)
    mud = mudancas_e_historico(resultados, modo_demo)
    cart, total, cota = acompanhar_carteira(cfg, saude, d, modo_demo)

    bt_tab = bt_resumo = None
    if fazer_backtest:
        try:
            ini = dt.date.today() - dt.timedelta(days=365 * 6)
            bt_tab, bt_resumo = backtest.rodar(d["empresas"], d["fund"], d["merc"], d.get("capital_hist"),
                                               cfg, d["cdi_dia_fn"](ini))
            saude.fonte("Backtest", len(bt_tab) > 0, f"{len(bt_tab)} trimestres simulados")
        except Exception as e:
            saude.falha("Backtest", e)

    arq = salvar_excel(cfg, saude, resultados, mud, cart, cota, d.get("eventos"), bt_tab, modo_demo)
    texto = montar_mensagem(cfg, saude, d, resultados, mud, cart, total, cota, bt_resumo, modo_demo)
    print("\n" + re.sub(r"<[^>]+>", "", texto))
    if mensageria.enviar(texto):
        mensageria.enviar_arquivo(arq, "Relatório completo do Comitê Vellus")
    elif mensageria.configurado():
        print("::warning::Telegram recusou a mensagem. Confira o segredo TELEGRAM_TOKEN (token revogado ou errado).")
    if not modo_demo:
        DADOS.mkdir(exist_ok=True)
        estado = ler_estado()
        estado["ultima_execucao"] = str(dt.date.today())
        ESTADO.write_text(json.dumps(estado, indent=1))
    print(f"\nExcel: {arq}")
    return arq


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Comitê Vellus")
    p.add_argument("--demo", action="store_true", help="teste com dados fictícios")
    p.add_argument("--backtest", action="store_true", help="roda também o backtest de 5 anos")
    a = p.parse_args()
    try:
        rodar(modo_demo=a.demo, fazer_backtest=a.backtest or os.environ.get("BACKTEST") == "1")
    except Exception as erro:  # nunca falhar em silêncio
        mensageria.enviar(f"❌ O Comitê Vellus falhou hoje.\n{erro.__class__.__name__}: {str(erro)[:300]}\n"
                          "Detalhes na aba Actions do GitHub.", html=False)
        raise
