# ruff: noqa: E501
"""Gera o modelo do Banco Pine (PINE4) no padrão docs/modelagem/PADRAO_MODELO.md.

Uso: uv run python modelos/PINE4/gerar_modelo.py
Histórico: relatórios de análise gerencial (base em modelos/PINE4/docs/). Fórmulas vivas; premissas em azul/amarelo
com fonte na coluna "Fonte / nota". Cenários só nas premissas que mudam o preço-alvo em mais de ~5% (testado).
"""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.utils import get_column_letter as L
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from vellus.armazenamento.armazem import Armazem
from vellus.modelagem import estilo as E
from vellus.modelagem.estilo import CHECK, FORMULA, INPUT, LINK, PCT_LINHA, PREMISSA, SOMA

PASTA = Path(__file__).parent
DOCS = PASTA / "docs"
TICKER, CNPJ = "PINE4", "62144175000120"
ANOS_H = [2022, 2023, 2024, 2025]
ANOS_P = list(range(2026, 2036))
ANOS = ANOS_H + ANOS_P
COL = {a: 3 + i for i, a in enumerate(ANOS)}  # C=2022 ... P=2035
CH = [L(COL[a]) for a in ANOS_H]
CP = [L(COL[a]) for a in ANOS_P]
C26, C27, CULT = L(COL[2026]), L(COL[2027]), L(COL[2035])
NOTA = COL[2035] + 3
LN = L(NOTA)
# cenários: só onde o teste mostrou impacto > ~5% no preço-alvo (ver analise.json / NOTAS.md)
CENARIOS = {"nim", "cor", "roet"}

REL = {
    "4T22": "2023-02-08_release_earnings-release-2022.txt",
    "4T23": "2024-02-08_release_relatorio-de-analise-gerencial-4t23.txt",
    "4T24": "2025-02-12_release_earnings-release-2024.txt",
    "4T25": "2026-02-09_release_relatorio-de-analise-gerencial-4t25.txt",
    "3T26": "2026-11-11_release_relatorio-de-analise-gerencial-3t26.txt",
}


def pagina(arquivo: str, padrao: str) -> int | None:
    pag = None
    for ln in (DOCS / arquivo).read_text(encoding="utf-8").splitlines():
        m = re.match(r"=== página (\d+) ===", ln)
        if m:
            pag = int(m.group(1))
        elif re.search(padrao, ln):
            return pag
    return None


def cita(tri: str, padrao: str = "", extra: str = "") -> str:
    p = pagina(REL[tri], padrao) if padrao and (DOCS / REL[tri]).exists() else None
    d = REL[tri][:10]
    return f"Relatório gerencial {tri} ({d[8:]}/{d[5:7]}/{d[:4]}){f', p. {p}' if p else ''}{' · ' + extra if extra else ''}"


# ----------------------------------------------------------------------------------------------- dados (R$ mi)
# DRE gerencial: (nome, [2022..2025], 9M26, 3T26). Sinais como na DRE.
DRE = [
    ("mfb", "Margem financeira bruta", [228.3, 490.6, 598.6, 1285.6], 2070.7, 874.5),
    ("cdc", "(-) Custo de crédito", [15.5, 8.9, -115.1, -427.9], -870.5, -401.0),
    ("serv", "Receitas de prestação de serviços", [51.2, 53.1, 82.0, 120.3], 91.6, 28.1),
    ("desp", "(-) Despesas de pessoal e administrativas", [-184.8, -213.2, -232.4, -294.6], -294.9, -103.5),
    ("trib", "(-) Despesas tributárias", [-17.4, -49.9, -30.0, -56.5], -103.7, -50.7),
    ("outr", "Outras receitas/despesas (inclui equivalência)", [0.9, 12.7, 42.1, 85.3], -50.8, -22.7),
    ("ir", "(-) IR e contribuição social", [-28.2, -75.1, -43.9, -142.1], -220.0, -79.8),
    ("plr", "(-) Participações nos lucros (PLR)", [-24.6, -46.1, -44.4, -126.5], -121.5, -59.7),
]
LL_REC = [40.9, 180.9, 258.2, 379.6]
CART = [6502.1, 9600.6, 14288.1, 17709.0]
CART_3T26 = 24593.0
VAREJO_25, ATACADO_25, VAREJO_3T, ATACADO_3T = 10570.0, 7139.0, 17801.0, 6792.0
PL = [869.0, 1028.9, 1227.2, 1408.0]
PL_3T26 = round(7.35 * 253.888724, 1)
RWA = [None, None, 11742.4, 15006.0]
RWA_3T26 = 20307.7
N1 = [None, None, 1240.0, 1647.0]
N1_3T26 = 2047.8
BASILEIA = [0.114, 0.138, 0.145, 0.150]
ACOES = 253.888724  # milhões (ON + PN), set/26


def mercado() -> dict:
    a = Armazem()
    preco = a.sql(f"select data, fechamento from cotacoes where ticker='{TICKER}' order by data desc limit 1")
    nt = a.sql("select data, taxa_compra from ntnb where vencimento='2035-05-15' and titulo='Tesouro IPCA+' "
               "order by data desc limit 1")
    fo = a.sql("select indicador, ano_referencia, mediana, data_divulgacao from focus where "
               "data_divulgacao=(select max(data_divulgacao) from focus)")
    selic = {int(r.ano_referencia): r.mediana / 100 for r in fo[fo.indicador == "Selic"].itertuples()}
    ipca = {int(r.ano_referencia): r.mediana / 100 for r in fo[fo.indicador == "IPCA"].itertuples()}
    p = a.sql(f"select data, fechamento from cotacoes where ticker='{TICKER}' and data >= current_date - 760")
    i = a.sql("select data, fechamento from indices where indice='IBOV' and data >= current_date - 760")
    x = pd.concat([p.set_index("data")["fechamento"], i.set_index("data")["fechamento"]], axis=1,
                  keys=["b", "i"], sort=True).dropna()
    x.index = pd.to_datetime(x.index)
    w = x.resample("W-FRI").last().pct_change().dropna()
    return {"preco": float(preco.fechamento.iloc[0]), "data_preco": pd.Timestamp(preco.data.iloc[0]),
            "ntnb": float(nt.taxa_compra.iloc[0]), "data_ntnb": pd.Timestamp(nt.data.iloc[0]), "selic": selic,
            "ipca": ipca, "data_focus": pd.Timestamp(fo.data_divulgacao.iloc[0]),
            "beta": float(w.cov().iloc[0, 1] / w["i"].var()), "n_semanas": len(w)}


def anos_h(ws, r, vals, tipo=INPUT, fmt=E.NUM, negrito=False):
    for k, v in enumerate(vals):
        if v is not None:
            E.celula(ws, f"{CH[k]}{r}", v, tipo, fmt, negrito)


def anos_p(ws, r, f, tipo=FORMULA, fmt=E.NUM, negrito=False, de=2026):
    for a in range(de, 2036):
        c, ant = L(COL[a]), L(COL[a] - 1)
        E.celula(ws, f"{c}{r}", f(c, ant), tipo, fmt, negrito)


def premissas(ws, r, vals, fmt=E.PCT, de=2027):
    for a, v in zip(range(de, 2036), vals, strict=True):
        E.celula(ws, f"{L(COL[a])}{r}", v, PREMISSA, fmt)


