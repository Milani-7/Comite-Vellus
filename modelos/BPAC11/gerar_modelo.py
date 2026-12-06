# ruff: noqa: E501, E731, UP030, B007
"""Gera o modelo do BTG Pactual (BPAC11) no padrão docs/modelagem/PADRAO_MODELO.md.

Uso: uv run python modelos/BPAC11/gerar_modelo.py
Os números históricos vêm dos releases (base em modelos/BPAC11/docs/) e da CVM (armazém). Fórmulas vivas;
premissas em azul/amarelo com fonte na coluna "Fonte / nota".
"""

from __future__ import annotations

import re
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
CNPJ = "30306294000145"
ANOS_H = [2021, 2022, 2023, 2024, 2025]
ANOS_P = list(range(2026, 2036))
ANOS = ANOS_H + ANOS_P
COL = {a: 3 + i for i, a in enumerate(ANOS)}  # C=2021 ... Q=2035
CH = [L(COL[a]) for a in ANOS_H]
CP = [L(COL[a]) for a in ANOS_P]
NOTA = 19  # coluna S
LN = L(NOTA)


# ----------------------------------------------------------------------------------------------- citações
def pagina(arquivo: str, padrao: str) -> int | None:
    pag = None
    for ln in (DOCS / arquivo).read_text(encoding="utf-8").splitlines():
        m = re.match(r"=== página (\d+) ===", ln)
        if m:
            pag = int(m.group(1))
        elif re.search(padrao, ln):
            return pag
    return None


REL = {
    "4T21": "2022-02-16_release_press-release.txt",
    "4T22": "2023-02-13_release_earnings-release-portugues.txt",
    "4T23": "2024-02-05_release_earnings-release-portugues.txt",
    "4T24": "2025-02-10_release_earnings-release-portugues.txt",
    "4T25": "2026-02-09_release_earnings-release-portugues.txt",
    "1T26": "2026-05-11_release_earnings-release-portugues.txt",
    "3T26": "2026-11-12_release_earnings-release-portugues.txt",
}


def cita(tri: str, padrao: str, extra: str = "") -> str:
    p = pagina(REL[tri], padrao) if (DOCS / REL[tri]).exists() else None
    data = REL[tri][:10]
    return f"Release {tri} ({data[8:]}/{data[5:7]}/{data[:4]}){f', p. {p}' if p else ''}{' · ' + extra if extra else ''}"


# ----------------------------------------------------------------------------------------------- dados
# DRE gerencial ajustada (R$ milhões). 2021–2024 como reportado (2023 reclassificado no release 4T24);
# 2025 = pro forma com Banco PAN e Too Seguros (release 4T25, tabela "FY 2025 Ajustado").
SEG = [
    ("Investment Banking", [2310, 1846, 1620, 2102, 2497.9], 1462, 412),
    ("Corporate Lending & Business Banking", [2595, 2736, 5144, 6512, 8431.9], 7599, 2766),
    ("Sales & Trading", [4288, 5308, 6235, 5981, 7175.1], 5471, 1736),
    ("Asset Management", [1186, 1554, 1849, 2389, 2966.8], 2385, 808),
    ("Wealth Management & Personal Banking", [1526, 2533, 3074, 3778, 5022.7], 4535, 1571),
    ("Consumer Finance & Banking", [0, 0, 0, 0, 3605.4], 4270, 1599),
    ("Principal Investments + Participações (descontinuadas)", [1165, 688, 325, 915, 0], 0, 0),
    ("Interest & Others", [831, 2582, 3311, 3378, 6065.2], 5430, 1919),
]
DESP = [
    ("Bônus", [2019, 1997, 2507, 2777, 3792.0], 3053, 1048),
    ("Salários e benefícios", [1230, 1785, 2153, 2543, 3634.2], 3047, 1042),
    ("Administrativas e outras", [1485, 2166, 2505, 2748, 4071.0], 3732, 1362),
    ("Amortização de ágio", [253, 839, 899, 968, 1431.6], 1299, 428),
    ("Despesas tributárias (exceto IR)", [733, 968, 1063, 1316, 2272.0], 1900, 639),
]
IR = ([1839, 1649, 2507, 2913, 4617.2], 3557, 1202)
LL_AJ = [6493, 8306, 10419, 12322, 16685]
PL = [37380, 42372, 49382, 57467, 69970]
PL_3T26 = 81659
UNITS = [3835.373, 3825.373, 3811.254, 3807.904, 3862.552]
UNITS_3T26 = 3862.552
CART_CORP = [None, None, None, 221.6, 262.3]
CART_CORP_3T26 = 301.906
CART_CONS = [None, None, None, 52.658, 64.479]
CART_CONS_3T26 = 84.030
BASILEIA = [0.157, 0.151, 0.175, 0.157, 0.155]
BASILEIA_3T26 = 0.163
ROAE = [0.203, 0.208, 0.227, 0.231, 0.269]
AUM = [980.5, 1253.8, 1569.0, 1892.8, 2481.8]
ATIVOS = [346.1, 450.6, 493.2, 646.8, 806.0]
FONTE_ANO = {2021: "4T22", 2022: "4T22", 2023: "4T24", 2024: "4T25", 2025: "4T25"}


def mercado() -> dict:
    a = Armazem()
    preco = a.sql("select data, fechamento from cotacoes where ticker='BPAC11' order by data desc limit 1")
    nt = a.sql("select data, taxa_compra from ntnb where vencimento='2035-05-15' and titulo='Tesouro IPCA+' "
               "order by data desc limit 1")
    fo = a.sql("select indicador, ano_referencia, mediana, data_divulgacao from focus where "
               "data_divulgacao=(select max(data_divulgacao) from focus)")
    selic = {int(r.ano_referencia): r.mediana / 100 for r in fo[fo.indicador == "Selic"].itertuples()}
    ipca = {int(r.ano_referencia): r.mediana / 100 for r in fo[fo.indicador == "IPCA"].itertuples()}
    p = a.sql("select data, fechamento from cotacoes where ticker='BPAC11' and data >= current_date - 760")
    i = a.sql("select data, fechamento from indices where indice='IBOV' and data >= current_date - 760")
    x = pd.concat([p.set_index("data")["fechamento"], i.set_index("data")["fechamento"]], axis=1,
                  keys=["b", "i"], sort=True).dropna()
    x.index = pd.to_datetime(x.index)
    w = x.resample("W-FRI").last().pct_change().dropna()
    beta = float(w.cov().iloc[0, 1] / w["i"].var())
    cvm = a.sql(f"""select year(dt_refer) ano, conta, valor/1e6 v from demonstracoes where cnpj='{CNPJ}'
        and tipo='DFP' and formato='con' and ordem='atual' and month(dt_refer)=12
        and conta in ('1','2.08','2.08.09','3.01','3.04.01','3.05','3.06','3.09','3.09.01')
        and year(dt_refer) between 2021 and 2025
        qualify row_number() over (partition by dt_refer, conta order by versao desc)=1""")
    return {"preco": float(preco.fechamento.iloc[0]), "data_preco": pd.Timestamp(preco.data.iloc[0]),
            "ntnb": float(nt.taxa_compra.iloc[0]), "data_ntnb": pd.Timestamp(nt.data.iloc[0]),
            "selic": selic, "ipca": ipca, "data_focus": pd.Timestamp(fo.data_divulgacao.iloc[0]),
            "beta": beta, "n_semanas": len(w), "cvm": cvm.pivot(index="conta", columns="ano", values="v")}


# ----------------------------------------------------------------------------------------------- helpers
def linha_anos(ws, r, valores_h=None, tipo_h=INPUT, formula_p=None, tipo_p=FORMULA, fmt=E.NUM, negrito=False,
               cols_h=None):
    """valores_h: lista (por ano histórico) de número/fórmula/None; formula_p: f(col_letra, col_anterior)->str."""
    for k, a in enumerate(ANOS_H):
        if valores_h is not None and valores_h[k] is not None:
            E.celula(ws, f"{CH[k]}{r}", valores_h[k], tipo_h, fmt, negrito)
    if formula_p:
        for k, a in enumerate(ANOS_P):
            c, ant = CP[k], L(COL[a] - 1)
            v = formula_p(c, ant)
            if v is not None:
                E.celula(ws, f"{c}{r}", v, tipo_p, fmt, negrito)


def premissa_linha(ws, r, valores, fmt=E.PCT, de=2027):
    for a, v in zip(range(de, 2036), valores, strict=True):
        E.celula(ws, f"{L(COL[a])}{r}", v, PREMISSA, fmt)