def gerar(saida: Path | None = None, analise: dict | None = None, cenarios: set | None = None) -> tuple[Path, dict]:
    cen_on = CENARIOS if cenarios is None else cenarios
    E.usar_cores("6D1A36", "B04A68", "8C2846")  # bordô do Banco Pine
    m = mercado()
    hoje = pd.Timestamp.today().normalize()
    wb = Workbook()
    wb.remove(wb.active)
    como, revisar, org, info = (wb.create_sheet(n) for n in ("Como ler", "O que revisar", "Organization", "Information"))
    bu, val, fsm, hist = (wb.create_sheet(n) for n in ("Build Up", "Valuation", "FSM", "Histórico"))
    larg = {"A": 3.7, "B": 48, **{L(c): 10.5 for c in range(3, NOTA - 1)}, L(NOTA - 1): 2, LN: 95}

    # =========================================================================== Histórico
    ws = hist
    E.preparar(ws, E.CORES_ABA["demonstracoes"], larg, "C4")
    E.cabecalho(ws, 3, "em R$ milhões", [*ANOS_H, "9M26", "3T26"], n_hist=6, col_nota=NOTA)
    H9, H3 = L(COL[2026]), L(COL[2027])
    H: dict[str, int] = {}
    r = 5
    E.secao(ws, r, "DRE gerencial (relatórios de análise gerencial)", NOTA)
    r += 2
    for key, nome, h, n9, n3 in DRE:
        H[key] = r
        E.rotulo(ws, r, nome, recuo=1)
        anos_h(ws, r, h)
        E.celula(ws, f"{H9}{r}", n9, INPUT)
        E.celula(ws, f"{H3}{r}", n3, INPUT)
        r += 1
        if key == "cdc":
            H["mfl"] = r
            E.rotulo(ws, r, "(=) Margem financeira líquida", negrito=True)
            for c in [*CH, H9, H3]:
                E.celula(ws, f"{c}{r}", f"={c}{H['mfb']}+{c}{H['cdc']}", SOMA)
            r += 1
        if key == "outr":
            H["ro"] = r
            E.rotulo(ws, r, "(=) Resultado operacional", negrito=True)
            for c in [*CH, H9, H3]:
                E.celula(ws, f"{c}{r}", f"=SUM({c}{H['mfl']}:{c}{H['outr']})", SOMA)
            r += 1
    H["ll"] = r
    E.rotulo(ws, r, "(=) Lucro líquido", negrito=True)
    for c in [*CH, H9, H3]:
        E.celula(ws, f"{c}{r}", f"={c}{H['ro']}+{c}{H['ir']}+{c}{H['plr']}", SOMA)
    r += 1
    H["llrec"] = r
    E.rotulo(ws, r, "Lucro líquido recorrente (reportado)", recuo=1)
    anos_h(ws, r, LL_REC)
    E.celula(ws, f"{H9}{r}", 500.8, INPUT)
    E.celula(ws, f"{H3}{r}", 185.2, INPUT)
    E.nota(ws, H["mfb"], NOTA, "2022: " + cita("4T22", r"Margem Financeira Bruta 54") + " · 2023: " + cita("4T24", r"Margem Financeira Líquida 150")
           + " (MFB 2023 = margem líquida − resultado com PDD) · 2024–2025: " + cita("4T25", r"Margem Financeira Bruta 102")
           + " · 9M26/3T26: " + cita("3T26", r"DEMONSTRAÇÃO GERENCIAL"))
    E.nota(ws, H["desp"], NOTA, "Até 2025 o banco publicava pessoal + administrativas juntas; 2026 separa (pessoal 150,6 + adm 144,3 no 9M26)")
    E.nota(ws, H["outr"], NOTA, "2025 inclui R$73,9 mi de receita não recorrente no 4T25 (lucro recorrente 379,6)")
    E.nota(ws, H["ll"], NOTA, "2024 calculado = 257,0 vs 258,2 reportado (arredondamentos/reclassificação do relatório de 2025)")
    r += 3
    E.secao(ws, r, "Balanço, carteira e capital", NOTA)
    r += 2
    for key, nome, h, v3, fmt, fonte in [
        ("cart", "Carteira de crédito expandida", CART, CART_3T26, E.NUM, cita("3T26", r"Carteira de crédito expandida 17")),
        ("var", "  Varejo colateralizado (consignado)", [None, None, None, VAREJO_25], VAREJO_3T, E.NUM, cita("3T26", r"CARTEIRA DE VAREJO")),
        ("ata", "  Atacado", [None, None, None, ATACADO_25], ATACADO_3T, E.NUM, cita("3T26", r"EVOLUÇÃO DA CARTEIRA DE ATACADO")),
        ("pl", "Patrimônio líquido", PL, PL_3T26, E.NUM, "Set/26 = VPA R$7,35 × 253,9 mi ações (follow-on de R$246 mi em mar/26)"),
        ("rwa", "Ativos ponderados pelo risco (RWA)", RWA, RWA_3T26, E.NUM, cita("3T26", r"Ativos ponderados pelo risco")),
        ("n1", "Patrimônio de referência Nível I", N1, N1_3T26, E.NUM, "Inclui instrumentos perpétuos (AT1), por isso > PL"),
        ("bas", "Índice de Basileia", BASILEIA, 0.128, E.PCT, ""),
    ]:
        H[key] = r
        E.rotulo(ws, r, nome)
        anos_h(ws, r, h, fmt=fmt)
        E.celula(ws, f"{H9}{r}", v3, INPUT, fmt)
        E.nota(ws, r, NOTA, fonte)
        r += 1
    E.nota(ws, H["cart"] - 1, NOTA, "Coluna 9M26 = posição em 30/09/2026")
    HH = H

    # =========================================================================== Build Up
    ws = bu
    E.preparar(ws, E.CORES_ABA["build"], larg, "C4")
    ws["C2"] = "SWITCH"
    ws["C2"].font = E.fonte(b=True)
    ws["D2"] = "Base Case"
    ws["D2"].font = E.fonte(E.AZUL, b=True)
    ws["D2"].fill = E.PatternFill("solid", fgColor=E.AMARELO)
    ws["D2"].border = E.TB
    dv = DataValidation(type="list", formula1='"Base Case,Upside Case,Downside Case"', allow_blank=False)
    ws.add_data_validation(dv)
    dv.add("D2")
    E.cabecalho(ws, 3, "em R$ milhões", ANOS, n_hist=4, col_nota=NOTA)
    B: dict[str, int] = {}
    r = 5
    E.secao(ws, r, "2026E = 9M26 realizado + 4T26 estimado", NOTA)
    r += 1
    for j, t in enumerate(["9M26", "3T26", "Cresc. 4T vs 3T", "4T26E", "2026E"]):
        c = ws.cell(r, 3 + j, t)
        c.font = E.fonte(b=True)
        c.border = E.BAIXO
    r += 1
    for key, nome, *_ in DRE:
        B[key + "_26"] = r
        E.rotulo(ws, r, nome, recuo=1)
        E.celula(ws, f"C{r}", f"='Histórico'!{H9}{HH[key]}", LINK)
        E.celula(ws, f"D{r}", f"='Histórico'!{H3}{HH[key]}", LINK)
        E.celula(ws, f"E{r}", 0.0, PREMISSA, E.PCT)
        E.celula(ws, f"F{r}", f"=D{r}*(1+E{r})")
        E.celula(ws, f"G{r}", f"=C{r}+F{r}", SOMA)
        r += 1
    E.nota(ws, B["mfb_26"], NOTA, "🟢 4T26 = ritmo do 3T26 (já com a carteira de set/26); conservador dado o crescimento de 13% no 3T")
    r += 1

    def cenario(r0, nome, base, up, down, fonte, chave, fmt=E.PCT):
        """Premissa com 3 cenários se `chave` estiver em CENARIOS, senão premissa única (Base)."""
        if chave not in cen_on:
            E.rotulo(ws, r0, nome, italico=True)
            premissas(ws, r0, base, fmt)
            E.nota(ws, r0, NOTA, fonte + " · sem cenário (teste: impacto < 5% no preço-alvo)")
            return r0, r0 + 1
        E.rotulo(ws, r0, nome + " (cenário em uso)", italico=True)
        for j, (cen, vals) in enumerate([("Base Case", base), ("Upside Case", up), ("Downside Case", down)]):
            E.rotulo(ws, r0 + 1 + j, cen, recuo=2)
            premissas(ws, r0 + 1 + j, vals, fmt)
        for a in range(2027, 2036):
            c = L(COL[a])
            E.celula(ws, f"{c}{r0}", f"=INDEX({c}{r0 + 1}:{c}{r0 + 3},MATCH($D$2,$B{r0 + 1}:$B{r0 + 3},0))", PCT_LINHA, fmt)
        E.nota(ws, r0, NOTA, fonte)
        return r0, r0 + 4

    # ---- carteira
    E.secao(ws, r, "Carteira de crédito expandida", NOTA)
    r += 2
    B["cart"] = r
    E.rotulo(ws, r, "Carteira expandida (fim do ano)", negrito=True)
    anos_h(ws, r, [f"='Histórico'!{c}{HH['cart']}" for c in CH], LINK, negrito=True)
    E.celula(ws, f"{C26}{r}", f"='Histórico'!{H9}{HH['cart']}*1.05", FORMULA, E.NUM, True)
    E.nota(ws, r, NOTA, "2026E = set/26 × 1,05 (4T ~ metade do ritmo do 3T26, já que a securitização de R$1,5 bi do INSS em out/26 tira carteira do balanço)")
    r += 1
    B["cart_g"] = r
    E.rotulo(ws, r, "YoY Growth", italico=True)
    r += 1
    B["cart_cr"], r = cenario(r, "Crescimento da carteira", [.28, .22, .18, .15, .13, .11, .10, .09, .09],
                              [.32, .26, .21, .17, .14, .12, .10, .09, .09], [.18, .14, .12, .10, .09, .08, .08, .08, .08],
                              "🟡 +48% (2024), +24% (2025), +44% em 12m até set/26. Desacelera: o limite é o capital (ver FSM, Nível I) "
                              "e o mercado de consignado privado ainda é novo. " + cita("3T26", r"CARTEIRA DE CRÉDITO EXPANDIDA · POR"), "cart")
    for a in range(2027, 2036):
        c, ant = L(COL[a]), L(COL[a] - 1)
        E.celula(ws, f"{c}{B['cart']}", f"={ant}{B['cart']}*(1+{c}{B['cart_cr']})", FORMULA, E.NUM, True)
    for a in ANOS[1:]:
        c, ant = L(COL[a]), L(COL[a] - 1)
        E.celula(ws, f"{c}{B['cart_g']}", f"={c}{B['cart']}/{ant}{B['cart']}-1", PCT_LINHA, E.PCT)
    B["cart_med"] = r
    E.rotulo(ws, r, "Carteira média")
    for a in ANOS[1:]:
        c, ant = L(COL[a]), L(COL[a] - 1)
        E.celula(ws, f"{c}{r}", f"=AVERAGE({ant}{B['cart']},{c}{B['cart']})")
    r += 2

    # ---- margem e custo de crédito
    E.secao(ws, r, "Margem (NIM) e custo de crédito sobre a carteira média", NOTA)
    r += 2
    B["mfb_rec"] = r
    E.rotulo(ws, r, "Margem financeira bruta", negrito=True)
    r += 1
    B["nim_h"] = r
    E.rotulo(ws, r, "MFB / carteira média (histórico e 2026E)", italico=True)
    r += 1
    B["nim"], r = cenario(r, "MFB / carteira média", [.125, .12, .115, .11, .105, .10, .10, .10, .10],
                          [.135, .13, .125, .12, .115, .11, .11, .11, .11], [.11, .10, .095, .09, .09, .085, .085, .085, .085],
                          "🔴 Saltou de ~4% (2024) para ~13% (2026E) com a 'rota do yield' (consignado privado e cartões). Converge para "
                          "~10%: Selic cai (barateia o funding) mas a competição no consignado privado aperta o spread. "
                          + cita("3T26", r"NIM, Custo de Crédito e Qualidade"), "nim")
    B["cdc_rec"] = r
    E.rotulo(ws, r, "(-) Custo de crédito", negrito=True)
    r += 1
    B["cor_h"] = r
    E.rotulo(ws, r, "Custo de crédito / carteira média (histórico e 2026E)", italico=True)
    r += 1
    B["cor"], r = cenario(r, "Custo de crédito / carteira média", [.060, .058, .056, .054, .052, .05, .05, .05, .05],
                          [.050, .048, .046, .045, .044, .043, .043, .043, .043], [.075, .07, .066, .062, .06, .058, .058, .058, .058],
                          "🔴 Subiu de ~0,8% (2024) para ~5,5% (9M26) e 6,9% no 3T26 com o mix de maior risco; over-90 foi a 3,7%. "
                          "Safras do consignado privado ainda maturando. " + cita("3T26", r"O over-90 consolidado"), "cor")
    for a in ANOS:
        c, ant = L(COL[a]), L(COL[a] - 1)
        if a in ANOS_H:
            E.celula(ws, f"{c}{B['mfb_rec']}", f"='Histórico'!{c}{HH['mfb']}", LINK, E.NUM, True)
            E.celula(ws, f"{c}{B['cdc_rec']}", f"='Histórico'!{c}{HH['cdc']}", LINK, E.NUM, True)
        elif a == 2026:
            E.celula(ws, f"{c}{B['mfb_rec']}", f"=G{B['mfb_26']}", FORMULA, E.NUM, True)
            E.celula(ws, f"{c}{B['cdc_rec']}", f"=G{B['cdc_26']}", FORMULA, E.NUM, True)
        else:
            E.celula(ws, f"{c}{B['mfb_rec']}", f"={c}{B['nim']}*{c}{B['cart_med']}", FORMULA, E.NUM, True)
            E.celula(ws, f"{c}{B['cdc_rec']}", f"=-{c}{B['cor']}*{c}{B['cart_med']}", FORMULA, E.NUM, True)
        if a > 2022 and a <= 2026:
            E.celula(ws, f"{c}{B['nim_h']}", f"={c}{B['mfb_rec']}/{c}{B['cart_med']}", PCT_LINHA, E.PCT)
            E.celula(ws, f"{c}{B['cor_h']}", f"=-{c}{B['cdc_rec']}/{c}{B['cart_med']}", PCT_LINHA, E.PCT)
    r += 1
    B["nimaj"] = r
    E.rotulo(ws, r, "Margem ajustada ao risco (MFB − custo de crédito) / carteira média", negrito=True)
    for a in ANOS[1:]:
        c = L(COL[a])
        E.celula(ws, f"{c}{r}", f"=({c}{B['mfb_rec']}+{c}{B['cdc_rec']})/{c}{B['cart_med']}", FORMULA, E.PCT, True)
    E.nota(ws, r, NOTA, "É o que sobra da carteira depois das perdas: o número que realmente importa num banco de crédito")
    r += 3

    # ---- demais linhas
    E.secao(ws, r, "Serviços, despesas, impostos e distribuição", NOTA)
    r += 2
    B["serv_g"] = r
    E.rotulo(ws, r, "Crescimento das receitas de serviços", italico=True)
    premissas(ws, r, [.12, .11, .10, .09, .09, .08, .08, .07, .07])
    E.nota(ws, r, NOTA, "🟡 +47% (2025), +8% (9M26); mercado de capitais e seguros ainda pequenos")
    r += 1
    B["desp_g"] = r
    E.rotulo(ws, r, "Crescimento das despesas de pessoal e administrativas", italico=True)
    premissas(ws, r, [.18, .15, .13, .11, .10, .09, .08, .07, .07])
    E.nota(ws, r, NOTA, "🟡 +27% (2025), +41% (9M26, inclui AmigoZ). Cresce menos que a receita: alavancagem operacional (eficiência 19%)")
    r += 1
    B["trib_pct"] = r
    E.rotulo(ws, r, "Despesas tributárias / (MFB + serviços)")
    E.celula(ws, f"{C26}{r}", f"=-G{B['trib_26']}/(G{B['mfb_26']}+G{B['serv_26']})", FORMULA, E.PCT)
    premissas(ws, r, [f"=${C26}${r}"] * 9)
    E.nota(ws, r, NOTA, "🟢 PIS/Cofins/ISS proporcionais à receita (nível 2026E)")
    r += 1
    B["outr_pct"] = r
    E.rotulo(ws, r, "Outras receitas/despesas / MFB")
    E.celula(ws, f"{C26}{r}", f"=G{B['outr_26']}/G{B['mfb_26']}", FORMULA, E.PCT)
    premissas(ws, r, [f"=${C26}${r}"] * 9)
    E.nota(ws, r, NOTA, "🟡 Negativo em 2026 (−2,5% da MFB): despesas com originação/parceiros; mantido")
    r += 1
    B["ir_pct"] = r
    E.rotulo(ws, r, "IR e CS / resultado operacional")
    E.celula(ws, f"{C26}{r}", f"=-G{B['ir_26']}/(G{B['mfb_26']}+G{B['cdc_26']}+G{B['serv_26']}+G{B['desp_26']}+G{B['trib_26']}+G{B['outr_26']})", FORMULA, E.PCT)
    premissas(ws, r, [f"=${C26}${r}"] * 9)
    E.nota(ws, r, NOTA, "🟡 ~26% (alíquota de 45% menos JCP e créditos tributários); nível 2026E")
    r += 1
    B["plr_pct"] = r
    E.rotulo(ws, r, "PLR / resultado operacional")
    E.celula(ws, f"{C26}{r}", f"=-G{B['plr_26']}/(G{B['mfb_26']}+G{B['cdc_26']}+G{B['serv_26']}+G{B['desp_26']}+G{B['trib_26']}+G{B['outr_26']})", FORMULA, E.PCT)
    premissas(ws, r, [f"=${C26}${r}"] * 9)
    E.nota(ws, r, NOTA, "🟢 Participação nos lucros acompanha o resultado (~15%)")
    r += 1
    B["payout"] = r
    E.rotulo(ws, r, "Payout (JCP + dividendos / lucro)")
    E.celula(ws, f"{C26}{r}", 0.35, PREMISSA, E.PCT)
    premissas(ws, r, [.35, .35, .40, .40, .45, .50, .50, .55, .55])
    E.nota(ws, r, NOTA, "🟡 9M26: R$171 mi de JCP sobre lucro de R$501 mi (34%) + R$136 mi de recompra. Sobe quando o crescimento desacelera. "
           + cita("3T26", r"Nos nove meses, o Pine destinou"))
    r += 1
    B["acoes"] = r
    E.rotulo(ws, r, "Ações (milhões, ON + PN)")
    E.celula(ws, f"{C26}{r}", ACOES, INPUT, E.NUM1)
    premissas(ws, r, [f"=${C26}${r}"] * 9, E.NUM1)
    E.nota(ws, r, NOTA, "🟢 129,95 mi ON + 123,94 mi PN em set/26; sem recompras/emissões projetadas. " + cita("3T26", r"AÇÕES TOTAIS"))
    r += 1
    B["dens"] = r
    E.rotulo(ws, r, "RWA / carteira expandida (densidade)")
    for a in (2024, 2025):
        c = L(COL[a])
        E.celula(ws, f"{c}{r}", f"='Histórico'!{c}{HH['rwa']}/'Histórico'!{c}{HH['cart']}", FORMULA, E.PCT)
    E.celula(ws, f"{C26}{r}", f"='Histórico'!{H9}{HH['rwa']}/'Histórico'!{H9}{HH['cart']}", FORMULA, E.PCT)
    premissas(ws, r, [f"=${C26}${r}"] * 9)
    E.nota(ws, r, NOTA, "🟡 ~83% em set/26. Securitização reduz (libera capital) — não modelada: é um upside")
    r += 1
    B["n1pl"] = r
    E.rotulo(ws, r, "Nível I / PL")
    E.celula(ws, f"{C26}{r}", f"='Histórico'!{H9}{HH['n1']}/'Histórico'!{H9}{HH['pl']}", FORMULA, E.PCT)
    premissas(ws, r, [f"=${C26}${r}"] * 9)
    E.nota(ws, r, NOTA, "🟡 Nível I = PL + perpétuas (AT1) − deduções; mantida a relação de set/26")
    r += 1
    B["n1min"] = r
    E.rotulo(ws, r, "Nível I mínimo confortável")
    E.celula(ws, f"{C26}{r}", 0.095, PREMISSA, E.PCT)
    premissas(ws, r, [0.095] * 9)
    E.nota(ws, r, NOTA, "🟢 Exigência regulatória de Nível I ~8,5% (6% + adicional de conservação 2,5%) + 1 p.p. de folga; Pine opera em ~10–11%")
    r += 1
    B["cdi"] = r
    E.rotulo(ws, r, "CDI médio (Focus) — referência")
    sel = dict(m["selic"])
    sel[2025] = 0.15
    for a in ANOS_P:
        s1, s0 = sel.get(a, sel[max(sel)]), sel.get(a - 1, sel[max(sel)])
        E.celula(ws, f"{L(COL[a])}{r}", round((s0 + s1) / 2, 5), INPUT, E.PCT)
    E.nota(ws, r, NOTA, f"🟢 Focus de {m['data_focus']:%d/%m/%Y}; só referência (a NIM já embute o efeito da Selic)")
    BB = B

    # =========================================================================== FSM
    ws = fsm
    E.preparar(ws, E.CORES_ABA["demonstracoes"], larg, "C4")
    E.cabecalho(ws, 3, "em R$ milhões", ANOS, n_hist=4, col_nota=NOTA)
    F: dict[str, int] = {}
    r = 5
    E.secao(ws, r, "DRE gerencial (histórico + projeção)", NOTA)
    r += 2
    linhas = ["mfb", "cdc", "mfl", "serv", "desp", "trib", "outr", "ro", "ir", "plr", "ll"]
    nomes = {k: n for k, n, *_ in DRE} | {"mfl": "(=) Margem financeira líquida", "ro": "(=) Resultado operacional", "ll": "(=) Lucro líquido"}
    for k in linhas:
        F[k] = r
        tot = k in ("mfl", "ro", "ll")
        E.rotulo(ws, r, nomes[k], negrito=tot, recuo=0 if tot else 1)
        r += 1
        if k == "mfb":
            F["mfb_g"] = r
            E.rotulo(ws, r, "YoY Growth", italico=True)
            r += 1
        if k == "ll":
            F["mg"] = r
            E.rotulo(ws, r, "% sobre a MFB", italico=True)
            r += 1
    F["efic"] = r
    E.rotulo(ws, r, "Índice de eficiência (despesas / (MFB + serviços))", italico=True)
    r += 1
    for a in ANOS:
        c, ant = L(COL[a]), L(COL[a] - 1)
        ro_sem = f"({c}{F['mfl']}+{c}{F['serv']}+{c}{F['desp']}+{c}{F['trib']}+{c}{F['outr']})"
        if a in ANOS_H:
            for k in ("mfb", "cdc", "serv", "desp", "trib", "outr", "ir", "plr"):
                E.celula(ws, f"{c}{F[k]}", f"='Histórico'!{c}{HH[k]}", LINK)
        else:
            E.celula(ws, f"{c}{F['mfb']}", f"='Build Up'!{c}{BB['mfb_rec']}", LINK)
            E.celula(ws, f"{c}{F['cdc']}", f"='Build Up'!{c}{BB['cdc_rec']}", LINK)
            if a == 2026:
                for k in ("serv", "desp", "trib", "outr", "ir", "plr"):
                    E.celula(ws, f"{c}{F[k]}", f"='Build Up'!G{BB[k + '_26']}", LINK)
            else:
                E.celula(ws, f"{c}{F['serv']}", f"={ant}{F['serv']}*(1+'Build Up'!{c}{BB['serv_g']})")
                E.celula(ws, f"{c}{F['desp']}", f"={ant}{F['desp']}*(1+'Build Up'!{c}{BB['desp_g']})")
                E.celula(ws, f"{c}{F['trib']}", f"=-'Build Up'!{c}{BB['trib_pct']}*({c}{F['mfb']}+{c}{F['serv']})")
                E.celula(ws, f"{c}{F['outr']}", f"='Build Up'!{c}{BB['outr_pct']}*{c}{F['mfb']}")
                E.celula(ws, f"{c}{F['ir']}", f"=-'Build Up'!{c}{BB['ir_pct']}*{ro_sem}")
                E.celula(ws, f"{c}{F['plr']}", f"=-'Build Up'!{c}{BB['plr_pct']}*{ro_sem}")
        E.celula(ws, f"{c}{F['mfl']}", f"={c}{F['mfb']}+{c}{F['cdc']}", SOMA)
        E.celula(ws, f"{c}{F['ro']}", f"=SUM({c}{F['mfl']}:{c}{F['outr']})-{c}{F['mfl']}+{c}{F['mfl']}", SOMA)
        E.celula(ws, f"{c}{F['ro']}", f"={c}{F['mfl']}+{c}{F['serv']}+{c}{F['desp']}+{c}{F['trib']}+{c}{F['outr']}", SOMA)
        E.celula(ws, f"{c}{F['ll']}", f"={c}{F['ro']}+{c}{F['ir']}+{c}{F['plr']}", SOMA)
        E.celula(ws, f"{c}{F['mg']}", f"={c}{F['ll']}/{c}{F['mfb']}", PCT_LINHA, E.PCT)
        E.celula(ws, f"{c}{F['efic']}", f"=-{c}{F['desp']}/({c}{F['mfb']}+{c}{F['serv']})", PCT_LINHA, E.PCT)
        if a > 2022:
            E.celula(ws, f"{c}{F['mfb_g']}", f"={c}{F['mfb']}/{ant}{F['mfb']}-1", PCT_LINHA, E.PCT)
    r += 1

    E.secao(ws, r, "Patrimônio líquido e distribuição", NOTA)
    r += 2
    F["pl_ini"], F["pl_ll"], F["pl_div"], F["payout"], F["pl"], F["pl_chk"] = r, r + 1, r + 2, r + 3, r + 5, r + 6
    E.rotulo(ws, r, "(=) PL início do período", borda=E.TB)
    E.rotulo(ws, r + 1, "(+) Lucro líquido", recuo=1)
    E.rotulo(ws, r + 2, "(-) JCP, dividendos, recompras e outros / (+) aumento de capital", recuo=1)
    E.rotulo(ws, r + 3, "Payout (implícito no histórico)", italico=True)
    E.rotulo(ws, r + 5, "(=) PL fim do período", negrito=True, borda=E.TB)
    E.rotulo(ws, r + 6, "Check")
    for a in ANOS:
        c, ant = L(COL[a]), L(COL[a] - 1)
        if a > 2022:
            E.celula(ws, f"{c}{F['pl_ini']}", f"={ant}{F['pl']}")
        E.celula(ws, f"{c}{F['pl_ll']}", f"={c}{F['ll']}")
        if a in ANOS_H:
            E.celula(ws, f"{c}{F['pl']}", f"='Histórico'!{c}{HH['pl']}", LINK, E.NUM, True)
            if a > 2022:
                E.celula(ws, f"{c}{F['pl_div']}", f"={c}{F['pl']}-{c}{F['pl_ini']}-{c}{F['pl_ll']}")
                E.celula(ws, f"{c}{F['payout']}", f"=-{c}{F['pl_div']}/{c}{F['pl_ll']}", PCT_LINHA, E.PCT)
        else:
            extra = "+245.9" if a == 2026 else ""
            E.celula(ws, f"{c}{F['pl_div']}", f"=-{c}{F['pl_ll']}*'Build Up'!{c}{BB['payout']}{extra}")
            E.celula(ws, f"{c}{F['payout']}", f"='Build Up'!{c}{BB['payout']}", PCT_LINHA, E.PCT)
            E.celula(ws, f"{c}{F['pl']}", f"=SUM({c}{F['pl_ini']}:{c}{F['pl_div']})", SOMA)
            E.celula(ws, f"{c}{F['pl_chk']}", f'=IF(ROUND({c}{F["pl"]}-{ant}{F["pl"]}-{c}{F["ll"]}-{c}{F["pl_div"]},1)=0,"Ok","Error")', CHECK, None, True)
    E.nota(ws, F["pl_div"], NOTA, "2026E inclui +R$245,9 mi do follow-on de mar/26 (input manual dentro da fórmula, como no fato relevante de 04/03/2026)")
    E.checks_condicionais(ws, f"{C26}{F['pl_chk']}:{CULT}{F['pl_chk']}")
    r = F["pl_chk"] + 3

    E.secao(ws, r, "Carteira e capital (Basileia Nível I)", NOTA)
    r += 2
    F["cart"], F["cart_g"], F["rwa"], F["n1"], F["n1i"], F["n1chk"], F["alav"] = r, r + 1, r + 3, r + 4, r + 5, r + 6, r + 8
    E.rotulo(ws, r, "Carteira expandida", negrito=True)
    E.rotulo(ws, r + 1, "YoY Growth", italico=True)
    E.rotulo(ws, r + 3, "RWA (ativos ponderados pelo risco)")
    E.rotulo(ws, r + 4, "Capital Nível I")
    E.rotulo(ws, r + 5, "Índice de capital Nível I", negrito=True)
    E.rotulo(ws, r + 6, "Check: Nível I acima do mínimo")
    E.rotulo(ws, r + 8, "Carteira / PL (x)")
    for a in ANOS:
        c, ant = L(COL[a]), L(COL[a] - 1)
        E.celula(ws, f"{c}{F['cart']}", f"='Build Up'!{c}{BB['cart']}", LINK, E.NUM, True)
        if a > 2022:
            E.celula(ws, f"{c}{F['cart_g']}", f"={c}{F['cart']}/{ant}{F['cart']}-1", PCT_LINHA, E.PCT)
        E.celula(ws, f"{c}{F['alav']}", f"={c}{F['cart']}/{c}{F['pl']}", FORMULA, E.MULT)
        if a in ANOS_H:
            if a >= 2024:
                E.celula(ws, f"{c}{F['rwa']}", f"='Histórico'!{c}{HH['rwa']}", LINK)
                E.celula(ws, f"{c}{F['n1']}", f"='Histórico'!{c}{HH['n1']}", LINK)
                E.celula(ws, f"{c}{F['n1i']}", f"={c}{F['n1']}/{c}{F['rwa']}", FORMULA, E.PCT, True)
        else:
            E.celula(ws, f"{c}{F['rwa']}", f"={c}{F['cart']}*'Build Up'!{c}{BB['dens']}")
            E.celula(ws, f"{c}{F['n1']}", f"={c}{F['pl']}*'Build Up'!{c}{BB['n1pl']}")
            E.celula(ws, f"{c}{F['n1i']}", f"={c}{F['n1']}/{c}{F['rwa']}", FORMULA, E.PCT, True)
            E.celula(ws, f"{c}{F['n1chk']}", f'=IF({c}{F["n1i"]}>=\'Build Up\'!{c}{BB["n1min"]},"Ok","Error")', CHECK, None, True)
    E.nota(ws, F["n1i"], NOTA, "O freio do Pine: crescer a carteira consome capital. Se der Error, o crescimento exigiria payout menor, "
           "securitização ou novo aumento de capital")
    E.checks_condicionais(ws, f"{C26}{F['n1chk']}:{CULT}{F['n1chk']}")
    r = F["alav"] + 3

    E.secao(ws, r, "Retornos e dados por ação", NOTA)
    r += 2
    F["roe"], F["acoes"], F["lpa"], F["vpa"], F["dpa"] = r, r + 2, r + 3, r + 4, r + 5
    E.rotulo(ws, r, "ROAE (lucro / PL médio)", negrito=True)
    E.rotulo(ws, r + 2, "Ações (milhões)")
    E.rotulo(ws, r + 3, "Lucro por ação (R$)")
    E.rotulo(ws, r + 4, "Valor patrimonial por ação (R$)")
    E.rotulo(ws, r + 5, "JCP + dividendos por ação (R$)")
    for a in ANOS:
        c, ant = L(COL[a]), L(COL[a] - 1)
        if a > 2022:
            E.celula(ws, f"{c}{F['roe']}", f"={c}{F['ll']}/AVERAGE({ant}{F['pl']},{c}{F['pl']})", FORMULA, E.PCT, True)
        if a in ANOS_P:
            E.celula(ws, f"{c}{F['acoes']}", f"='Build Up'!{c}{BB['acoes']}", LINK, E.NUM1)
            E.celula(ws, f"{c}{F['lpa']}", f"={c}{F['ll']}/{c}{F['acoes']}", FORMULA, E.NUM2)
            E.celula(ws, f"{c}{F['vpa']}", f"={c}{F['pl']}/{c}{F['acoes']}", FORMULA, E.NUM2)
            E.celula(ws, f"{c}{F['dpa']}", f"={c}{F['pl_ll']}*'Build Up'!{c}{BB['payout']}/{c}{F['acoes']}", FORMULA, E.NUM2)
    E.nota(ws, F["roe"], NOTA, "2026: o banco reporta 40,6% no 9M26 (PL médio trimestral); aqui com PL médio anual")
    FF = F

    # =========================================================================== Valuation
    ws = val
    E.preparar(ws, E.CORES_ABA["valuation"], {**larg, "B": 52, "C": 12}, "C4")
    E.cabecalho(ws, 3, "em R$ milhões", ANOS, n_hist=4, col_nota=NOTA)
    V: dict[str, int] = {}
    r = 5
    E.secao(ws, r, "Custo de capital (Ke)", NOTA)
    r += 2
    for key, nome, v, tipo, fmt, fonte in [
        ("ntnb", "NTN-B 2035 (juro real)", m["ntnb"], INPUT, E.PCT, f"🟢 Tesouro Direto, {m['data_ntnb']:%d/%m/%Y}"),
        ("ipca", "Inflação de longo prazo (IPCA Focus 2030)", m["ipca"][max(m["ipca"])], INPUT, E.PCT, f"🟢 Focus de {m['data_focus']:%d/%m/%Y}"),
        ("rf", "Taxa livre de risco nominal", None, FORMULA, E.PCT, "(1 + NTN-B) × (1 + IPCA) − 1"),
        ("beta_m", "Beta medido (2 anos, semanal, vs Ibovespa)", round(m["beta"], 2), INPUT, E.NUM2, f"{m['n_semanas']} semanas de cotações da B3"),
        ("beta", "Beta usado", 1.0, PREMISSA, E.NUM2, "🔴 Beta medido é baixo porque a ação é pouco líquida (não porque o risco é baixo); usamos 1,0"),
        ("erp", "Prêmio de risco de ações (sobre a NTN-B)", 0.03, PREMISSA, E.PCT, "🔴 Mesmo critério do modelo do BTG (faixa usual 3–5%)"),
        ("tam", "Prêmio de tamanho / liquidez", 0.02, PREMISSA, E.PCT, "🔴 Banco pequeno (R$2,7 bi de valor de mercado), concentrado em consignado e com pouca liquidez na ação"),
        ("ke", "Ke = Rf + Beta × Prêmio + Prêmio de tamanho", None, SOMA, E.PCT, "Custo do capital próprio, nominal em R$"),
    ]:
        V[key] = r
        E.rotulo(ws, r, nome, negrito=key == "ke")
        if v is not None:
            E.celula(ws, f"C{r}", v, tipo, fmt)
        E.nota(ws, r, NOTA, fonte)
        r += 1
    E.celula(ws, f"C{V['rf']}", f"=(1+C{V['ntnb']})*(1+C{V['ipca']})-1", FORMULA, E.PCT)
    E.celula(ws, f"C{V['ke']}", f"=C{V['rf']}+C{V['beta']}*C{V['erp']}+C{V['tam']}", SOMA, E.PCT)
    r += 1
    V["pib"], V["g"], V["roet"] = r, r + 1, r + 2
    E.rotulo(ws, r, "Crescimento real de longo prazo (PIB)")
    E.celula(ws, f"C{r}", 0.02, PREMISSA, E.PCT)
    E.nota(ws, r, NOTA, "🟡 Focus PIB 2029–2030 = 2,0%")
    E.rotulo(ws, r + 1, "g na perpetuidade (nominal)", negrito=True)
    E.celula(ws, f"C{r + 1}", f"=(1+C{V['ipca']})*(1+C{r})-1", SOMA, E.PCT)
    roe_txt = ("🔴 ROAE hoje ~40% (recorde, com NIM excepcional). Banco de consignado maduro rende ~18–22%; "
               "é a premissa que mais pesa no valor.")
    if "roet" in cen_on:
        E.rotulo(ws, r + 2, "ROE de longo prazo (cenário em uso)", negrito=True)
        for j, (cen, v) in enumerate([("Base Case", 0.20), ("Upside Case", 0.24), ("Downside Case", 0.16)]):
            E.rotulo(ws, r + 3 + j, cen, recuo=2)
            E.celula(ws, f"C{r + 3 + j}", v, PREMISSA, E.PCT)
        E.celula(ws, f"C{r + 2}", f"=INDEX(C{r + 3}:C{r + 5},MATCH('Build Up'!$D$2,B{r + 3}:B{r + 5},0))", SOMA, E.PCT)
        r += 7
    else:
        E.rotulo(ws, r + 2, "ROE de longo prazo", negrito=True)
        E.celula(ws, f"C{r + 2}", 0.20, PREMISSA, E.PCT)
        r += 4
    E.nota(ws, V["roet"], NOTA, roe_txt)

    E.secao(ws, r, "Lucro residual (lucro acima do custo do capital)", NOTA)
    r += 2
    V["pli"], V["ll"], V["enc"], V["lr"], V["per"], V["vp"] = r, r + 1, r + 2, r + 3, r + 5, r + 6
    for k, n, b in [("pli", "PL início do período", False), ("ll", "(+) Lucro líquido", False),
                    ("enc", "(-) Custo do capital (Ke × PL inicial)", False), ("lr", "(=) Lucro residual", True),
                    ("per", "Período (anos a partir de 31/12/2026)", False), ("vp", "VP do lucro residual", True)]:
        E.rotulo(ws, V[k], n, negrito=b)
    for a in range(2027, 2036):
        c = L(COL[a])
        E.celula(ws, f"{c}{V['pli']}", f"=FSM!{c}{FF['pl_ini']}", LINK)
        E.celula(ws, f"{c}{V['ll']}", f"=FSM!{c}{FF['ll']}", LINK)
        E.celula(ws, f"{c}{V['enc']}", f"=-Ke*{c}{V['pli']}")
        E.celula(ws, f"{c}{V['lr']}", f"={c}{V['ll']}+{c}{V['enc']}", SOMA)
        E.celula(ws, f"{c}{V['per']}", a - 2026, FORMULA, "0")
        E.celula(ws, f"{c}{V['vp']}", f"={c}{V['lr']}/(1+Ke)^{c}{V['per']}", SOMA)
    r += 9

    E.secao(ws, r, "Valor por ação", NOTA)
    r += 2
    for key, nome, v, tipo, fmt in [
        ("pl26", "PL em 31/12/2026E", f"=FSM!{C26}{FF['pl']}", LINK, E.NUM),
        ("svp", "(+) VP dos lucros residuais 2027–2035", f"=SUM({C27}{V['vp']}:{CULT}{V['vp']})", FORMULA, E.NUM),
        ("tv", "(+) VP da perpetuidade", f"=FSM!{CULT}{FF['pl']}*(C{V['roet']}-Ke)/(Ke-C{V['g']})/(1+Ke)^{CULT}{V['per']}", FORMULA, E.NUM),
        ("eq", "(=) Valor do equity (R$ milhões)", None, SOMA, E.NUM),
        ("un", "Ações (milhões)", f"=FSM!{C26}{FF['acoes']}", LINK, E.NUM1),
        ("justo", "Preço justo por ação (31/12/2026)", None, SOMA, E.NUM2),
        ("alvo", "Preço-alvo 12 meses (dez/2027)", None, SOMA, E.NUM2),
        ("preco", f"Preço atual PINE4 ({m['data_preco']:%d/%m/%Y})", m["preco"], INPUT, E.NUM2),
        ("up", "Upside até o preço-alvo", None, FORMULA, E.PCT),
    ]:
        V[key] = r
        E.rotulo(ws, r, nome, negrito=tipo == SOMA, borda=E.TB if tipo == SOMA else None)
        if v is not None:
            E.celula(ws, f"C{r}", v, tipo, fmt)
        r += 1
    E.celula(ws, f"C{V['eq']}", f"=SUM(C{V['pl26']}:C{V['tv']})", SOMA)
    E.celula(ws, f"C{V['justo']}", f"=C{V['eq']}/C{V['un']}", SOMA, E.NUM2)
    E.celula(ws, f"C{V['alvo']}", f"=C{V['justo']}*(1+Ke)-FSM!{C27}{FF['dpa']}", SOMA, E.NUM2)
    E.celula(ws, f"C{V['up']}", "=T.Price/C.Price-1", FORMULA, E.PCT, True)
    E.nota(ws, V["tv"], NOTA, "Lucro residual de 2036 = PL 2035 × (ROE longo prazo − Ke), crescendo a g")
    E.nota(ws, V["alvo"], NOTA, "Valor justo corrigido por Ke por 1 ano, menos JCP/dividendos de 2027")
    E.nota(ws, V["preco"], NOTA, "🟢 B3, último fechamento disponível")
    r += 1
    E.secao(ws, r, "Checagens de coerência", NOTA)
    r += 2
    V["pvp_j"] = r
    for k, (nome, f, fmt) in enumerate([
        ("P/VP justificado na perpetuidade ((ROE − g) / (Ke − g))", f"=(C{V['roet']}-C{V['g']})/(Ke-C{V['g']})", E.MULT),
        ("P/VP implícito no preço justo", f"=C{V['eq']}/C{V['pl26']}", E.MULT),
        ("P/VP atual (preço / VPA de set/26)", f"=C.Price/('Histórico'!{H9}{HH['pl']}/'Build Up'!{C26}{BB['acoes']})", E.MULT),
        ("P/L 2026E (preço atual)", f"=C.Price/FSM!{C26}{FF['lpa']}", E.MULT),
        ("P/L 2027E (preço atual)", f"=C.Price/FSM!{C27}{FF['lpa']}", E.MULT),
        ("Dividend yield 2027E", f"=FSM!{C27}{FF['dpa']}/C.Price", E.PCT),
        ("Ke implícito no preço atual", None, E.PCT),
        ("Check: Ke maior que g", f'=IF(Ke>C{V["g"]}+0.02,"Ok","Error")', None),
    ]):
        E.rotulo(ws, r + k, nome)
        if f:
            E.celula(ws, f"C{r + k}", f, CHECK if "Check" in nome else FORMULA, fmt, "Check" in nome)
    V["ke_impl"] = r + 6
    E.checks_condicionais(ws, f"C{r + 7}:C{r + 7}")
    r += 10
    dke = [-0.02, -0.01, 0, 0.01, 0.02]
    for titulo, eixo, base_ref, passos in [("Ke × g", "g", f"$C${V['g']}", [-0.01, -0.005, 0, 0.005, 0.01]),
                                            ("Ke × ROE de longo prazo", "roe", f"$C${V['roet']}", [-0.04, -0.02, 0, 0.02, 0.04])]:
        E.secao(ws, r, f"Sensibilidade — preço justo por ação (R$): {titulo}", NOTA)
        r += 1
        E.rotulo(ws, r, "Ke ↓  /  " + ("g" if eixo == "g" else "ROE LP") + " →", italico=True)
        for j, d in enumerate(passos):
            E.celula(ws, f"{L(4 + j)}{r}", f"={base_ref}+({d})", FORMULA, E.PCT, True)
        for i, d in enumerate(dke):
            rr = r + 1 + i
            E.celula(ws, f"C{rr}", f"=Ke+({d})", FORMULA, E.PCT, True)
            for j in range(5):
                col = L(4 + j)
                k_, x_ = f"$C{rr}", f"{col}${r}"
                g_ = x_ if eixo == "g" else f"$C${V['g']}"
                roe_ = x_ if eixo == "roe" else f"$C${V['roet']}"
                f = (f"=($C${V['pl26']}+SUMPRODUCT((${C27}${V['ll']}:${CULT}${V['ll']}-{k_}*${C27}${V['pli']}:${CULT}${V['pli']})"
                     f"/(1+{k_})^${C27}${V['per']}:${CULT}${V['per']})+FSM!${CULT}${FF['pl']}*({roe_}-{k_})/({k_}-{g_})"
                     f"/(1+{k_})^${CULT}${V['per']})/$C${V['un']}")
                E.celula(ws, f"{col}{rr}", f, FORMULA, E.NUM2)
        r += 8
    for nome, ref in [("Ke", f"'Valuation'!$C${V['ke']}"), ("T.Price", f"'Valuation'!$C${V['alvo']}"),
                      ("C.Price", f"'Valuation'!$C${V['preco']}"), ("Fair.Price", f"'Valuation'!$C${V['justo']}")]:
        wb.defined_names[nome] = DefinedName(nome, attr_text=ref)
    VV = V

    # =========================================================================== textos
    ws = org
    E.preparar(ws, E.CORES_ABA["organizacao"], {"A": 3, "B": 30, "C": 12, "D": 60})
    ws["B2"] = "Legenda de células"
    ws["B2"].font = E.fonte(b=True, nome=E.TITULO, sz=13)
    for k, (nome, tipo, expl) in enumerate([
        ("Fórmula / padrão", FORMULA, "Conta feita a partir de outras células"), ("SOMA / total", SOMA, "Totais e subtotais (=)"),
        ("Input manual", INPUT, "Número histórico digitado — fonte na coluna 'Fonte / nota'"),
        ("Premissa de projeção", PREMISSA, "Escolha do modelo: é aqui que você corrige"),
        ("Check do modelo", CHECK, "Deve mostrar Ok"), ("Vem de outra aba", LINK, "Link (não editar aqui)")]):
        rr = 4 + k
        ws.cell(rr, 2, nome).font = E.fonte({INPUT: E.AZUL, PREMISSA: E.AZUL, CHECK: E.VERMELHO, LINK: E.VERDE}.get(tipo, E.PRETO), b=tipo == SOMA)
        E.celula(ws, f"C{rr}", 1000 if tipo != CHECK else "Ok", tipo, E.NUM if tipo != CHECK else None)
        E.nota(ws, rr, 4, expl)
    ws["B12"] = "Confiança: 🟢 dado oficial/contrato · 🟡 tendência histórica · 🔴 julgamento do modelo"
    ws["B12"].font = E.fonte()

    ws = info
    E.preparar(ws, E.CORES_ABA["organizacao"], {"A": 3, "B": 120})
    r = E.texto(ws, 2, "Banco Pine (PINE4) — informações e perguntas em aberto", True, sz=13) + 1
    for s in [
        "• Banco médio em transformação: era atacado (empresas); desde 2023 cresce em crédito consignado (INSS, público e "
        "privado/Crédito do Trabalhador), que já é 72% da carteira de R$24,6 bi (set/26). Atacado R$6,8 bi, ~95% com garantia.",
        "• 3T26: lucro R$185 mi, ROAE 40,4% (recorde), NIM 15,1%, custo de crédito 6,9% a.a., over-90 3,7%, eficiência 19%, "
        "Basileia 12,8% (Nível I 10,1%). " + cita("3T26", r"Principais Informações"),
        "• Mar/26: follow-on de R$246 mi a R$11,25/ação. Securitiza carteira de INSS para liberar capital (R$3,9 bi securitizados).",
        "• Ratings: Moody's A+ (positiva) e S&P A+ (escala nacional). 6 casas cobrem a ação, todas com recomendação de compra.",
        "• Unidade do modelo: R$ milhões. Ações ON e PN com o mesmo valor econômico (ON não negocia com liquidez).",
        "• A DFP contábil da CVM (IFRS) difere bastante do gerencial (BRGAAP) — por isso não há check contábil como no BTG.",
        "",
        "Perguntas em aberto:",
        "1. Até onde a NIM de ~13–15% se sustenta com a competição no consignado privado (bancões entrando)?",
        "2. Maturação das safras do consignado privado: o over-90 subiu de 1,3% para 3,7% em 12 meses.",
        "3. Ritmo de securitizações (libera capital, mas tira margem futura do balanço) — não modelado.",
        "4. Próximos aumentos de capital: com Nível I ~10%, crescer >25% a.a. exige reter lucro ou captar.",
        "5. Teleconferência do 3T26 não está na base; anexe a transcrição se quiser que eu use.",
    ]:
        r = E.texto(ws, r, s)

    ws = como
    E.preparar(ws, E.CORES_ABA["texto"], {"A": 3, "B": 125})
    r = E.texto(ws, 2, "Como ler este modelo — Banco Pine (PINE4)", True, sz=14)
    r = E.texto(ws, r, f"Gerado em {hoje:%d/%m/%Y} pelo Comitê Vellus. Dados até o 3T26.", cor="595959") + 1
    for tit, pars in [
        ("1. Como um banco de crédito ganha dinheiro", [
            "Pega dinheiro emprestado (depósitos, letras) e empresta mais caro. A diferença, sobre a carteira, é a margem (NIM). "
            "Parte dos empréstimos não volta: é o custo de crédito. O que sobra (margem ajustada ao risco) paga as despesas, "
            "os impostos e vira lucro. No Pine: NIM ~13%, custo de crédito ~6%, margem ajustada ~7% da carteira.",
            "Ex.: carteira média de R$100, NIM 13% → R$13 de margem; perdas 6% → sobram R$7; despesas ~R$1,5 e impostos/PLR "
            "~R$2 → lucro ~R$3,5, ou 3,5% da carteira. Com carteira 13x o PL, isso dá ROE de ~40%."]),
        ("2. O motor do modelo (aba Build Up)", [
            "Carteira (cresce por premissa) × NIM − carteira × custo de crédito = margem financeira líquida. Serviços e despesas "
            "crescem por premissa; impostos, PLR e outras linhas são % do resultado. 2026E = 9 meses realizados + 4º trimestre "
            "estimado (bloco no topo)."]),
        ("3. Capital: o freio (aba FSM)", [
            "Cada R$1 de carteira consome ~R$0,83 de 'ativo ponderado pelo risco' (RWA), e o banco precisa ter capital Nível I de "
            "pelo menos ~8,5% do RWA (usamos 9,5% com folga). Se a carteira cresce mais rápido que o PL, o índice cai. O check "
            "'Nível I acima do mínimo' mostra se o crescimento projetado cabe no capital."]),
        ("4. Valuation: lucro residual", [
            "Valor = PL + valor presente do lucro acima do custo de capital (Ke × PL). Com ROE 40% e Ke ~16,5%, o Pine cria muito "
            "valor hoje; a questão é quanto tempo dura. Depois de 2035 assumimos ROE de longo prazo (premissa) e crescimento g."]),
        ("5. Cenários", [
            "Build Up, célula D2. Só têm cenário as premissas que mudam o preço-alvo em mais de ~5% (testado uma a uma): "
            "NIM, custo de crédito e ROE de longo prazo."]),
        ("6. Como corrigir", [
            "Mexa só nas células azuis com fundo amarelo. A coluna 'Fonte / nota' diz de onde veio cada uma (🟢 🟡 🔴). Comece "
            "pela aba 'O que revisar'. Para revisar com o Claude: 'muda o custo de crédito de 2027 para 6,5%'."]),
        ("7. Glossário", [
            "NIM: margem financeira / carteira. Custo de crédito (cost of risk): provisões para perdas / carteira. Over-90: "
            "atrasos > 90 dias. RWA: ativos ponderados pelo risco. Nível I: capital de melhor qualidade (PL + perpétuas). "
            "Consignado: empréstimo com desconto em folha/benefício (INSS). Securitização: venda da carteira a um fundo. "
            "JCP: juros sobre capital próprio (provento dedutível do IR)."]),
    ]:
        r = E.texto(ws, r + 1, tit, True)
        for p in pars:
            ws.row_dimensions[r].height = 15 * max(1, len(p) // 115 + 1)
            r = E.texto(ws, r, p)

    if analise:
        E.celula(val, f"C{VV['ke_impl']}", round(analise["ke_impl"], 4), INPUT, E.PCT)
        o_que_revisar(revisar, analise, hoje)
    else:
        E.preparar(revisar, E.CORES_ABA["texto"], {"A": 3, "B": 60})
    refs = {"V": VV, "F": FF, "B": BB, "H": HH}
    caminho = saida or PASTA / f"{TICKER}_modelo_{hoje:%Y-%m-%d}.xlsx"
    wb.save(caminho)
    return caminho, refs


# ----------------------------------------------------------------------------------------------- análise
def premissas_testadas(R: dict) -> list:
    B, V = R["B"], R["V"]
    anos = [L(COL[a]) for a in range(2027, 2036)]
    bu = "Build Up"

    def linha(k):  # linha Base se tem cenário, senão a própria
        return B[k] + 1 if "=INDEX" else B[k]

    return [
        ("Prêmio de risco (Ke)", [("Valuation", f"C{V['erp']}")], 0.01, "±1 p.p.", "🔴", "Valuation · Custo de capital"),
        ("ROE de longo prazo", "roet", 0.02, "±2 p.p.", "🔴", "Valuation · ROE de longo prazo"),
        ("NIM (MFB / carteira média)", "nim", 0.01, "±1 p.p.", "🔴", "Build Up · MFB / carteira média"),
        ("Custo de crédito / carteira", "cor", 0.01, "±1 p.p.", "🔴", "Build Up · Custo de crédito"),
        ("Crescimento da carteira", "cart_cr", 0.03, "±3 p.p./ano", "🟡", "Build Up · Carteira"),
        ("Crescimento das despesas", [(bu, f"{c}{B['desp_g']}") for c in anos], 0.03, "±3 p.p./ano", "🟡", "Build Up · Despesas"),
        ("IR / resultado operacional", [(bu, f"{c}{B['ir_pct']}") for c in anos], 0.03, "±3 p.p.", "🟡", "Build Up · IR"),
        ("Payout", [(bu, f"{c}{B['payout']}") for c in anos], 0.10, "±10 p.p.", "🟡", "Build Up · Payout"),
        ("Crescimento real de longo prazo (g)", [("Valuation", f"C{V['pib']}")], 0.005, "±0,5 p.p.", "🟡", "Valuation · PIB LP"),
    ]


def _celulas(R: dict, alvo, com_cenario: bool) -> list:
    """Células da linha Base (ou da premissa única) de uma premissa que pode ter cenário."""
    B, V = R["B"], R["V"]
    anos = [L(COL[a]) for a in range(2027, 2036)]
    if alvo == "roet":
        return [("Valuation", f"C{V['roet'] + (1 if com_cenario else 0)}")]
    return [("Build Up", f"{c}{B[alvo] + (1 if com_cenario else 0)}") for c in anos]


def analisar() -> dict:
    from vellus.modelagem.recalculo import definir, erros, perturbar, recalcular

    # 1) materialidade dos cenários: gera com TODOS os candidatos com cenário e troca um de cada vez
    candidatos = {"cart", "nim", "cor", "roet"}
    tmp, R = gerar(Path(tempfile.mkdtemp()) / "todos.xlsx", cenarios=candidatos)
    V = R["V"]

    def alvo(wb):
        return float(wb["Valuation"][f"C{V['alvo']}"].value)

    base = alvo(recalcular(tmp))
    materialidade = {}
    for k in sorted(candidatos):
        sel = _celulas(R, k if k != "cart" else "cart_cr", True)
        res = []
        for off in (2, 3):  # Upside, Downside
            import openpyxl
            wb = openpyxl.load_workbook(tmp)
            for aba, ref in sel:
                col, row = re.match(r"([A-Z]+)(\d+)", ref).groups()
                wb[aba][f"{col}{int(row) - 1}"].value = f"={col}{int(row) - 1 + off}"
            t = Path(tempfile.mkdtemp()) / "x.xlsx"
            wb.save(t)
            res.append(alvo(recalcular(t)))
        materialidade[k] = {"upside": res[0], "downside": res[1], "faixa_pct": (res[0] - res[1]) / base}
    usar = {k for k, v in materialidade.items() if v["faixa_pct"] >= 0.05}

    # 2) modelo final com os cenários que importam
    caminho, R = gerar(Path(tempfile.mkdtemp()) / "base.xlsx", cenarios=usar)
    V, F = R["V"], R["F"]
    base_wb = recalcular(caminho)
    v = base_wb["Valuation"]
    cols = [L(COL[a]) for a in range(2027, 2036)]
    ll = [float(v[f"{c}{V['ll']}"].value) for c in cols]
    pli = [float(v[f"{c}{V['pli']}"].value) for c in cols]
    pl26, un = float(v[f"C{V['pl26']}"].value), float(v[f"C{V['un']}"].value)
    pl35 = float(base_wb["FSM"][f"{CULT}{F['pl']}"].value)
    roe, g, preco = float(v[f"C{V['roet']}"].value), float(v[f"C{V['g']}"].value), float(v[f"C{V['preco']}"].value)

    def justo(k):
        s = sum((a - k * b) / (1 + k) ** (i + 1) for i, (a, b) in enumerate(zip(ll, pli, strict=True)))
        return (pl26 + s + pl35 * (roe - k) / (k - g) / (1 + k) ** 9) / un

    lo, hi = g + 0.005, 0.60
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if justo(mid) > preco else (lo, mid)
    testes = []
    for nome, cel, d, rot, conf, onde in premissas_testadas(R):
        if isinstance(cel, str):
            cel = _celulas(R, cel, cel in usar)
        mais, menos = perturbar(caminho, cel, d, alvo), perturbar(caminho, cel, -d, alvo)
        testes.append({"nome": nome, "delta": rot, "mais": mais, "menos": menos, "impacto": abs(mais - menos) / 2,
                       "conf": conf, "onde": onde})
    testes.sort(key=lambda t: -t["impacto"])
    b = alvo(base_wb)
    cen = {"Base Case": b}
    if usar:
        for c in ("Upside Case", "Downside Case"):
            cen[c] = definir(caminho, "Build Up", "D2", c, alvo)
    return {"base": b, "preco": preco, "ke_impl": (lo + hi) / 2, "testes": testes, "cenarios": cen,
            "materialidade": materialidade, "cenarios_usados": sorted(usar), "erros": erros(base_wb),
            "justo": float(v[f"C{V['justo']}"].value), "ke": float(v[f"C{V['ke']}"].value)}


def o_que_revisar(ws, a: dict, hoje) -> None:
    E.preparar(ws, E.CORES_ABA["texto"], {"A": 3, "B": 44, "C": 16, "D": 15, "E": 15, "F": 15, "G": 12, "H": 3, "I": 40})
    r = E.texto(ws, 2, "O que revisar — comece por aqui", True, sz=14)
    r = E.texto(ws, r, "Valores ao vivo (mudam quando você mexe nas premissas):", cor="595959")
    for nome, f, fmt in [("Preço justo por ação (R$)", "=Fair.Price", E.NUM2), ("Preço-alvo 12 meses (R$)", "=T.Price", E.NUM2),
                         ("Preço atual (R$)", "=C.Price", E.NUM2), ("Upside", "=T.Price/C.Price-1", E.PCT), ("Ke usado", "=Ke", E.PCT)]:
        E.rotulo(ws, r, nome)
        E.celula(ws, f"C{r}", f, LINK, fmt, True)
        r += 1
    E.rotulo(ws, r, "Ke implícito no preço de mercado")
    E.celula(ws, f"C{r}", a["ke_impl"], INPUT, E.PCT, True)
    r += 2

    def cab(r, cols):
        for j, t in enumerate(cols):
            c = ws.cell(r, 2 + j, t)
            c.font = E.fonte(E.BRANCO, b=True)
            c.fill = E.PatternFill("solid", fgColor=E.COR["escuro"])

    r = E.texto(ws, r, f"Cenários (calculado em {hoje:%d/%m/%Y}; troque o SWITCH na Build Up para ver ao vivo)", True)
    cab(r, ["Cenário", "Preço-alvo", "Upside"])
    r += 1
    for nome, p in a["cenarios"].items():
        E.rotulo(ws, r, nome)
        E.celula(ws, f"C{r}", p, INPUT, E.NUM2)
        E.celula(ws, f"D{r}", p / a["preco"] - 1, INPUT, E.PCT)
        r += 1
    r += 1
    r = E.texto(ws, r, "Teste de materialidade dos cenários (troca só uma premissa para Upside/Downside)", True)
    cab(r, ["Premissa candidata", "Alvo Upside", "Alvo Downside", "Faixa (% do alvo)", "Tem cenário?"])
    r += 1
    nomes = {"cart": "Crescimento da carteira", "nim": "NIM", "cor": "Custo de crédito", "roet": "ROE de longo prazo"}
    for k, mv in sorted(a["materialidade"].items(), key=lambda x: -x[1]["faixa_pct"]):
        E.rotulo(ws, r, nomes[k])
        E.celula(ws, f"C{r}", mv["upside"], INPUT, E.NUM2)
        E.celula(ws, f"D{r}", mv["downside"], INPUT, E.NUM2)
        E.celula(ws, f"E{r}", mv["faixa_pct"], INPUT, E.PCT)
        ws.cell(r, 6, "sim" if k in a["cenarios_usados"] else "não (< 5%)").font = E.fonte()
        r += 1
    r += 1
    r = E.texto(ws, r, "Premissas por impacto no preço-alvo", True)
    cab(r, ["Premissa", "Mudança testada", "Alvo se piora", "Alvo se melhora", "Impacto (R$)", "Confiança", "", "Onde mudar"])
    r += 1
    for t in a["testes"]:
        lo, hi = sorted([t["mais"], t["menos"]])
        E.rotulo(ws, r, t["nome"])
        ws.cell(r, 3, t["delta"]).font = E.fonte()
        E.celula(ws, f"D{r}", lo, INPUT, E.NUM2)
        E.celula(ws, f"E{r}", hi, INPUT, E.NUM2)
        E.celula(ws, f"F{r}", t["impacto"], INPUT, E.NUM2, True)
        ws.cell(r, 7, t["conf"]).font = E.fonte()
        ws.cell(r, 9, t["onde"]).font = E.fonte("595959", i=True)
        r += 1
    E.texto(ws, r + 1, "Impacto = metade da diferença entre os dois testes (R$ por ação). Revise primeiro as 🔴 do topo.", cor="595959")


if __name__ == "__main__":
    res = analisar()
    final, _ = gerar(analise=res, cenarios=set(res["cenarios_usados"]))
    (PASTA / "analise.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    print(final, "erros:", res["erros"])
    print({k: res[k] for k in ("base", "justo", "preco", "ke", "ke_impl", "cenarios", "cenarios_usados")})
    for k, v in res["materialidade"].items():
        print("materialidade", k, f"{v['faixa_pct']:.1%}")
    for t in res["testes"]:
        print(f"{t['nome']:40} {t['impacto']:6.2f} ({t['menos']:.2f} / {t['mais']:.2f})")