# ----------------------------------------------------------------------------------------------- modelo
def gerar(saida: Path | None = None, analise: dict | None = None) -> tuple[Path, dict]:
    m = mercado()
    hoje = pd.Timestamp.today().normalize()
    wb = Workbook()
    wb.remove(wb.active)
    como = wb.create_sheet("Como ler")
    revisar = wb.create_sheet("O que revisar")
    org = wb.create_sheet("Organization")
    info = wb.create_sheet("Information")
    bu = wb.create_sheet("Build Up")
    val = wb.create_sheet("Valuation")
    fsm = wb.create_sheet("FSM")
    hist = wb.create_sheet("Histórico")
    larg = {"A": 3.7, "B": 46, **{L(c): 10.5 for c in range(3, 18)}, "R": 2, LN: 90}

    # =========================================================================== Histórico
    ws = hist
    E.preparar(ws, E.CORES_ABA["demonstracoes"], larg, "C4")
    E.cabecalho(ws, 3, "em R$ milhões", [*ANOS_H, "9M26", "3T26"], n_hist=7, col_nota=NOTA)
    H9, H3 = "H", "I"
    R: dict[str, int] = {}
    r = 5
    E.secao(ws, r, "DRE gerencial ajustada (releases de resultado)", 19)
    r += 2
    R["rec"] = r
    E.rotulo(ws, r, "(=) Receita total", negrito=True)
    seg_rows = []
    for k, (nome, h, n9, n3) in enumerate(SEG):
        rr = r + 1 + k
        seg_rows.append(rr)
        E.rotulo(ws, rr, nome, recuo=1)
        linha_anos(ws, rr, h)
        E.celula(ws, f"{H9}{rr}", n9, INPUT)
        E.celula(ws, f"{H3}{rr}", n3, INPUT)
    for c in [*CH, H9, H3]:
        E.celula(ws, f"{c}{r}", f"=SUM({c}{seg_rows[0]}:{c}{seg_rows[-1]})", SOMA)
    E.nota(ws, r, NOTA, "2021–2022: " + cita("4T22", r"^Receitas Ajustadas") + " · 2023–2024: "
           + cita("4T24", r"^Receitas Ajustadas") + " · 2025 pro forma c/ PAN: "
           + cita("4T25", r"Receitas Reportadas Incluindo") + " · 9M26/3T26: " + cita("3T26", r"^Receitas Ajustadas"))
    E.nota(ws, seg_rows[-2], NOTA, "Linha descontinuada em 2025: Banco PAN passou a ser consolidado em Consumer Finance")
    E.nota(ws, seg_rows[5], NOTA, "Antes de 2025 o PAN aparecia como participação (linha Participações)")
    r = seg_rows[-1] + 2
    desp_rows = []
    for k, (nome, h, n9, n3) in enumerate(DESP):
        rr = r + k
        desp_rows.append(rr)
        E.rotulo(ws, rr, f"(-) {nome}", recuo=1)
        linha_anos(ws, rr, [-v for v in h])
        E.celula(ws, f"{H9}{rr}", -n9, INPUT)
        E.celula(ws, f"{H3}{rr}", -n3, INPUT)
    E.nota(ws, desp_rows[0], NOTA, cita("4T25", r"^Despesas Operacionais Ajustadas") + " · "
           + cita("3T26", r"^Despesas Operacionais Ajustadas") + " · 2025 pro forma: " + cita("4T25", r"FY 2025 Banco PAN"))
    r = desp_rows[-1] + 1
    R["desp"] = r
    E.rotulo(ws, r, "(=) Despesas operacionais", negrito=True)
    for c in [*CH, H9, H3]:
        E.celula(ws, f"{c}{r}", f"=SUM({c}{desp_rows[0]}:{c}{desp_rows[-1]})", SOMA)
    r += 2
    R["lair"] = r
    E.rotulo(ws, r, "(=) Lucro antes dos impostos", negrito=True)
    for c in [*CH, H9, H3]:
        E.celula(ws, f"{c}{r}", f"={c}{R['rec']}+{c}{R['desp']}", SOMA)
    r += 1
    R["ir"] = r
    E.rotulo(ws, r, "(-) Imposto de renda e contribuição social", recuo=1)
    linha_anos(ws, r, [-v for v in IR[0]])
    E.celula(ws, f"{H9}{r}", -IR[1], INPUT)
    E.celula(ws, f"{H3}{r}", -IR[2], INPUT)
    E.nota(ws, r, NOTA, cita("4T25", r"^Imposto de Renda +Ajustado") + " · " + cita("3T26", r"^Imposto de Renda +Ajustado"))
    r += 1
    R["ll"] = r
    E.rotulo(ws, r, "(=) Lucro líquido", negrito=True)
    for c in [*CH, H9, H3]:
        E.celula(ws, f"{c}{r}", f"={c}{R['lair']}+{c}{R['ir']}", SOMA)
    r += 1
    R["llaj"] = r
    E.rotulo(ws, r, "Lucro líquido ajustado (reportado)", recuo=1)
    linha_anos(ws, r, LL_AJ)
    E.celula(ws, f"{H9}{r}", 15278, INPUT)
    E.celula(ws, f"{H3}{r}", 5327, INPUT)
    E.nota(ws, r, NOTA, "O banco soma de volta a amortização de ágio (após impostos) · " + cita("4T25", r"Lucro líquido Ajustado"))

    r += 3
    E.secao(ws, r, "Balanço e indicadores (releases)", 19)
    r += 2
    linhas_bal = [
        ("pl", "Patrimônio líquido (fim do período)", PL, PL_3T26, E.NUM, "Tabela 'Destaques e principais indicadores'"),
        ("units", "Units (milhões, equivalente: 1 unit = 3 ações)", UNITS, UNITS_3T26, E.NUM1, "Número de ações ÷ 3"),
        ("ccorp", "Carteira Corporate Lending (R$ bi)", CART_CORP, CART_CORP_3T26, E.NUM1,
         cita("4T25", r"A carteira de crédito manteve crescimento") + " · " + cita("3T26", r"Corporate Lending Wealth")),
        ("ccons", "Carteira Consumer Finance (R$ bi)", CART_CONS, CART_CONS_3T26, E.NUM1,
         "2024 = carteira do PAN (ainda não consolidado) · " + cita("4T25", r"Veículos Consignado")),
        ("basel", "Índice de Basileia", BASILEIA, BASILEIA_3T26, E.PCT, "Destaques e principais indicadores"),
        ("roae", "ROAE ajustado (reportado)", ROAE, 0.269, E.PCT, "3T26: acumulado 9M26"),
        ("aum", "AuM + WuM (R$ bi)", AUM, 2799.8, E.NUM1, ""),
        ("ativos", "Ativos totais (R$ bi)", ATIVOS, 944.8, E.NUM1, ""),
    ]
    for k, (key, nome, h, v3, fmt, fonte) in enumerate(linhas_bal):
        rr = r + k
        R[key] = rr
        E.rotulo(ws, rr, nome)
        linha_anos(ws, rr, h, fmt=fmt)
        E.celula(ws, f"{H9}{rr}", v3, INPUT, fmt)
        E.nota(ws, rr, NOTA, fonte)
    E.nota(ws, r - 1, NOTA, "Coluna 9M26 = posição em 30/09/2026")

    r += len(linhas_bal) + 2
    E.secao(ws, r, "Demonstrações contábeis consolidadas (CVM · DFP, IFRS)", 19)
    r += 2
    cvm = m["cvm"]
    for key, conta, nome in [("cvm_ri", "3.01", "Receitas da intermediação financeira"),
                             ("cvm_serv", "3.04.01", "Receitas de prestação de serviços"),
                             ("cvm_lair", "3.05", "Resultado antes dos tributos"),
                             ("cvm_ir", "3.06", "IR e contribuição social"),
                             ("cvm_ll", "3.09", "Lucro consolidado"),
                             ("cvm_llc", "3.09.01", "Lucro atribuído aos controladores"),
                             ("cvm_at", "1", "Ativo total"),
                             ("cvm_pl", "2.08", "Patrimônio líquido consolidado"),
                             ("cvm_nc", "2.08.09", "(-) Participação de não controladores")]:
        R[key] = r
        E.rotulo(ws, r, f"{nome} [{conta}]")
        linha_anos(ws, r, [round(float(cvm.loc[conta, a]), 1) if conta in cvm.index and a in cvm.columns else None
                           for a in ANOS_H])
        r += 1
    E.nota(ws, R["cvm_ri"], NOTA, "CVM, Dados Abertos DFP (demonstrações consolidadas), versão mais recente de cada ano")
    E.nota(ws, R["cvm_serv"], NOTA, "2024 sem valor nesta conta no arquivo da CVM (reclassificação de layout)")
    R["cvm_plc"] = r
    E.rotulo(ws, r, "(=) PL dos controladores", negrito=True)
    for c in CH:
        E.celula(ws, f"{c}{r}", f"={c}{R['cvm_pl']}-{c}{R['cvm_nc']}", SOMA)
    r += 2
    R["chk_ll"] = r
    E.rotulo(ws, r, "Check: lucro gerencial × contábil (até 10%)")
    for c in CH:
        E.celula(ws, f"{c}{r}", f'=IF(ABS({c}{R["ll"]}/{c}{R["cvm_llc"]}-1)<=0.1,"Ok","Error")', CHECK, None, True)
    E.nota(ws, r, NOTA, "Diferenças pequenas são normais (o gerencial reclassifica itens). 2021 = Error de propósito: lucro gerencial " \
           "R$6,3 bi × contábil R$7,2 bi (13%), por ajustes do gerencial naquele ano — não afeta a projeção")
    r += 1
    R["chk_pl"] = r
    E.rotulo(ws, r, "Check: PL gerencial × PL controladores CVM (até 10%)")
    for c in CH:
        E.celula(ws, f"{c}{r}", f'=IF(ABS({c}{R["pl"]}/{c}{R["cvm_plc"]}-1)<=0.1,"Ok","Error")', CHECK, None, True)
    E.checks_condicionais(ws, f"C{R['chk_ll']}:G{R['chk_pl']}")
    RH = R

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
    E.nota(ws, 2, 6, "← escolha o cenário (muda carteiras, Wealth, IB e ROE de longo prazo)")
    E.cabecalho(ws, 3, "em R$ milhões", ANOS, n_hist=5, col_nota=NOTA)
    B: dict[str, int] = {}

    # ---- bloco 2026E (9M realizado + 4T estimado)
    r = 5
    E.secao(ws, r, "2026E = 9M26 realizado + 4T26 estimado", 19)
    r += 1
    for j, t in enumerate(["9M26", "3T26", "Cresc. 4T vs 3T", "4T26E", "2026E"]):
        c = ws.cell(r, 3 + j, t)
        c.font = E.fonte(b=True)
        c.border = E.BAIXO
    r += 1
    itens26 = [(f"seg{k}", s[0], seg_rows[k], 1) for k, s in enumerate(SEG)] + \
              [(f"desp{k}", d[0], desp_rows[k], -1) for k, d in enumerate(DESP)]
    cresc4t = {"seg0": 0.25, "seg2": 0.0}  # IB: 4T sazonalmente mais forte
    for key, nome, hr, _s in itens26:
        B[key + "_26"] = r
        E.rotulo(ws, r, nome, recuo=1)
        E.celula(ws, f"C{r}", f"='Histórico'!{H9}{hr}", LINK)
        E.celula(ws, f"D{r}", f"='Histórico'!{H3}{hr}", LINK)
        E.celula(ws, f"E{r}", cresc4t.get(key, 0.0), PREMISSA, E.PCT)
        E.celula(ws, f"F{r}", f"=D{r}*(1+E{r})")
        E.celula(ws, f"G{r}", f"=C{r}+F{r}", SOMA)
        r += 1
    E.nota(ws, B["seg0_26"], NOTA, "🟡 4T costuma concentrar fechamentos de M&A/ECM; +25% sobre o 3T26 fraco (pré-eleição). "
           + cita("3T26", r"Investment Banking gerou receitas"))
    E.nota(ws, B["seg1_26"], NOTA, "🟢 demais linhas: 4T26 = ritmo do 3T26 (sem crescimento), conservador")
    B["ir_26"] = r
    E.rotulo(ws, r, "Alíquota efetiva de IR 9M26", recuo=1)
    E.celula(ws, f"G{r}", f"=-'Histórico'!{H9}{RH['ir']}/'Histórico'!{H9}{RH['lair']}", FORMULA, E.PCT)
    r += 2

    # ---- direcionadores
    def cenarios(r0, nome, base, up, down, fonte):
        """Três linhas de premissa (Base/Upside/Downside) + linha usada (INDEX/MATCH no switch)."""
        E.rotulo(ws, r0, nome, italico=True)
        for j, (cen, vals) in enumerate([("Base Case", base), ("Upside Case", up), ("Downside Case", down)]):
            rr = r0 + 1 + j
            E.rotulo(ws, rr, cen, recuo=2)
            premissa_linha(ws, rr, vals)
        for a in range(2027, 2036):
            c = L(COL[a])
            E.celula(ws, f"{c}{r0}", f"=INDEX({c}{r0 + 1}:{c}{r0 + 3},MATCH($D$2,$B{r0 + 1}:$B{r0 + 3},0))",
                     PCT_LINHA, E.PCT)
        E.nota(ws, r0, NOTA, fonte)
        return r0

    def recuar(lst):
        return [f"  {x}" for x in lst]

    # Corporate Lending
    E.secao(ws, r, "Corporate Lending & Business Banking — carteira × margem", 19)
    r += 2
    B["cc"] = r
    E.rotulo(ws, r, "Carteira Corporate (R$ bi, fim do ano)", negrito=True)
    linha_anos(ws, r, [f"='Histórico'!{c}{RH['ccorp']}" if CART_CORP[k] else None for k, c in enumerate(CH)],
               tipo_h=LINK, fmt=E.NUM1)
    r += 1
    B["cc_g"] = r
    E.rotulo(ws, r, "YoY Growth", italico=True)
    r += 1
    cen_cc = cenarios(r, "Crescimento da carteira (cenário em uso)",
                      [.18, .16, .14, .12, .11, .10, .09, .08, .08],
                      [.21, .19, .17, .15, .13, .12, .10, .09, .09],
                      [.12, .10, .09, .08, .08, .07, .07, .07, .07],
                      "🟡 Carteira cresceu 29% (2024), 18% (2025) e 25% a.a. no 3T26; desacelera com a base maior e "
                      "converge a ~2x o PIB nominal. " + cita("3T26", r"Portfólio de Crédito"))
    B["cen_cc"] = cen_cc
    r += 4
    E.celula(ws, f"H{B['cc']}", f"='Histórico'!{H9}{RH['ccorp']}*1.04", FORMULA, E.NUM1)
    E.nota(ws, B["cc"], NOTA, "2026E = saldo de set/26 × 1,04 (4T no ritmo médio trimestral de 2026)")
    for a in range(2027, 2036):
        c, ant = L(COL[a]), L(COL[a] - 1)
        E.celula(ws, f"{c}{B['cc']}", f"={ant}{B['cc']}*(1+{c}{cen_cc})", FORMULA, E.NUM1, True)
    for a in ANOS[4:]:
        c, ant = L(COL[a]), L(COL[a] - 1)
        E.celula(ws, f"{c}{B['cc_g']}", f"=IFERROR({c}{B['cc']}/{ant}{B['cc']}-1,\"-\")", PCT_LINHA, E.PCT)
    B["cc_m"] = r
    E.rotulo(ws, r, "Receita / carteira média (margem)")
    E.celula(ws, f"G{r}", f"=G{r + 1}/AVERAGE(F{B['cc']}:G{B['cc']})/1000", FORMULA, E.PCT)
    E.celula(ws, f"H{r}", f"=H{r + 1}/AVERAGE(G{B['cc']}:H{B['cc']})/1000", FORMULA, E.PCT)
    premissa_linha(ws, r, [f"=$H${r}"] * 9)
    E.nota(ws, r, NOTA, "🟡 Mantida no nível de 2026E. Sobe com Selic alta e cai com competição; ver release.")
    r += 1
    B["cc_rec"] = r
    E.rotulo(ws, r, "Receita Corporate Lending", negrito=True)
    linha_anos(ws, r, [f"='Histórico'!{c}{seg_rows[1]}" for c in CH], tipo_h=LINK)
    E.celula(ws, f"H{r}", f"=G{B['seg1_26']}", FORMULA, E.NUM, True)
    for a in range(2027, 2036):
        c, ant = L(COL[a]), L(COL[a] - 1)
        E.celula(ws, f"{c}{r}", f"={c}{B['cc_m']}*AVERAGE({ant}{B['cc']}:{c}{B['cc']})*1000", FORMULA, E.NUM, True)
    r += 2

    # Consumer
    E.secao(ws, r, "Consumer Finance & Banking (Banco PAN) — carteira × margem", 19)
    r += 2
    B["cf"] = r
    E.rotulo(ws, r, "Carteira Consumer (R$ bi, fim do ano)", negrito=True)
    linha_anos(ws, r, [f"='Histórico'!{c}{RH['ccons']}" if CART_CONS[k] else None for k, c in enumerate(CH)],
               tipo_h=LINK, fmt=E.NUM1)
    r += 1
    B["cf_g"] = r
    E.rotulo(ws, r, "YoY Growth", italico=True)
    r += 1
    cen_cf = cenarios(r, "Crescimento da carteira (cenário em uso)",
                      [.20, .17, .15, .13, .11, .10, .09, .08, .08],
                      [.24, .20, .17, .15, .13, .11, .10, .09, .09],
                      [.12, .10, .09, .08, .08, .07, .07, .07, .07],
                      "🟡 Carteira foi de R$64,5 bi (dez/25) a R$84,0 bi (set/26) com HSBC Uruguai e originação; "
                      "crédito ao consumidor é mais sensível ao ciclo (por isso o Downside é mais duro).")
    B["cen_cf"] = cen_cf
    r += 4
    E.celula(ws, f"H{B['cf']}", f"='Histórico'!{H9}{RH['ccons']}*1.04", FORMULA, E.NUM1)
    for a in range(2027, 2036):
        c, ant = L(COL[a]), L(COL[a] - 1)
        E.celula(ws, f"{c}{B['cf']}", f"={ant}{B['cf']}*(1+{c}{cen_cf})", FORMULA, E.NUM1, True)
    for a in ANOS[4:]:
        c, ant = L(COL[a]), L(COL[a] - 1)
        E.celula(ws, f"{c}{B['cf_g']}", f"=IFERROR({c}{B['cf']}/{ant}{B['cf']}-1,\"-\")", PCT_LINHA, E.PCT)
    B["cf_m"] = r
    E.rotulo(ws, r, "Receita / carteira média (margem)")
    E.celula(ws, f"H{r}", f"=H{r + 1}/AVERAGE(G{B['cf']}:H{B['cf']})/1000", FORMULA, E.PCT)
    premissa_linha(ws, r, [f"=$H${r}"] * 9)
    E.nota(ws, r, NOTA, "🟡 Mantida no nível de 2026E (receita líquida de provisões, por isso parece baixa p/ consumo)")
    r += 1
    B["cf_rec"] = r
    E.rotulo(ws, r, "Receita Consumer Finance & Banking", negrito=True)
    linha_anos(ws, r, [f"='Histórico'!{c}{seg_rows[5]}" for c in CH], tipo_h=LINK)
    E.celula(ws, f"H{r}", f"=G{B['seg5_26']}", FORMULA, E.NUM, True)
    for a in range(2027, 2036):
        c, ant = L(COL[a]), L(COL[a] - 1)
        E.celula(ws, f"{c}{r}", f"={c}{B['cf_m']}*AVERAGE({ant}{B['cf']}:{c}{B['cf']})*1000", FORMULA, E.NUM, True)
    r += 2

    # Linhas por crescimento
    def por_crescimento(r, chave, titulo, seg_k, cen=None, base=None, fonte=""):
        E.secao(ws, r, titulo, 19)
        r += 2
        rg = r
        B[chave + "_g"] = rg
        if cen:
            cenarios(r, "Crescimento da receita (cenário em uso)", *cen, fonte)
            r += 4
        else:
            E.rotulo(ws, r, "Crescimento da receita", italico=True)
            premissa_linha(ws, r, base)
            E.nota(ws, r, NOTA, fonte)
            r += 1
        B[chave] = r
        E.rotulo(ws, r, f"Receita {titulo.split(' —')[0]}", negrito=True)
        linha_anos(ws, r, [f"='Histórico'!{c}{seg_rows[seg_k]}" for c in CH], tipo_h=LINK)
        E.celula(ws, f"H{r}", f"=G{B[f'seg{seg_k}_26']}", FORMULA, E.NUM, True)
        for a in range(2027, 2036):
            c, ant = L(COL[a]), L(COL[a] - 1)
            E.celula(ws, f"{c}{r}", f"={ant}{r}*(1+{c}{rg})", FORMULA, E.NUM, True)
        r += 1
        E.rotulo(ws, r, "YoY Growth", italico=True)
        for a in ANOS[1:]:
            c, ant = L(COL[a]), L(COL[a] - 1)
            E.celula(ws, f"{c}{r}", f"=IFERROR({c}{B[chave]}/{ant}{B[chave]}-1,\"-\")", PCT_LINHA, E.PCT)
        return r + 2

    r = por_crescimento(r, "wm_rec", "Wealth Management & Personal Banking — crescimento", 4,
                        cen=([.18, .15, .13, .12, .11, .10, .09, .08, .08],
                             [.21, .18, .16, .14, .12, .11, .10, .09, .09],
                             [.12, .10, .09, .08, .08, .07, .07, .07, .07]),
                        fonte="🟡 Receita +33% (2025) e +24% (9M26) com captação líquida forte (R$30 bi no 3T26); "
                              "desacelera para ~PIB nominal + ganho de participação. " + cita("3T26", r"Wealth Management & Personal Banking reportou"))
    r = por_crescimento(r, "am_rec", "Asset Management — crescimento", 3,
                        base=[.12, .11, .10, .09, .09, .08, .08, .07, .07],
                        fonte="🟡 +24% (2025), +13% (9M26); taxa de administração acompanha AuM (R$1,4 tri). "
                              + cita("3T26", r"As receitas de Asset Management"))
    r = por_crescimento(r, "ib_rec", "Investment Banking — crescimento", 0,
                        cen=([.25, .10, .09, .08, .08, .08, .07, .07, .07],
                             [.40, .12, .10, .09, .08, .08, .07, .07, .07],
                             [.05, .06, .06, .06, .06, .06, .06, .06, .06]),
                        fonte="🔴 2026 fraco (pré-eleição, -19% no 9M26); 2027 assume reabertura do mercado de capitais. "
                              "É a linha mais cíclica do banco.")

    # S&T e I&O sobre o PL
    E.secao(ws, r, "Sales & Trading e Interest & Others — retorno sobre o capital", 19)
    r += 2
    B["pl_ini"] = r
    E.rotulo(ws, r, "PL inicial (vem da FSM)")
    for a in ANOS_P:
        c = L(COL[a])
        E.celula(ws, f"{c}{r}", f"=FSM!{c}{{PLINI}}", LINK)
    r += 1
    B["st_pct"] = r
    E.rotulo(ws, r, "Sales & Trading / PL inicial")
    E.celula(ws, f"H{r}", f"=H{r + 1}/H{B['pl_ini']}", FORMULA, E.PCT)
    premissa_linha(ws, r, [f"=$H${r}"] * 9)
    E.nota(ws, r, NOTA, "🟡 S&T usa o balanço do banco: escala com o capital. Mantido o retorno de 2026E (~9%).")
    r += 1
    B["st_rec"] = r
    E.rotulo(ws, r, "Receita Sales & Trading", negrito=True)
    linha_anos(ws, r, [f"='Histórico'!{c}{seg_rows[2]}" for c in CH], tipo_h=LINK)
    E.celula(ws, f"H{r}", f"=G{B['seg2_26']}", FORMULA, E.NUM, True)
    for a in range(2027, 2036):
        c = L(COL[a])
        E.celula(ws, f"{c}{r}", f"={c}{B['st_pct']}*{c}{B['pl_ini']}", FORMULA, E.NUM, True)
    r += 2
    B["cdi"] = r
    E.rotulo(ws, r, "CDI médio do ano (Focus)")
    sel = m["selic"]
    sel[2025] = 0.15
    for a in ANOS_P:
        s1, s0 = sel.get(a, sel[max(sel)]), sel.get(a - 1, sel[max(sel)])
        E.celula(ws, f"{L(COL[a])}{r}", round((s0 + s1) / 2, 5), PREMISSA, E.PCT)
    E.nota(ws, r, NOTA, f"🟢 Média da Selic de fim de ano anterior e atual, Focus de {m['data_focus']:%d/%m/%Y}; "
           "depois de 2030 fica no último valor do Focus")
    r += 1
    B["io_f"] = r
    E.rotulo(ws, r, "Fator: Interest & Others ÷ (PL inicial × CDI)")
    E.celula(ws, f"H{r}", f"=H{r + 1}/(H{B['pl_ini']}*H{B['cdi']})", FORMULA, E.PCT)
    premissa_linha(ws, r, [f"=$H${r}"] * 9)
    E.nota(ws, r, NOTA, "🟡 'Interest & Others' é basicamente o CDI ganho sobre o capital próprio do banco; "
           "o fator (<100%) capta custos de carregamento. Mantido o de 2026E.")
    r += 1
    B["io_rec"] = r
    E.rotulo(ws, r, "Receita Interest & Others", negrito=True)
    linha_anos(ws, r, [f"='Histórico'!{c}{seg_rows[7]}" for c in CH], tipo_h=LINK)
    E.celula(ws, f"H{r}", f"=G{B['seg7_26']}", FORMULA, E.NUM, True)
    for a in range(2027, 2036):
        c = L(COL[a])
        E.celula(ws, f"{c}{r}", f"={c}{B['io_f']}*{c}{B['pl_ini']}*{c}{B['cdi']}", FORMULA, E.NUM, True)
    r += 1
    B["pi_rec"] = r
    E.rotulo(ws, r, "Principal Investments + Participações", negrito=True)
    linha_anos(ws, r, [f"='Histórico'!{c}{seg_rows[6]}" for c in CH], tipo_h=LINK)
    for a in ANOS_P:
        E.celula(ws, f"{L(COL[a])}{r}", 0, PREMISSA)
    E.nota(ws, r, NOTA, "🟢 Linha descontinuada (PAN agora dentro de Consumer Finance)")
    r += 3

    # Despesas e outras premissas
    E.secao(ws, r, "Despesas, impostos e distribuição", 19)
    r += 2
    B["rec_tot"] = r
    E.rotulo(ws, r, "Receita total (vem da FSM)")
    for a in ANOS:
        c = L(COL[a])
        E.celula(ws, f"{c}{r}", f"=FSM!{c}{{REC}}", LINK)
    r += 1
    desp_pct = {}
    for k, (nome, *_r) in enumerate(DESP):
        if k == 3:
            continue
        desp_pct[k] = r
        E.rotulo(ws, r, f"{nome} / receita")
        linha_anos(ws, r, [f"=-'Histórico'!{c}{desp_rows[k]}/{c}{B['rec_tot']}" for c in CH], tipo_h=FORMULA,
                   fmt=E.PCT)
        E.celula(ws, f"H{r}", f"=-G{B[f'desp{k}_26']}/H{B['rec_tot']}", FORMULA, E.PCT)
        premissa_linha(ws, r, [f"=$H${r}"] * 9)
        r += 1
    E.nota(ws, desp_pct[0], NOTA, "🟢 Bônus é % do resultado (programa de participação nos lucros) — mantido o de 2026E")
    E.nota(ws, desp_pct[1], NOTA, "🟡 Índice de remuneração (bônus+salários) ~20% é guiado pelo banco; mantido")
    E.nota(ws, desp_pct[2], NOTA, "🟡 Subiu em 2026 com HSBC Uruguai; ganho de escala poderia reduzir (Upside não mexe aqui)")
    E.nota(ws, desp_pct[4], NOTA, "🟢 PIS/Cofins/ISS: proporcional à receita")
    B["admin"] = desp_pct[2]
    B["agio"] = r
    E.rotulo(ws, r, "Amortização de ágio (R$ milhões)")
    linha_anos(ws, r, [f"=-'Histórico'!{c}{desp_rows[3]}" for c in CH], tipo_h=LINK)
    E.celula(ws, f"H{r}", f"=-G{B['desp3_26']}")
    premissa_linha(ws, r, [f"=$H${r}"] * 4 + [f"=$H${r}*0.5"] * 5, fmt=E.NUM)
    E.nota(ws, r, NOTA, "🔴 Sem cronograma público de amortização; mantido até 2030 e metade depois. "
           "Não afeta o lucro ajustado.")
    r += 1
    B["aliq"] = r
    E.rotulo(ws, r, "Alíquota efetiva de IR/CS")
    linha_anos(ws, r, [f"=-'Histórico'!{c}{RH['ir']}/'Histórico'!{c}{RH['lair']}" for c in CH], tipo_h=FORMULA, fmt=E.PCT)
    E.celula(ws, f"H{r}", f"=G{B['ir_26']}", FORMULA, E.PCT)
    premissa_linha(ws, r, [0.20] * 9)
    E.nota(ws, r, NOTA, "🟡 Alíquota nominal 45% (bancos) reduzida por JCP e lucros no exterior; histórico ~20%. "
           + cita("3T26", r"Nossa alíquota efetiva"))
    r += 1
    B["payout"] = r
    E.rotulo(ws, r, "Payout (dividendos + JCP / lucro líquido)")
    for a, v in zip(ANOS_P, [.25, .30, .35, .40, .45, .50, .55, .55, .60, .60], strict=True):
        E.celula(ws, f"{L(COL[a])}{r}", v, PREMISSA, E.PCT)
    E.nota(ws, r, NOTA, "🟡 Histórico ~20–35% (banco retém para crescer). Sobe gradualmente porque, com o crescimento "
           "desacelerando, reter lucro demais só acumula capital parado: crescimento sustentável = ROE × (1 − payout)")
    r += 1
    B["units"] = r
    E.rotulo(ws, r, "Units em circulação (milhões)")
    linha_anos(ws, r, [f"='Histórico'!{c}{RH['units']}" for c in CH], tipo_h=LINK, fmt=E.NUM1)
    E.celula(ws, f"H{r}", f"='Histórico'!{H9}{RH['units']}", LINK, E.NUM1)
    premissa_linha(ws, r, [f"=$H${r}"] * 9, fmt=E.NUM1)
    E.nota(ws, r, NOTA, "🟢 Sem recompras/emissões projetadas")
    r += 1
    B["alav"] = r
    E.rotulo(ws, r, "Limite de alavancagem: carteira / PL (x)")
    for a in ANOS_P:
        E.celula(ws, f"{L(COL[a])}{r}", 6.5, PREMISSA, E.MULT)
    E.nota(ws, r, NOTA, "🟡 Hoje ~4,7x. Acima de ~6,5x o capital (Basileia) provavelmente não sustentaria o crescimento")
    r += 1
    B["basmin"] = r
    E.rotulo(ws, r, "Basileia mínima confortável")
    for a in ANOS_P:
        E.celula(ws, f"{L(COL[a])}{r}", 0.13, PREMISSA, E.PCT)
    E.nota(ws, r, NOTA, "🟢 Mínimo regulatório 10,5% + colchões; o BTG opera entre 15% e 17%")
    RB = B

    # =========================================================================== FSM
    ws = fsm
    E.preparar(ws, E.CORES_ABA["demonstracoes"], larg, "C4")
    E.cabecalho(ws, 3, "em R$ milhões", ANOS, n_hist=5, col_nota=NOTA)
    F: dict[str, int] = {}
    r = 5
    E.secao(ws, r, "DRE gerencial (histórico + projeção)", 19)
    r += 2
    F["rec"] = r
    E.rotulo(ws, r, "(=) Receita total", negrito=True)
    r += 1
    F["rec_g"] = r
    E.rotulo(ws, r, "YoY Growth", italico=True)
    r += 1
    fonte_seg = {0: "ib_rec", 1: "cc_rec", 2: "st_rec", 3: "am_rec", 4: "wm_rec", 5: "cf_rec", 6: "pi_rec", 7: "io_rec"}
    fseg = []
    for k, (nome, *_r) in enumerate(SEG):
        fseg.append(r)
        E.rotulo(ws, r, nome, recuo=1)
        linha_anos(ws, r, [f"='Histórico'!{c}{seg_rows[k]}" for c in CH], tipo_h=LINK,
                   formula_p=lambda c, ant, k=k: f"='Build Up'!{c}{RB[fonte_seg[k]]}", tipo_p=LINK)
        r += 1
    for a in ANOS:
        c, ant = L(COL[a]), L(COL[a] - 1)
        E.celula(ws, f"{c}{F['rec']}", f"=SUM({c}{fseg[0]}:{c}{fseg[-1]})", SOMA)
        if a > 2021:
            E.celula(ws, f"{c}{F['rec_g']}", f"={c}{F['rec']}/{ant}{F['rec']}-1", PCT_LINHA, E.PCT)
    r += 1
    fdesp = []
    for k, (nome, *_r) in enumerate(DESP):
        fdesp.append(r)
        E.rotulo(ws, r, f"(-) {nome}", recuo=1)
        if k == 3:
            fp = (lambda c, ant: f"=-'Build Up'!{c}{RB['agio']}")
        else:
            fp = (lambda c, ant, k=k: f"=-'Build Up'!{c}{desp_pct[k]}*{c}{F['rec']}")
        linha_anos(ws, r, [f"='Histórico'!{c}{desp_rows[k]}" for c in CH], tipo_h=LINK, formula_p=fp)
        r += 1
    for c in CP:
        E.celula(ws, f"{c}{fdesp[3]}", f"=-'Build Up'!{c}{RB['agio']}", LINK)
    F["desp"] = r
    E.rotulo(ws, r, "(=) Despesas operacionais", negrito=True)
    for a in ANOS:
        c = L(COL[a])
        E.celula(ws, f"{c}{r}", f"=SUM({c}{fdesp[0]}:{c}{fdesp[-1]})", SOMA)
    r += 1
    F["efic"] = r
    E.rotulo(ws, r, "Índice de eficiência (despesas / receita)", italico=True)
    r += 1
    F["remun"] = r
    E.rotulo(ws, r, "Índice de remuneração ((bônus + salários) / receita)", italico=True)
    for a in ANOS:
        c = L(COL[a])
        E.celula(ws, f"{c}{F['efic']}", f"=-{c}{F['desp']}/{c}{F['rec']}", PCT_LINHA, E.PCT)
        E.celula(ws, f"{c}{F['remun']}", f"=-({c}{fdesp[0]}+{c}{fdesp[1]})/{c}{F['rec']}", PCT_LINHA, E.PCT)
    r += 2
    F["lair"] = r
    E.rotulo(ws, r, "(=) Lucro antes dos impostos", negrito=True)
    F["ir"] = r + 1
    E.rotulo(ws, r + 1, "(-) IR e contribuição social", recuo=1)
    F["aliq"] = r + 2
    E.rotulo(ws, r + 2, "Tax Rate", italico=True)
    F["ll"] = r + 4
    E.rotulo(ws, r + 4, "(=) Lucro líquido", negrito=True)
    F["mg"] = r + 5
    E.rotulo(ws, r + 5, "% Net Margin", italico=True)
    F["llaj"] = r + 6
    E.rotulo(ws, r + 6, "Lucro líquido ajustado (+ ágio após 45% de IR)", recuo=1)
    for a in ANOS:
        c = L(COL[a])
        E.celula(ws, f"{c}{F['lair']}", f"={c}{F['rec']}+{c}{F['desp']}", SOMA)
        if a in ANOS_H:
            E.celula(ws, f"{c}{F['ir']}", f"='Histórico'!{c}{RH['ir']}", LINK)
            E.celula(ws, f"{c}{F['llaj']}", f"='Histórico'!{c}{RH['llaj']}", LINK)
        else:
            E.celula(ws, f"{c}{F['ir']}", f"=-{c}{F['lair']}*'Build Up'!{c}{RB['aliq']}")
            E.celula(ws, f"{c}{F['llaj']}", f"={c}{F['ll']}-{c}{fdesp[3]}*(1-0.45)")
        E.celula(ws, f"{c}{F['aliq']}", f"=-{c}{F['ir']}/{c}{F['lair']}", PCT_LINHA, E.PCT)
        E.celula(ws, f"{c}{F['ll']}", f"={c}{F['lair']}+{c}{F['ir']}", SOMA)
        E.celula(ws, f"{c}{F['mg']}", f"={c}{F['ll']}/{c}{F['rec']}", PCT_LINHA, E.PCT)
    E.nota(ws, F["llaj"], NOTA, "Mesmo critério do banco: soma de volta a amortização de ágio líquida de IR (45%)")
    r = F["llaj"] + 2

    E.secao(ws, r, "Patrimônio líquido e distribuição", 19)
    r += 2
    F["pl_ini"] = r
    E.rotulo(ws, r, "(=) PL início do período", borda=E.TB)
    F["pl_ll"] = r + 1
    E.rotulo(ws, r + 1, "(+) Lucro líquido", recuo=1)
    F["pl_div"] = r + 2
    E.rotulo(ws, r + 2, "(-) Dividendos e JCP / outros movimentos", recuo=1)
    F["payout"] = r + 3
    E.rotulo(ws, r + 3, "Payout (implícito no histórico)", italico=True)
    F["pl"] = r + 5
    E.rotulo(ws, r + 5, "(=) PL fim do período", negrito=True, borda=E.TB)
    F["pl_chk"] = r + 6
    E.rotulo(ws, r + 6, "Check")
    for a in ANOS:
        c, ant = L(COL[a]), L(COL[a] - 1)
        if a > 2021:
            E.celula(ws, f"{c}{F['pl_ini']}", f"={ant}{F['pl']}")
        E.celula(ws, f"{c}{F['pl_ll']}", f"={c}{F['ll']}")
        if a in ANOS_H:
            E.celula(ws, f"{c}{F['pl']}", f"='Histórico'!{c}{RH['pl']}", LINK, E.NUM, True)
            if a > 2021:
                E.celula(ws, f"{c}{F['pl_div']}", f"={c}{F['pl']}-{c}{F['pl_ini']}-{c}{F['pl_ll']}")
                E.celula(ws, f"{c}{F['payout']}", f"=-{c}{F['pl_div']}/{c}{F['pl_ll']}", PCT_LINHA, E.PCT)
                E.celula(ws, f"{c}{F['pl_chk']}",
                         f'=IF(ROUND({c}{F["pl_ini"]}+{c}{F["pl_ll"]}+{c}{F["pl_div"]}-{c}{F["pl"]},1)=0,"Ok","Error")',
                         CHECK, None, True)
        else:
            E.celula(ws, f"{c}{F['pl_div']}", f"=-{c}{F['pl_ll']}*'Build Up'!{c}{RB['payout']}")
            E.celula(ws, f"{c}{F['payout']}", f"=-{c}{F['pl_div']}/{c}{F['pl_ll']}", PCT_LINHA, E.PCT)
            E.celula(ws, f"{c}{F['pl']}", f"=SUM({c}{F['pl_ini']}:{c}{F['pl_div']})", SOMA)
            E.celula(ws, f"{c}{F['pl_chk']}",
                     f'=IF(ROUND({c}{F["pl"]}-{ant}{F["pl"]}-{c}{F["ll"]}-{c}{F["pl_div"]},1)=0,"Ok","Error")',
                     CHECK, None, True)
    E.nota(ws, F["pl_div"], NOTA, "Histórico: diferença entre PL final, inicial e lucro (dividendos, JCP, recompras, "
           "ajustes de avaliação e aquisições). 2025 inclui a incorporação do PAN.")
    E.checks_condicionais(ws, f"D{F['pl_chk']}:Q{F['pl_chk']}")
    r = F["pl_chk"] + 3

    E.secao(ws, r, "Crédito e capital", 19)
    r += 2
    F["cc"], F["cf"], F["ct"], F["ct_g"] = r, r + 1, r + 2, r + 3
    E.rotulo(ws, r, "Carteira Corporate (R$ bi)", recuo=1)
    E.rotulo(ws, r + 1, "Carteira Consumer (R$ bi)", recuo=1)
    E.rotulo(ws, r + 2, "(=) Carteira total (R$ bi)", negrito=True)
    E.rotulo(ws, r + 3, "YoY Growth", italico=True)
    F["alav"], F["alav_chk"] = r + 5, r + 6
    E.rotulo(ws, r + 5, "Carteira / PL (x)")
    E.rotulo(ws, r + 6, "Check: alavancagem abaixo do limite")
    F["bas"], F["bas_chk"] = r + 8, r + 9
    E.rotulo(ws, r + 8, "Índice de Basileia (estimado na projeção)")
    E.rotulo(ws, r + 9, "Check: Basileia acima do mínimo")
    for a in ANOS:
        c, ant = L(COL[a]), L(COL[a] - 1)
        if a >= 2024:
            E.celula(ws, f"{c}{F['cc']}", f"='Build Up'!{c}{RB['cc']}", LINK, E.NUM1)
            E.celula(ws, f"{c}{F['cf']}", f"='Build Up'!{c}{RB['cf']}", LINK, E.NUM1)
            E.celula(ws, f"{c}{F['ct']}", f"={c}{F['cc']}+{c}{F['cf']}", SOMA, E.NUM1)
            E.celula(ws, f"{c}{F['alav']}", f"={c}{F['ct']}*1000/{c}{F['pl']}", FORMULA, E.MULT)
        if a >= 2025:
            E.celula(ws, f"{c}{F['ct_g']}", f"={c}{F['ct']}/{ant}{F['ct']}-1", PCT_LINHA, E.PCT)
        if a in ANOS_H:
            E.celula(ws, f"{c}{F['bas']}", f"='Histórico'!{c}{RH['basel']}", LINK, E.PCT)
        else:
            E.celula(ws, f"{c}{F['bas']}", f"=$G{F['bas']}*({c}{F['pl']}/{c}{F['ct']})/($G{F['pl']}/$G{F['ct']})",
                     FORMULA, E.PCT)
            E.celula(ws, f"{c}{F['alav_chk']}",
                     f'=IF({c}{F["alav"]}<=\'Build Up\'!{c}{RB["alav"]},"Ok","Error")', CHECK, None, True)
            E.celula(ws, f"{c}{F['bas_chk']}",
                     f'=IF({c}{F["bas"]}>=\'Build Up\'!{c}{RB["basmin"]},"Ok","Error")', CHECK, None, True)
    E.nota(ws, F["bas"], NOTA, "Aproximação: Basileia de 2025 × (PL/carteira) relativo a 2025. Se a carteira cresce mais "
           "que o PL, o índice cai — é o sinal de que o crescimento exigiria capital novo ou payout menor.")
    E.checks_condicionais(ws, f"H{F['alav_chk']}:Q{F['bas_chk']}")
    r = F["bas_chk"] + 3

    E.secao(ws, r, "Retornos e dados por unit", 19)
    r += 2
    F["roae"], F["roe"], F["roae_rep"] = r, r + 1, r + 2
    E.rotulo(ws, r, "ROAE ajustado (lucro ajustado / PL médio)", negrito=True)
    E.rotulo(ws, r + 1, "ROE contábil (lucro / PL médio)")
    E.rotulo(ws, r + 2, "ROAE ajustado reportado pelo banco", italico=True)
    F["units"], F["lpa"], F["vpa"], F["dpa"] = r + 4, r + 5, r + 6, r + 7
    E.rotulo(ws, r + 4, "Units (milhões)")
    E.rotulo(ws, r + 5, "Lucro ajustado por unit (R$)")
    E.rotulo(ws, r + 6, "Valor patrimonial por unit (R$)")
    E.rotulo(ws, r + 7, "Dividendos + JCP por unit (R$)")
    for a in ANOS:
        c, ant = L(COL[a]), L(COL[a] - 1)
        if a > 2021:
            E.celula(ws, f"{c}{F['roae']}", f"={c}{F['llaj']}/AVERAGE({ant}{F['pl']},{c}{F['pl']})", FORMULA,
                     E.PCT, True)
            E.celula(ws, f"{c}{F['roe']}", f"={c}{F['ll']}/AVERAGE({ant}{F['pl']},{c}{F['pl']})", FORMULA, E.PCT)
        if a in ANOS_H:
            E.celula(ws, f"{c}{F['roae_rep']}", f"='Histórico'!{c}{RH['roae']}", LINK, E.PCT)
        E.celula(ws, f"{c}{F['units']}", f"='Build Up'!{c}{RB['units']}", LINK, E.NUM1)
        E.celula(ws, f"{c}{F['lpa']}", f"={c}{F['llaj']}/{c}{F['units']}", FORMULA, E.NUM2)
        E.celula(ws, f"{c}{F['vpa']}", f"={c}{F['pl']}/{c}{F['units']}", FORMULA, E.NUM2)
        if a in ANOS_P:
            E.celula(ws, f"{c}{F['dpa']}", f"=-{c}{F['pl_div']}/{c}{F['units']}", FORMULA, E.NUM2)
    E.nota(ws, F["roae"], NOTA, "Pequena diferença para o reportado: o banco usa PL médio trimestral")
    RF = F

    # placeholders cruzados
    for row in bu.iter_rows():
        for c in row:
            if isinstance(c.value, str) and "{PLINI}" in c.value:
                c.value = c.value.replace("{PLINI}", str(RF["pl_ini"]))
            if isinstance(c.value, str) and "{REC}" in c.value:
                c.value = c.value.replace("{REC}", str(RF["rec"]))

    # =========================================================================== Valuation
    ws = val
    E.preparar(ws, E.CORES_ABA["valuation"], {**larg, "B": 50, "C": 12}, "C4")
    E.cabecalho(ws, 3, "em R$ milhões", ANOS, n_hist=5, col_nota=NOTA)
    V: dict[str, int] = {}
    r = 5
    E.secao(ws, r, "Custo de capital (Ke)", 19)
    r += 2
    ke_linhas = [
        ("ntnb", "NTN-B 2035 (juro real)", m["ntnb"], INPUT, E.PCT,
         f"🟢 Tesouro Direto, taxa de compra de {m['data_ntnb']:%d/%m/%Y}"),
        ("ipca", "Inflação de longo prazo (IPCA Focus 2030)", m["ipca"][max(m["ipca"])], INPUT, E.PCT,
         f"🟢 Focus de {m['data_focus']:%d/%m/%Y}"),
        ("rf", "Taxa livre de risco nominal", None, FORMULA, E.PCT, "(1 + NTN-B) × (1 + IPCA) − 1"),
        ("beta_m", "Beta medido (2 anos, semanal, vs Ibovespa)", round(m["beta"], 2), INPUT, E.NUM2,
         f"Calculado com {m['n_semanas']} semanas de cotações da B3"),
        ("beta", "Beta usado (ajustado: 2/3 medido + 1/3 × 1)", None, PREMISSA, E.NUM2,
         "🔴 Ajuste de Blume puxa o beta para 1 (betas extremos tendem a voltar à média)"),
        ("erp", "Prêmio de risco de ações (sobre a NTN-B)", 0.03, PREMISSA, E.PCT,
         "🔴 Como a NTN-B já embute o risco-Brasil, usa-se prêmio menor que os 5–6% de mercados desenvolvidos; "
         "faixa usual 3–5%"),
        ("ke", "Ke = Rf + Beta × Prêmio", None, SOMA, E.PCT, "Custo do capital próprio, nominal em R$"),
    ]
    for key, nome, v, tipo, fmt, fonte in ke_linhas:
        V[key] = r
        E.rotulo(ws, r, nome, negrito=key == "ke")
        if v is not None:
            E.celula(ws, f"C{r}", v, tipo, fmt)
        E.nota(ws, r, NOTA, fonte)
        r += 1
    E.celula(ws, f"C{V['rf']}", f"=(1+C{V['ntnb']})*(1+C{V['ipca']})-1", FORMULA, E.PCT)
    E.celula(ws, f"C{V['beta']}", f"=2/3*C{V['beta_m']}+1/3", PREMISSA, E.NUM2)
    E.celula(ws, f"C{V['ke']}", f"=C{V['rf']}+C{V['beta']}*C{V['erp']}", SOMA, E.PCT)
    r += 1
    V["pib"] = r
    E.rotulo(ws, r, "Crescimento real de longo prazo (PIB)")
    E.celula(ws, f"C{r}", 0.02, PREMISSA, E.PCT)
    E.nota(ws, r, NOTA, "🟡 Focus PIB 2029–2030 = 2,0%")
    V["g"] = r + 1
    E.rotulo(ws, r + 1, "g na perpetuidade (nominal)", negrito=True)
    E.celula(ws, f"C{r + 1}", f"=(1+C{V['ipca']})*(1+C{r})-1", SOMA, E.PCT)
    V["roet"] = r + 2
    E.rotulo(ws, r + 2, "ROE de longo prazo (cenário em uso)", negrito=True)
    for j, (cen, v) in enumerate([("Base Case", 0.20), ("Upside Case", 0.23), ("Downside Case", 0.17)]):
        E.rotulo(ws, r + 3 + j, cen, recuo=2)
        E.celula(ws, f"C{r + 3 + j}", v, PREMISSA, E.PCT)
    E.celula(ws, f"C{r + 2}", f"=INDEX(C{r + 3}:C{r + 5},MATCH('Build Up'!$D$2,B{r + 3}:B{r + 5},0))", SOMA, E.PCT)
    E.nota(ws, r + 2, NOTA, "🔴 ROE hoje ~27%. A longo prazo a concorrência tende a reduzir; 20% ainda é alto para "
           "padrões globais, mas o BTG sustenta >20% desde 2021. É a premissa que mais pesa no valor.")
    r += 7

    E.secao(ws, r, "Lucro residual (o que o banco ganha acima do custo do capital)", 19)
    r += 2
    V["pli"], V["ll"], V["enc"], V["lr"], V["per"], V["vp"] = r, r + 1, r + 2, r + 3, r + 5, r + 6
    E.rotulo(ws, r, "PL início do período")
    E.rotulo(ws, r + 1, "(+) Lucro líquido")
    E.rotulo(ws, r + 2, "(-) Custo do capital (Ke × PL inicial)")
    E.rotulo(ws, r + 3, "(=) Lucro residual", negrito=True)
    E.rotulo(ws, r + 5, "Período (anos a partir de 31/12/2026)")
    E.rotulo(ws, r + 6, "VP do lucro residual", negrito=True)
    for a in range(2027, 2036):
        c = L(COL[a])
        E.celula(ws, f"{c}{V['pli']}", f"=FSM!{c}{RF['pl_ini']}", LINK)
        E.celula(ws, f"{c}{V['ll']}", f"=FSM!{c}{RF['ll']}", LINK)
        E.celula(ws, f"{c}{V['enc']}", f"=-Ke*{c}{V['pli']}")
        E.celula(ws, f"{c}{V['lr']}", f"={c}{V['ll']}+{c}{V['enc']}", SOMA)
        E.celula(ws, f"{c}{V['per']}", a - 2026, FORMULA, "0")
        E.celula(ws, f"{c}{V['vp']}", f"={c}{V['lr']}/(1+Ke)^{c}{V['per']}", SOMA)
    E.nota(ws, V["lr"], NOTA, "Banco vale o patrimônio + o valor presente do lucro que excede o que o acionista exigiria")
    r += 9

    E.secao(ws, r, "Valor por unit", 19)
    r += 2
    lin = [
        ("pl26", "PL em 31/12/2026E", "=FSM!H{0}".format(RF["pl"]), LINK, E.NUM),
        ("svp", "(+) VP dos lucros residuais 2027–2035", f"=SUM(I{V['vp']}:Q{V['vp']})", FORMULA, E.NUM),
        ("tv", "(+) VP da perpetuidade", f"=FSM!Q{RF['pl']}*(C{V['roet']}-Ke)/(Ke-C{V['g']})/(1+Ke)^Q{V['per']}",
         FORMULA, E.NUM),
        ("eq", "(=) Valor do equity (R$ milhões)", None, SOMA, E.NUM),
        ("un", "Units (milhões)", f"=FSM!H{RF['units']}", LINK, E.NUM1),
        ("justo", "Preço justo por unit (31/12/2026)", None, SOMA, E.NUM2),
        ("alvo", "Preço-alvo 12 meses (dez/2027)", None, SOMA, E.NUM2),
        ("preco", f"Preço atual BPAC11 ({m['data_preco']:%d/%m/%Y})", m["preco"], INPUT, E.NUM2),
        ("up", "Upside até o preço-alvo", None, FORMULA, E.PCT),
    ]
    for key, nome, v, tipo, fmt in lin:
        V[key] = r
        E.rotulo(ws, r, nome, negrito=tipo == SOMA, borda=E.TB if tipo == SOMA else None)
        if v is not None:
            E.celula(ws, f"C{r}", v, tipo, fmt)
        r += 1
    E.celula(ws, f"C{V['eq']}", f"=SUM(C{V['pl26']}:C{V['tv']})", SOMA)
    E.celula(ws, f"C{V['justo']}", f"=C{V['eq']}/C{V['un']}", SOMA, E.NUM2)
    E.celula(ws, f"C{V['alvo']}", f"=C{V['justo']}*(1+Ke)-FSM!I{RF['dpa']}", SOMA, E.NUM2)
    E.celula(ws, f"C{V['up']}", "=T.Price/C.Price-1", FORMULA, E.PCT, True)
    E.nota(ws, V["tv"], NOTA, "Lucro residual de 2036 = PL 2035 × (ROE longo prazo − Ke), crescendo a g para sempre")
    E.nota(ws, V["alvo"], NOTA, "Valor justo corrigido por Ke por 1 ano, menos os dividendos/JCP pagos em 2027")
    E.nota(ws, V["preco"], NOTA, "🟢 B3, último fechamento disponível no armazém")
    r += 1
    E.secao(ws, r, "Checagens de coerência", 19)
    r += 2
    V["pvp_j"] = r
    for k, (nome, f, fmt) in enumerate([
        ("P/VP justificado na perpetuidade ((ROE − g) / (Ke − g))", f"=(C{V['roet']}-C{V['g']})/(Ke-C{V['g']})", E.MULT),
        ("P/VP implícito no preço justo", f"=C{V['eq']}/C{V['pl26']}", E.MULT),
        ("P/VP atual (preço / VPA de set/26)", f"=C.Price/('Histórico'!H{RH['pl']}/'Histórico'!H{RH['units']})", E.MULT),
        ("P/L 2026E ajustado (preço atual)", f"=C.Price/FSM!H{RF['lpa']}", E.MULT),
        ("P/L 2027E ajustado (preço atual)", f"=C.Price/FSM!I{RF['lpa']}", E.MULT),
        ("Dividend yield 2027E", f"=FSM!I{RF['dpa']}/C.Price", E.PCT),
        ("Ke implícito no preço atual (ROE longo prazo e g mantidos)", None, E.PCT),
        ("Check: Ke maior que g", f'=IF(Ke>C{V["g"]}+0.02,"Ok","Error")', None),
    ]):
        E.rotulo(ws, r + k, nome)
        if f:
            E.celula(ws, f"C{r + k}", f, CHECK if "Check" in nome else FORMULA, fmt, "Check" in nome)
    V["ke_impl"] = r + 6
    E.nota(ws, r + 6, NOTA, "Calculado na geração do modelo (ver aba O que revisar)")
    E.checks_condicionais(ws, f"C{r + 7}:C{r + 7}")
    r += 10

    E.secao(ws, r, "Sensibilidade — preço justo por unit (R$): Ke × g", 19)
    r += 1
    V["sens"] = r
    dke = [-0.02, -0.01, 0, 0.01, 0.02]
    dg = [-0.01, -0.005, 0, 0.005, 0.01]
    E.rotulo(ws, r, "Ke ↓  /  g →", italico=True)
    for j, d in enumerate(dg):
        E.celula(ws, f"{L(4 + j)}{r}", f"=$C${V['g']}+({d})", FORMULA, E.PCT, True)
    for i, d in enumerate(dke):
        rr = r + 1 + i
        E.celula(ws, f"C{rr}", f"=Ke+({d})", FORMULA, E.PCT, True)
        for j in range(len(dg)):
            col = L(4 + j)
            k_, g_ = f"$C{rr}", f"{col}${r}"
            f = (f"=($C${V['pl26']}+SUMPRODUCT(($I${V['ll']}:$Q${V['ll']}-{k_}*$I${V['pli']}:$Q${V['pli']})"
                 f"/(1+{k_})^$I${V['per']}:$Q${V['per']})+FSM!$Q${RF['pl']}*($C${V['roet']}-{k_})/({k_}-{g_})"
                 f"/(1+{k_})^$Q${V['per']})/$C${V['un']}")
            E.celula(ws, f"{col}{rr}", f, FORMULA, E.NUM2)
    E.nota(ws, r, NOTA, "Cada célula recalcula o valor inteiro com outro Ke e outro g (fórmula viva)")
    r += 8
    E.secao(ws, r, "Sensibilidade — preço justo por unit (R$): Ke × ROE de longo prazo", 19)
    r += 1
    droe = [-0.04, -0.02, 0, 0.02, 0.04]
    E.rotulo(ws, r, "Ke ↓  /  ROE LP →", italico=True)
    for j, d in enumerate(droe):
        E.celula(ws, f"{L(4 + j)}{r}", f"=$C${V['roet']}+({d})", FORMULA, E.PCT, True)
    for i, d in enumerate(dke):
        rr = r + 1 + i
        E.celula(ws, f"C{rr}", f"=Ke+({d})", FORMULA, E.PCT, True)
        for j in range(len(droe)):
            col = L(4 + j)
            k_, roe_ = f"$C{rr}", f"{col}${r}"
            f = (f"=($C${V['pl26']}+SUMPRODUCT(($I${V['ll']}:$Q${V['ll']}-{k_}*$I${V['pli']}:$Q${V['pli']})"
                 f"/(1+{k_})^$I${V['per']}:$Q${V['per']})+FSM!$Q${RF['pl']}*({roe_}-{k_})/({k_}-$C${V['g']})"
                 f"/(1+{k_})^$Q${V['per']})/$C${V['un']}")
            E.celula(ws, f"{col}{rr}", f, FORMULA, E.NUM2)
    for nome, ref in [("Ke", f"'Valuation'!$C${V['ke']}"), ("T.Price", f"'Valuation'!$C${V['alvo']}"),
                      ("C.Price", f"'Valuation'!$C${V['preco']}"), ("Fair.Price", f"'Valuation'!$C${V['justo']}")]:
        wb.defined_names[nome] = DefinedName(nome, attr_text=ref)
    RV = V

    # =========================================================================== Organization
    ws = org
    E.preparar(ws, E.CORES_ABA["organizacao"], {"A": 3, "B": 30, "C": 12, "D": 60})
    ws["B2"] = "Legenda de células"
    ws["B2"].font = E.fonte(b=True, nome=E.TITULO, sz=13)
    for k, (nome, tipo, expl) in enumerate([
        ("Fórmula / padrão", FORMULA, "Conta feita a partir de outras células"),
        ("SOMA / total", SOMA, "Totais e subtotais (=)"),
        ("Input manual", INPUT, "Número histórico digitado — a fonte está na coluna 'Fonte / nota'"),
        ("Premissa de projeção", PREMISSA, "Escolha do modelo: é aqui que você corrige"),
        ("Check do modelo", CHECK, "Deve mostrar Ok; Error = algo não fecha"),
        ("Vem de outra aba", LINK, "Link para outra aba (não editar aqui)"),
    ]):
        rr = 4 + k
        ws.cell(rr, 2, nome).font = E.fonte(
            {INPUT: E.AZUL, PREMISSA: E.AZUL, CHECK: E.VERMELHO, LINK: E.VERDE}.get(tipo, E.PRETO), b=tipo == SOMA)
        E.celula(ws, f"C{rr}", 1000 if tipo != CHECK else "Ok", tipo, E.NUM if tipo != CHECK else None)
        E.nota(ws, rr, 4, expl)
    ws["B12"] = "Confiança das premissas (coluna Fonte / nota):  🟢 guidance, contrato ou dado oficial  ·  " \
                "🟡 tendência histórica  ·  🔴 julgamento do modelo"
    ws["B12"].font = E.fonte()

    # =========================================================================== Information
    ws = info
    E.preparar(ws, E.CORES_ABA["organizacao"], {"A": 3, "B": 120})
    r = 2
    r = E.texto(ws, r, "BTG Pactual (BPAC11) — informações e perguntas em aberto", True, sz=13)
    r += 1
    for s in [
        "• Maior banco de investimento da América Latina; receita diversificada em 7 linhas (IB, crédito corporativo, "
        "trading, gestão de recursos, wealth, consumo/PAN e retorno sobre o capital próprio).",
        "• 3T26: receita R$10,8 bi, lucro ajustado R$5,3 bi, ROAE 26,4%, Basileia 16,3%, AuM+WuM R$2,8 tri, carteira de "
        "crédito R$386 bi (Corporate 302 + Consumer 84). " + cita("3T26", r"Resumo financeiro e principais"),
        "• 2025: aquisição dos minoritários do Banco PAN (consolidado a partir do 4T25) e Too Seguros (51%).",
        "• 2026: aquisição do HSBC Uruguai concluída; licença bancária no Peru.",
        "• Units: 1 BPAC11 = 1 ação ON + 2 ações PNA. Controle dos sócios (partnership).",
        "• Unidade monetária do modelo: R$ milhões (carteiras em R$ bilhões).",
        "",
        "Perguntas em aberto (o que eu não consegui resolver só com documentos públicos):",
        "1. Cronograma de amortização do ágio (PAN, HSBC Uruguai etc.) — afeta só o lucro contábil.",
        "2. Payout futuro: o banco não tem política fixa; dividendos/JCP variam com crescimento e capital.",
        "3. RWA (ativos ponderados por risco) não é divulgado com detalhe no release — a Basileia projetada é aproximada.",
        "4. Consenso de mercado (lucro e preço-alvo) não está em fonte gratuita; compare com relatórios de corretoras "
        "se tiver acesso.",
        "5. Teleconferência do 3T26 não está na base (só releases da CVM); anexe a transcrição se quiser que eu use.",
    ]:
        r = E.texto(ws, r, s)

    # =========================================================================== Como ler
    ws = como
    E.preparar(ws, E.CORES_ABA["texto"], {"A": 3, "B": 125})
    r = 2
    r = E.texto(ws, r, "Como ler este modelo — BTG Pactual (BPAC11)", True, sz=14)
    r = E.texto(ws, r, f"Gerado em {hoje:%d/%m/%Y} pelo Comitê Vellus. Dados até o 3T26.", cor="595959")
    r += 1
    blocos = [
        ("1. Por que banco não se avalia por fluxo de caixa", [
            "Em uma empresa comum, dívida é financiamento e o valuation desconta o caixa livre. Em banco, a 'dívida' "
            "(depósitos, captações) é a matéria-prima do negócio — não faz sentido separá-la. Por isso avaliamos o "
            "banco pelo que importa ao acionista: o patrimônio líquido (PL) e o retorno que ele gera (ROE).",
            "Regra de bolso: se o banco rende ROE igual ao custo de capital (Ke), ele vale o próprio PL (P/VP = 1). "
            "Se rende mais, vale mais que o PL. O BTG negocia acima de 2,5x o PL porque rende ~27% com Ke ~16%."]),
        ("2. Método: lucro residual", [
            "Valor = PL de hoje + valor presente de todo lucro ACIMA do custo de capital ('lucro residual').",
            "Lucro residual do ano = Lucro líquido − Ke × PL do início do ano. Ex.: PL 100, lucro 25, Ke 16% → "
            "lucro residual = 25 − 16 = 9. Esse 9 é a 'criação de valor' do ano.",
            "Depois de 2035 (perpetuidade), assumimos um ROE de longo prazo (premissa) e crescimento g = inflação + PIB."]),
        ("3. De onde vem a receita (aba Build Up)", [
            "Cada linha de negócio tem um 'motor' diferente:",
            "• Corporate Lending e Consumer Finance: carteira de crédito × margem. A carteira cresce (premissa), a margem "
            "é a receita por real emprestado.",
            "• Wealth, Asset Management e Investment Banking: crescimento anual (premissa). IB é o mais cíclico.",
            "• Sales & Trading: % do PL (o banco usa o próprio capital para operar).",
            "• Interest & Others: o CDI que o capital próprio rende (PL × CDI × fator) — por isso Selic alta ajuda o BTG.",
            "• 2026E = 9 meses realizados + estimativa do 4º trimestre (bloco no topo da Build Up)."]),
        ("4. Despesas e lucro (aba FSM)", [
            "Bônus e salários são % da receita (o BTG mantém o 'índice de remuneração' perto de 20%). Despesas "
            "administrativas e tributárias também como % da receita. IR efetivo ~20% (bancos pagam 45% nominal, mas o "
            "JCP e lucros no exterior reduzem).",
            "Lucro ajustado = lucro + amortização de ágio após impostos (mesmo critério do banco)."]),
        ("5. Capital: o freio do crescimento", [
            "Banco só pode emprestar um múltiplo do seu capital (Basileia). Se a carteira cresce mais rápido que o PL, o "
            "índice de Basileia cai. A FSM mostra carteira/PL e uma Basileia estimada, com checks: se ficarem 'Error', "
            "o crescimento projetado exigiria reter mais lucro (payout menor) ou captar capital."]),
        ("6. Cenários", [
            "Na aba Build Up, célula D2: Base / Upside / Downside. Mudam o crescimento das carteiras, de Wealth, de IB "
            "e o ROE de longo prazo. Todo o resto recalcula."]),
        ("7. Como corrigir", [
            "Só mexa em células azuis com fundo amarelo (premissas). Ao lado de cada uma, a coluna 'Fonte / nota' diz "
            "de onde veio e a confiança (🟢 🟡 🔴). Comece pela aba 'O que revisar': ela lista as premissas que mais "
            "mudam o preço. Para revisar com o Claude: 'muda o crescimento da carteira corporate de 2027 para 15%'."]),
        ("8. Glossário", [
            "ROAE: lucro / PL médio. Ke: retorno mínimo que o acionista exige. P/VP: preço / valor patrimonial. "
            "Basileia: capital / ativos ponderados por risco (mínimo regulatório ~10,5%). AuM/WuM: recursos de clientes "
            "sob gestão/assessoria. JCP: juros sobre capital próprio (dividendo dedutível do IR). NNM: captação líquida."]),
    ]
    for tit, pars in blocos:
        r += 1
        r = E.texto(ws, r, tit, True)
        for p in pars:
            ws.row_dimensions[r].height = 15 * max(1, len(p) // 115 + 1)
            r = E.texto(ws, r, p)

    if analise:
        E.celula(val, f"C{RV['ke_impl']}", round(analise["ke_impl"], 4), INPUT, E.PCT)
        o_que_revisar(revisar, analise, RV, hoje)
    else:
        E.preparar(revisar, E.CORES_ABA["texto"], {"A": 3, "B": 60})
    refs = {"V": RV, "F": RF, "B": RB, "H": RH}
    caminho = saida or PASTA / f"BPAC11_modelo_{hoje:%Y-%m-%d}.xlsx"
    wb.save(caminho)
    return caminho, refs


# ----------------------------------------------------------------------------------------------- análise
def premissas_testadas(R: dict) -> list[tuple[str, list[tuple[str, str]], float, str, str, str]]:
    B, V = R["B"], R["V"]
    anos = [L(COL[a]) for a in range(2027, 2036)]
    bu = "Build Up"
    return [
        ("Prêmio de risco (Ke)", [("Valuation", f"C{V['erp']}")], 0.01, "±1 p.p.", "🔴", "Valuation · Custo de capital"),
        ("ROE de longo prazo (perpetuidade)", [("Valuation", f"C{V['roet'] + 1}")], 0.02, "±2 p.p.", "🔴",
         "Valuation · ROE de longo prazo (Base)"),
        ("Crescimento da carteira Corporate", [(bu, f"{c}{B['cen_cc'] + 1}") for c in anos], 0.02, "±2 p.p./ano", "🟡",
         "Build Up · Corporate Lending (Base)"),
        ("Margem do Corporate Lending", [(bu, f"{c}{B['cc_m']}") for c in anos], 0.002, "±0,2 p.p.", "🟡",
         "Build Up · Receita / carteira média"),
        ("Crescimento da carteira Consumer", [(bu, f"{c}{B['cen_cf'] + 1}") for c in anos], 0.02, "±2 p.p./ano", "🟡",
         "Build Up · Consumer Finance (Base)"),
        ("Crescimento de Wealth Management", [(bu, f"{c}{B['wm_rec_g'] + 1}") for c in anos], 0.02, "±2 p.p./ano",
         "🟡", "Build Up · Wealth (Base)"),
        ("Crescimento de Investment Banking", [(bu, f"{c}{B['ib_rec_g'] + 1}") for c in anos], 0.05, "±5 p.p./ano",
         "🔴", "Build Up · Investment Banking (Base)"),
        ("Sales & Trading / PL", [(bu, f"{c}{B['st_pct']}") for c in anos], 0.01, "±1 p.p.", "🟡",
         "Build Up · Sales & Trading"),
        ("Despesas administrativas / receita", [(bu, f"{c}{B['admin']}") for c in anos], 0.01, "±1 p.p.", "🟡",
         "Build Up · Despesas"),
        ("Alíquota de IR", [(bu, f"{c}{B['aliq']}") for c in anos], 0.02, "±2 p.p.", "🟡", "Build Up · Alíquota"),
        ("Payout", [(bu, f"{c}{B['payout']}") for c in anos], 0.10, "±10 p.p.", "🟡", "Build Up · Payout"),
        ("CDI médio", [(bu, f"{c}{B['cdi']}") for c in anos], 0.01, "±1 p.p.", "🟢", "Build Up · CDI (Focus)"),
        ("Crescimento real de longo prazo (g)", [("Valuation", f"C{V['pib']}")], 0.005, "±0,5 p.p.", "🟡",
         "Valuation · PIB longo prazo"),
    ]


def analisar(caminho: Path, R: dict) -> dict:
    from vellus.modelagem.recalculo import definir, erros, perturbar, recalcular

    V, F = R["V"], R["F"]

    def alvo(wb):
        return float(wb["Valuation"][f"C{V['alvo']}"].value)

    base_wb = recalcular(caminho)
    errs = erros(base_wb)
    v = base_wb["Valuation"]
    base = alvo(base_wb)
    # Ke implícito no preço (mesma fórmula do preço justo)
    cols = [L(COL[a]) for a in range(2027, 2036)]
    ll = [float(v[f"{c}{V['ll']}"].value) for c in cols]
    pli = [float(v[f"{c}{V['pli']}"].value) for c in cols]
    pl26, un = float(v[f"C{V['pl26']}"].value), float(v[f"C{V['un']}"].value)
    pl35 = float(base_wb["FSM"][f"Q{F['pl']}"].value)
    roe, g, preco = float(v[f"C{V['roet']}"].value), float(v[f"C{V['g']}"].value), float(v[f"C{V['preco']}"].value)

    def justo(k):
        s = sum((a - k * b) / (1 + k) ** (i + 1) for i, (a, b) in enumerate(zip(ll, pli, strict=True)))
        return (pl26 + s + pl35 * (roe - k) / (k - g) / (1 + k) ** 9) / un

    lo, hi = g + 0.005, 0.40
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if justo(mid) > preco else (lo, mid)
    testes = []
    for nome, cel, d, rot, conf, onde in premissas_testadas(R):
        mais = perturbar(caminho, cel, d, alvo)
        menos = perturbar(caminho, cel, -d, alvo)
        testes.append({"nome": nome, "delta": rot, "mais": mais, "menos": menos, "impacto": abs(mais - menos) / 2,
                       "conf": conf, "onde": onde})
    testes.sort(key=lambda t: -t["impacto"])
    cen = {"Base Case": base}
    for c in ("Upside Case", "Downside Case"):
        cen[c] = definir(caminho, "Build Up", "D2", c, alvo)
    return {"base": base, "preco": preco, "ke_impl": (lo + hi) / 2, "testes": testes, "cenarios": cen,
            "erros": errs, "justo": float(v[f"C{V['justo']}"].value), "ke": float(v[f"C{V['ke']}"].value)}


def o_que_revisar(ws, a: dict, V: dict, hoje) -> None:
    E.preparar(ws, E.CORES_ABA["texto"], {"A": 3, "B": 44, "C": 16, "D": 15, "E": 15, "F": 15, "G": 12, "H": 11,
                                          "I": 40})
    r = 2
    r = E.texto(ws, r, "O que revisar — comece por aqui", True, sz=14)
    r = E.texto(ws, r, "Valores ao vivo (mudam quando você mexe nas premissas):", cor="595959")
    for nome, f, fmt in [("Preço justo por unit (R$)", "=Fair.Price", E.NUM2), ("Preço-alvo 12 meses (R$)", "=T.Price", E.NUM2),
                         ("Preço atual (R$)", "=C.Price", E.NUM2), ("Upside", "=T.Price/C.Price-1", E.PCT),
                         ("Ke usado", "=Ke", E.PCT)]:
        E.rotulo(ws, r, nome)
        E.celula(ws, f"C{r}", f, LINK, fmt, True)
        r += 1
    E.rotulo(ws, r, "Ke implícito no preço de mercado")
    E.celula(ws, f"C{r}", a["ke_impl"], INPUT, E.PCT, True)
    E.nota(ws, r, 4, "Ke que faria o preço justo = preço atual (com as demais premissas)")
    r += 2
    r = E.texto(ws, r, f"Cenários (calculado em {hoje:%d/%m/%Y}; para atualizar, troque o SWITCH na Build Up ou peça ao Claude)",
                True)
    for j, t in enumerate(["Cenário", "Preço-alvo", "Upside"]):
        c = ws.cell(r, 2 + j, t)
        c.font = E.fonte(E.BRANCO, b=True)
        c.fill = E.PatternFill("solid", fgColor=E.VERDE_ESCURO)
    r += 1
    for nome, p in a["cenarios"].items():
        E.rotulo(ws, r, nome)
        E.celula(ws, f"C{r}", p, INPUT, E.NUM2)
        E.celula(ws, f"D{r}", p / a["preco"] - 1, INPUT, E.PCT)
        r += 1
    r += 1
    r = E.texto(ws, r, "Premissas por impacto no preço-alvo (as primeiras explicam quase todo o valor)", True)
    cab = ["Premissa", "Mudança testada", "Alvo se piora", "Alvo se melhora", "Impacto (R$)", "Confiança", "", "Onde mudar"]
    for j, t in enumerate(cab):
        c = ws.cell(r, 2 + j, t)
        c.font = E.fonte(E.BRANCO, b=True)
        c.fill = E.PatternFill("solid", fgColor=E.VERDE_ESCURO)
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
    r += 1
    E.texto(ws, r, "Impacto = metade da diferença entre os dois testes (R$ por unit no preço-alvo). "
            "🟢 dado oficial · 🟡 tendência · 🔴 julgamento: revise primeiro as 🔴 do topo da lista.", cor="595959")


if __name__ == "__main__":
    import tempfile

    rascunho, refs = gerar(Path(tempfile.mkdtemp()) / "base.xlsx")
    res = analisar(rascunho, refs)
    final, _ = gerar(analise=res)
    import json

    (PASTA / "analise.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    print(final, "erros:", res["erros"])
    print({k: res[k] for k in ("base", "justo", "preco", "ke", "ke_impl", "cenarios")})
    for t in res["testes"]:
        print(f"{t['nome']:40} {t['impacto']:6.2f} ({t['menos']:.2f} / {t['mais']:.2f})")
