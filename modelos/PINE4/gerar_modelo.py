# ruff: noqa: E501, B007
"""Gera o modelo do Banco Pine (PINE4) no padrão docs/modelagem/PADRAO_MODELO.md.

Uso: uv run python modelos/PINE4/gerar_modelo.py

Regras do usuário aplicadas (seção 0 do padrão):
- toda linha projetada mostra o histórico (2022–2025) e as variações;
- nenhuma premissa é média histórica: cada linha tem um motor econômico (carteira = mercado do BCB × participação;
  margem = spread por produto; perdas por produto; pessoal = colaboradores × custo por pessoa;
  dividendos = capital acima da meta de Nível I);
- aba Summary no formato do modelo da Ascenty, com indicadores do setor;
- cenários só onde o teste mostra impacto > ~5% no preço-alvo.
"""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

import openpyxl
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, PatternFill, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from vellus.armazenamento.armazem import Armazem
from vellus.modelagem import estilo as E
from vellus.modelagem.estilo import CHECK, FORMULA, INPUT, LINK, PCT_LINHA, PREMISSA, SOMA

PASTA = Path(__file__).parent
DOCS = PASTA / "docs"
TICKER = "PINE4"
ANOS_H = [2022, 2023, 2024, 2025]
ANOS_P = list(range(2026, 2036))
ANOS = ANOS_H + ANOS_P
COL = {a: 3 + i for i, a in enumerate(ANOS)}  # C=2022 ... P=2035
CH = [L(COL[a]) for a in ANOS_H]
C22, C24, C26, C27, CULT = (L(COL[a]) for a in (2022, 2024, 2026, 2027, 2035))
NOTA = COL[2035] + 3
CANDIDATOS = ["mpriv", "share", "spread", "perda"]  # premissas-chave testadas para cenário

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


def cita(tri: str, padrao: str = "") -> str:
    p = pagina(REL[tri], padrao) if padrao and (DOCS / REL[tri]).exists() else None
    d = REL[tri][:10]
    return f"Relatório gerencial {tri} ({d[8:]}/{d[5:7]}/{d[:4]}){f', p. {p}' if p else ''}"


# ----------------------------------------------------------------------------------------------- dados (R$ mi)
DRE = [  # (chave, nome, [2022..2025], 9M26, 3T26)
    ("mfb", "Margem financeira bruta", [228.3, 490.6, 598.6, 1285.6], 2070.7, 874.5),
    ("cdc", "(-) Custo de crédito", [15.5, 8.9, -115.1, -427.9], -870.5, -401.0),
    ("serv", "Receitas de prestação de serviços", [51.2, 53.1, 82.0, 120.3], 91.6, 28.1),
    ("pes", "(-) Despesas de pessoal", [-100.8, -111.9, -136.9, -154.7], -150.6, None),
    ("adm", "(-) Despesas administrativas", [-83.9, -101.3, -95.5, -139.9], -144.3, None),
    ("trib", "(-) Despesas tributárias", [-17.4, -49.9, -30.0, -56.5], -103.7, -50.7),
    ("outr", "Outras receitas/despesas (inclui equivalência)", [0.9, 12.7, 42.1, 85.3], -50.8, -22.7),
    ("ir", "(-) IR e contribuição social", [-28.2, -75.1, -43.9, -142.1], -220.0, -79.8),
    ("plr", "(-) Participações nos lucros (PLR)", [-24.6, -46.1, -44.4, -126.5], -121.5, -59.7),
]
DESP_3T26 = -103.5  # pessoal + administrativas no 3T26 (o relatório não abre o trimestre)
LL_REC = [40.9, 180.9, 258.2, 379.6]
SEG = {  # carteira expandida por segmento (fim do ano; set/26)
    "atac": ([5222.9, 4801.9, 5980.6, 7138.7], 6792.0),
    "pub": ([1279.3, 4798.6, 8307.5, 6490.9], 9476.0),
    "priv": ([0.0, 0.0, 0.0, 4079.1], 8325.0),
}
PL = [869.0, 1028.9, 1227.2, 1408.0]
PL_3T26 = round(7.35 * 253.888724, 1)
RWA = [None, None, 11742.4, 15006.0]
N1 = [None, None, 1240.0, 1647.0]
BASILEIA = [0.114, 0.138, 0.145, 0.150]
OVER90 = [0.005, 0.003, 0.008, 0.019]
COLAB = [358, 378, 429, 573]
VALOR_MERCADO = [305.8, 1003.9, 1206.4, 3126.0]
ACOES = 253.888724
MERC_PRIV = ([41.911, 40.903, 40.173, 76.683], 129.766)  # BCB SGS 20576 (R$ bi; dez e out/26)
MERC_PUB = ([224.882 + 321.038, 240.011 + 345.094, 271.689 + 365.964, 278.753 + 379.919], 281.827 + 392.396)
IPCA_H = [0.0579, 0.0462, 0.0483, 0.0426]  # SGS 13522
CDI_H = [0.1245, 0.1321, 0.1083, 0.1433]  # SGS 4389 (média do ano)
PIB_H = [0.030, 0.032, 0.034, 0.023]


def mercado() -> dict:
    a = Armazem()
    preco = a.sql(f"select data, fechamento from cotacoes where ticker='{TICKER}' order by data desc limit 1")
    nt = a.sql("select data, taxa_compra from ntnb where vencimento='2035-05-15' and titulo='Tesouro IPCA+' "
               "order by data desc limit 1")
    fo = a.sql("select indicador, ano_referencia, mediana, data_divulgacao from focus where "
               "data_divulgacao=(select max(data_divulgacao) from focus)")
    serie = {k: {int(r.ano_referencia): r.mediana / 100 for r in fo[fo.indicador == n].itertuples()}
             for k, n in (("selic", "Selic"), ("ipca", "IPCA"), ("pib", "PIB Total"))}
    p = a.sql(f"select data, fechamento from cotacoes where ticker='{TICKER}' and data >= current_date - 760")
    i = a.sql("select data, fechamento from indices where indice='IBOV' and data >= current_date - 760")
    x = pd.concat([p.set_index("data")["fechamento"], i.set_index("data")["fechamento"]], axis=1,
                  keys=["b", "i"], sort=True).dropna()
    x.index = pd.to_datetime(x.index)
    w = x.resample("W-FRI").last().pct_change().dropna()
    return {"preco": float(preco.fechamento.iloc[0]), "data_preco": pd.Timestamp(preco.data.iloc[0]),
            "ntnb": float(nt.taxa_compra.iloc[0]), "data_ntnb": pd.Timestamp(nt.data.iloc[0]),
            "data_focus": pd.Timestamp(fo.data_divulgacao.iloc[0]), **serie,
            "beta": float(w.cov().iloc[0, 1] / w["i"].var()), "n_semanas": len(w)}


def focus(serie: dict, ano: int) -> float:
    return serie.get(ano, serie[max(serie)])


def cols(de: int, ate: int = 2035):
    for a in range(de, ate + 1):
        yield a, L(COL[a]), L(COL[a] - 1)


def gerar(saida: Path | None = None, analise: dict | None = None, cenarios: set | None = None) -> tuple[Path, dict]:
    cen_on = set(CANDIDATOS) if cenarios is None else cenarios
    E.usar_cores("6D1A36", "B04A68", "8C2846")  # bordô do Banco Pine
    m = mercado()
    hoje = pd.Timestamp.today().normalize()
    wb = Workbook()
    wb.remove(wb.active)
    summ, como, revisar, org, info = (wb.create_sheet(n) for n in ("Summary", "Como ler", "O que revisar", "Organization", "Information"))
    bu, val, fsm, hist = (wb.create_sheet(n) for n in ("Build Up", "Valuation", "FSM", "Histórico"))
    larg = {"A": 3.7, "B": 54, **{L(c): 10.5 for c in range(3, NOTA - 1)}, L(NOTA - 1): 2, L(NOTA): 100}

    # =========================================================================== Histórico
    ws = hist
    E.preparar(ws, E.CORES_ABA["demonstracoes"], larg, "C4")
    E.cabecalho(ws, 3, "em R$ milhões", [*ANOS_H, "9M26", "3T26"], n_hist=6, col_nota=NOTA)
    H9, H3 = L(COL[2026]), L(COL[2027])
    HC = [*CH, H9, H3]
    H: dict[str, int] = {}
    r = 5
    E.secao(ws, r, "DRE gerencial (relatórios de análise gerencial)", NOTA)
    r += 2
    for key, nome, hv, n9, n3 in DRE:
        H[key] = r
        E.rotulo(ws, r, nome, recuo=1)
        for c, v in zip(HC, [*hv, n9, n3], strict=True):
            if v is not None:
                E.celula(ws, f"{c}{r}", v, INPUT)
        r += 1
        if key == "cdc":
            H["mfl"] = r
            E.rotulo(ws, r, "(=) Margem financeira líquida", negrito=True)
            for c in HC:
                E.celula(ws, f"{c}{r}", f"={c}{H['mfb']}+{c}{H['cdc']}", SOMA)
            r += 1
        if key == "adm":
            H["desp"] = r
            E.rotulo(ws, r, "(=) Pessoal + administrativas", italico=True)
            for c in [*CH, H9]:
                E.celula(ws, f"{c}{r}", f"={c}{H['pes']}+{c}{H['adm']}")
            E.celula(ws, f"{H3}{r}", DESP_3T26, INPUT)
            r += 1
        if key == "outr":
            H["ro"] = r
            E.rotulo(ws, r, "(=) Resultado operacional", negrito=True)
            for c in HC:
                E.celula(ws, f"{c}{r}", f"={c}{H['mfl']}+{c}{H['serv']}+{c}{H['desp']}+{c}{H['trib']}+{c}{H['outr']}", SOMA)
            r += 1
    H["ll"] = r
    E.rotulo(ws, r, "(=) Lucro líquido", negrito=True)
    for c in HC:
        E.celula(ws, f"{c}{r}", f"={c}{H['ro']}+{c}{H['ir']}+{c}{H['plr']}", SOMA)
    r += 1
    H["llrec"] = r
    E.rotulo(ws, r, "Lucro líquido recorrente (reportado)", recuo=1)
    for c, v in zip(HC, [*LL_REC, 500.8, 185.2], strict=True):
        E.celula(ws, f"{c}{r}", v, INPUT)
    E.nota(ws, H["mfb"], NOTA, "2022: " + cita("4T22", r"Margem Financeira Bruta") + " · 2023–2024: " + cita("4T24", r"Margem Financeira")
           + " · 2025: " + cita("4T25", r"Margem Financeira Bruta") + " · 9M26/3T26: " + cita("3T26", r"DEMONSTRAÇÃO GERENCIAL"))
    E.nota(ws, H["pes"], NOTA, "Abertura pessoal × administrativas: tabelas de despesas dos relatórios 4T22, 4T24 e 4T25")
    E.nota(ws, H["desp"], NOTA, "3T26: o relatório só dá o total do trimestre (R$103,5 mi)")
    E.nota(ws, H["outr"], NOTA, "2025 inclui receita não recorrente do 4T25 (lucro recorrente 379,6)")
    E.nota(ws, H["ll"], NOTA, "2024 calculado = 257,0 vs 258,2 reportado (arredondamentos)")
    r += 3
    E.secao(ws, r, "Carteira, mercado, capital e indicadores (coluna 9M26 = posição em set/26)", NOTA)
    r += 2
    for key, nome, hv, v3, fmt, fonte in [
        ("atac", "Carteira: Atacado (grandes, médias e imobiliário)", *SEG["atac"], E.NUM, cita("4T24", r"^Grandes Empresas") + "; set/26: " + cita("3T26", r"Carteira de Atacado")),
        ("pub", "Carteira: Consignado INSS, público, FGTS e cartões", *SEG["pub"], E.NUM, "Até 2024 'Varejo colateralizado'; 2025: " + cita("4T25", r"^Consignado Público") + "; set/26: " + cita("3T26", r"CARTEIRA DE VAREJO")),
        ("priv", "Carteira: Consignado privado (Crédito do Trabalhador)", *SEG["priv"], E.NUM, "Produto lançado em 2025. " + cita("3T26", r"CARTEIRA DE VAREJO")),
        ("cart", "Carteira de crédito expandida (total)", None, None, E.NUM, ""),
        ("mpriv", "Mercado: consignado privado no Brasil (R$ bi)", *MERC_PRIV, E.NUM1, "🟢 Banco Central, SGS 20576 (saldo em dezembro; coluna 9M26 = out/26)"),
        ("mpub", "Mercado: consignado público + INSS no Brasil (R$ bi)", *MERC_PUB, E.NUM1, "🟢 Banco Central, SGS 20577 + 20578"),
        ("pl", "Patrimônio líquido", PL, PL_3T26, E.NUM, "Set/26 = VPA R$7,35 × 253,9 mi ações"),
        ("rwa", "Ativos ponderados pelo risco (RWA)", RWA, 20307.7, E.NUM, cita("3T26", r"Ativos ponderados pelo risco")),
        ("n1", "Patrimônio de referência Nível I", N1, 2047.8, E.NUM, "Inclui instrumentos perpétuos (AT1), por isso > PL"),
        ("bas", "Índice de Basileia", BASILEIA, 0.128, E.PCT, "Relatórios 4T e 3T26"),
        ("o90", "Inadimplência acima de 90 dias", OVER90, 0.037, E.PCT, "Relatórios 4T e 3T26"),
        ("colab", "Colaboradores (quantidade)", COLAB, 713, E.NUM, "Inclui estagiários, estatutários e terceiros; set/26 inclui a AmigoZ"),
        ("vm", "Valor de mercado (R$ mi)", VALOR_MERCADO, 3181.0, E.NUM, "Relatórios gerenciais"),
        ("ipca", "IPCA no ano", IPCA_H, None, E.PCT, "🟢 IBGE via BCB SGS 13522"),
        ("cdi", "CDI médio do ano", CDI_H, None, E.PCT, "🟢 BCB SGS 4389"),
    ]:
        H[key] = r
        E.rotulo(ws, r, nome, negrito=key == "cart")
        if key == "cart":
            for c in [*CH, H9]:
                E.celula(ws, f"{c}{r}", f"=SUM({c}{H['atac']}:{c}{H['priv']})", SOMA)
        else:
            for c, v in zip(CH, hv, strict=True):
                if v is not None:
                    E.celula(ws, f"{c}{r}", v, INPUT, fmt)
            if v3 is not None:
                E.celula(ws, f"{H9}{r}", v3, INPUT, fmt)
        E.nota(ws, r, NOTA, fonte)
        r += 1
    HH = H

    # =========================================================================== Build Up
    ws = bu
    E.preparar(ws, E.CORES_ABA["build"], larg, "C4")
    ws["C2"] = "SWITCH"
    ws["C2"].font = E.fonte(b=True)
    ws["D2"] = "Base Case"
    ws["D2"].font = E.fonte(E.AZUL, b=True)
    ws["D2"].fill = PatternFill("solid", fgColor=E.AMARELO)
    ws["D2"].border = E.TB
    dv = DataValidation(type="list", formula1='"Base Case,Upside Case,Downside Case"', allow_blank=False)
    ws.add_data_validation(dv)
    dv.add("D2")
    E.cabecalho(ws, 3, "em R$ milhões", ANOS, n_hist=4, col_nota=NOTA)
    B: dict[str, int] = {}
    K: dict[str, int] = {}
    hs = "'Histórico'!"
    s9 = L(COL[2026])  # coluna 9M26/set-26 no Histórico

    def h(key, c):
        return f"{hs}{c}{HH[key]}"

    def tipo_de(v, padrao):
        return padrao if not str(v).startswith("=") else (LINK if str(v).startswith("='Hist") or str(v).startswith("=FSM") else FORMULA)

    def linha(key, nome, *, hist=None, h26=None, proj=None, tipo_p=PREMISSA, tipo_26=PREMISSA, fmt=E.NUM, nota="",
              negrito=False, italico=False):
        """Linha com histórico hist(c, ant), 2026E h26(c, ant) e projeção proj(a, c, ant)."""
        nonlocal r
        B[key] = r
        E.rotulo(ws, r, nome, negrito=negrito, italico=italico, recuo=0 if (negrito or italico) else 1)
        for a in ANOS:
            c, ant = L(COL[a]), L(COL[a] - 1)
            if a in ANOS_H:
                v = hist(c, ant) if hist else None
                if v is not None:
                    E.celula(ws, f"{c}{r}", v, tipo_de(v, INPUT), fmt, negrito)
            elif a == 2026:
                v = h26(c, ant) if callable(h26) else h26
                if v is not None:
                    E.celula(ws, f"{c}{r}", v, tipo_de(v, tipo_26), fmt, negrito)
            elif proj is not None:
                v = proj(a, c, ant)
                E.celula(ws, f"{c}{r}", v, tipo_de(v, tipo_p), fmt, negrito)
        if nota:
            E.nota(ws, r, NOTA, nota)
        r += 1
        return B[key]

    def mesma(f):  # mesma fórmula no histórico, 2026E e projeção
        return {"hist": lambda c, ant: f(c, ant), "h26": lambda c, ant: f(c, ant), "proj": lambda a, c, ant: f(c, ant)}

    def cresc(key, base, de=2023):
        linha(key, "YoY Growth", italico=True, fmt=E.PCT,
              hist=lambda c, ant: f"=IF({ant}{B[base]}>0,{c}{B[base]}/{ant}{B[base]}-1,\"\")" if ANOS[COL_IDX[c]] >= de else None,
              h26=lambda c, ant: f"={c}{B[base]}/{ant}{B[base]}-1", proj=lambda a, c, ant: f"={c}{B[base]}/{ant}{B[base]}-1")

    def media(key, base, nome):
        linha(key, nome, italico=True, **{k: v for k, v in mesma(lambda c, ant: f"=AVERAGE({ant}{B[base]},{c}{B[base]})").items()})
        ws[f"{C22}{B[key]}"].value = None

    # ---- premissas-chave
    r = 5
    E.secao(ws, r, "Premissas-chave de longo prazo (o 'porquê' de cada uma na coluna Fonte / nota)", NOTA)
    r += 1
    c0 = ws.cell(r, 3, "Valor")
    c0.font = E.fonte(b=True)
    c0.border = E.BAIXO
    r += 1

    def chave(k, nome, base, up=None, down=None, fmt=E.PCT, nota=""):
        nonlocal r
        K[k] = r
        if k in CANDIDATOS and k in cen_on:
            E.rotulo(ws, r, nome + " (cenário em uso)", negrito=True)
            for j, (cn, v) in enumerate([("Base Case", base), ("Upside Case", up), ("Downside Case", down)]):
                E.rotulo(ws, r + 1 + j, cn, recuo=2)
                E.celula(ws, f"C{r + 1 + j}", v, PREMISSA, fmt)
            E.celula(ws, f"C{r}", f"=INDEX(C{r + 1}:C{r + 3},MATCH($D$2,$B{r + 1}:$B{r + 3},0))", SOMA, fmt)
            E.nota(ws, r, NOTA, nota)
            r += 4
        else:
            E.rotulo(ws, r, nome)
            E.celula(ws, f"C{r}", base, PREMISSA, fmt)
            E.nota(ws, r, NOTA, nota + (" · sem cenário (teste: impacto < 5% no preço-alvo)" if k in CANDIDATOS else ""))
            r += 1

    chave("conv", "Anos até o consignado privado amadurecer (a partir de 2026)", 5, fmt="0",
          nota="🟡 Produto nasceu em mar/25. ~5 anos para as safras completarem o ciclo e os grandes bancos ocuparem o mercado")
    chave("mpriv", "Mercado de consignado privado maduro (R$ bi, ao fim da convergência)", 330, 420, 240, fmt=E.NUM,
          nota="🔴 Hoje R$130 bi (out/26, BCB) vs R$392 bi do consignado público. A folha CLT (~45 mi de pessoas) é maior que a de "
               "servidores, mas o CLT tem menos estabilidade (o desconto para quando é demitido), então a penetração madura fica "
               "abaixo: ~R$330 bi. Depois cresce com a massa salarial nominal")
    chave("share", "Participação madura do Pine no consignado privado", 0.045, 0.06, 0.03,
          nota="🔴 Hoje 6,4% (R$8,3 bi de R$130 bi). Pine foi pioneiro; Caixa, BB, Itaú e Bradesco aceleram, então a fatia cai. "
               "4,5% = continua entre os líderes dos bancos médios")
    chave("spread", "Spread maduro do consignado privado (MFB / carteira)", 0.20, 0.24, 0.16,
          nota="🔴 Taxa madura ~2,5% a.m. (~34% a.a., como nos grandes bancos) − funding (CDI longo prazo ~10% + 1,5%) − custos de "
               "originação ≈ 20%. Hoje o spread calibrado é bem maior (linha 'Spread: Consignado privado')")
    chave("perda", "Custo de crédito maduro do consignado privado (% da carteira)", 0.09, 0.07, 0.12,
          nota="🔴 Hoje alto porque o banco provisiona a perda esperada na originação (Res. 4.966) e a carteira dobra no ano. Maduro: perda "
               "de vida ~9% a.a. (demissões interrompem o desconto; o FGTS cobre parte)")
    chave("sh_pub", "Participação do Pine em consignado público + INSS", 0.013,
          nota="🟡 0,99% (dez/25, após securitizações) e 1,41% (set/26). Mantida em 1,3%: o banco securitiza o excedente para liberar "
               "capital (R$1,5 bi do INSS em out/26), então o saldo em balanço não ganha fatia")
    chave("real_pub", "Crescimento real do mercado de consignado público + INSS", 0.025,
          nota="🟡 Massa de benefícios e salários públicos: salário mínimo acima do IPCA + ~1,5% a.a. de novos beneficiários")
    chave("real_atac", "Crescimento real extra da carteira de atacado", 0.0,
          nota="🟡 O capital vai para o varejo (mais rentável); atacado cresce só com a economia nominal (IPCA + PIB)")
    chave("prod", "Ganho anual de produtividade (carteira por colaborador)", 0.04,
          nota="🟡 Consignado digital escala sem gente proporcional: R$18 mi/colaborador (2022) → R$34 mi (set/26). +4% a.a., "
               "abaixo do passado (quando a base era pequena)")
    chave("real_sal", "Aumento real do custo por colaborador", 0.01, nota="🟢 Dissídio dos bancários: IPCA + ~1% real")
    chave("adm_lp", "Despesas administrativas / carteira média madura", 0.0075,
          nota="🟡 Tecnologia, processamento e marketing por contrato. Escala dilui a parte fixa: 0,75% ao fim da convergência")
    chave("aliq", "Alíquota nominal de IR + CSLL (bancos)", 0.45, nota="🟢 25% IR + 20% CSLL")
    chave("tjlp", "TJLP (limite da dedução do JCP)", 0.085, nota="🟡 TJLP ~8–9% (BNDES); JCP dedutível = TJLP × PL")
    chave("n1meta", "Meta de capital Nível I (gestão)", 0.105,
          nota="🟡 O Pine opera entre 10% e 11,3%. Tudo o que passa da meta vira dividendo/JCP")
    chave("n1min", "Mínimo regulatório de Nível I", 0.085, nota="🟢 Res. CMN 4.958: 6% + 2,5% de colchão de conservação")
    cv = f"$C${K['conv']}"

    def conv(a, row, alvo):  # converge linearmente do nível 2026E ao maduro em `conv` anos
        return f"=${C26}${row}+(${alvo}-${C26}${row})*MIN(1,{a - 2026}/{cv})"

    r += 1
    E.secao(ws, r, "Macro (Focus)", NOTA)
    r += 2
    linha("ipca", "IPCA", fmt=E.PCT, hist=lambda c, ant: f"={h('ipca', c)}", h26=focus(m["ipca"], 2026),
          proj=lambda a, c, ant: focus(m["ipca"], a), tipo_p=INPUT, tipo_26=INPUT, nota=f"🟢 Focus de {m['data_focus']:%d/%m/%Y} (após 2030 repete 2030)")
    linha("pib", "PIB real", fmt=E.PCT, hist=lambda c, ant: PIB_H[ANOS_H.index(ANOS[COL_IDX[c]])], h26=focus(m["pib"], 2026),
          proj=lambda a, c, ant: focus(m["pib"], a), tipo_p=INPUT, tipo_26=INPUT, nota="🟢 IBGE e Focus")
    sel = dict(m["selic"])
    linha("cdi", "CDI médio", fmt=E.PCT, hist=lambda c, ant: f"={h('cdi', c)}", h26=0.1427,
          proj=lambda a, c, ant: round((focus(sel, a - 1) + focus(sel, a)) / 2, 5), tipo_p=INPUT, tipo_26=INPUT,
          nota="🟢 Média da Selic (Focus) do fim do ano anterior e do ano. Referência: os spreads abaixo já são líquidos do funding")
    r += 1

    E.secao(ws, r, "Carteira = mercado (Banco Central) × participação do Pine", NOTA)
    r += 2
    linha("mpriv", "Mercado de consignado privado (R$ bi)", fmt=E.NUM1, negrito=True, hist=lambda c, ant: f"={h('mpriv', c)}",
          h26=f"={h('mpriv', s9)}*1.08",
          proj=lambda a, c, ant: (f"=${C26}${B['mpriv']}*($C${K['mpriv']}/${C26}${B['mpriv']})^(MIN({a - 2026},{cv})/{cv})" if a <= 2031
                                  else f"={ant}{B['mpriv']}*(1+{c}{B['ipca']})*(1+{c}{B['pib']})"),
          nota="2026E = out/26 × 1,08 (cresce ~4% ao mês). Converge geometricamente ao tamanho maduro; depois cresce com a massa salarial (IPCA + PIB)")
    cresc("mpriv_g", "mpriv")
    linha("mpub", "Mercado de consignado público + INSS (R$ bi)", fmt=E.NUM1, negrito=True, hist=lambda c, ant: f"={h('mpub', c)}",
          h26=f"={h('mpub', s9)}*1.01", proj=lambda a, c, ant: f"={ant}{B['mpub']}*(1+{c}{B['ipca']})*(1+$C${K['real_pub']})",
          nota="Cresce com a massa de benefícios/salários: IPCA + crescimento real")
    cresc("mpub_g", "mpub")
    r += 1
    linha("sh_priv", "Participação do Pine no consignado privado", fmt=E.PCT, italico=True,
          hist=lambda c, ant: f"={h('priv', c)}/({h('mpriv', c)}*1000)", h26=0.065,
          proj=lambda a, c, ant: conv(a, B["sh_priv"], f"C${K['share']}"),
          nota="2026E 6,5% (set/26 = 6,4%). Converge linearmente à participação madura")
    linha("sh_pub", "Participação do Pine em consignado público + INSS", fmt=E.PCT, italico=True,
          hist=lambda c, ant: f"={h('pub', c)}/({h('mpub', c)}*1000)", h26=f"=$C${K['sh_pub']}", proj=lambda a, c, ant: f"=$C${K['sh_pub']}")
    r += 1
    linha("priv", "Consignado privado", hist=lambda c, ant: f"={h('priv', c)}",
          h26=lambda c, ant: f"={c}{B['mpriv']}*1000*{c}{B['sh_priv']}", proj=lambda a, c, ant: f"={c}{B['mpriv']}*1000*{c}{B['sh_priv']}")
    linha("pub", "Consignado INSS, público, FGTS e cartões", hist=lambda c, ant: f"={h('pub', c)}",
          h26=lambda c, ant: f"={c}{B['mpub']}*1000*{c}{B['sh_pub']}", proj=lambda a, c, ant: f"={c}{B['mpub']}*1000*{c}{B['sh_pub']}")
    linha("atac", "Atacado", hist=lambda c, ant: f"={h('atac', c)}", h26=f"={h('atac', s9)}*1.02",
          proj=lambda a, c, ant: f"={ant}{B['atac']}*(1+{c}{B['ipca']})*(1+{c}{B['pib']})*(1+$C${K['real_atac']})",
          nota="2026E = set/26 + 2% no 4T. Depois: IPCA + PIB real + crescimento real extra")
    linha("cart", "Carteira expandida (fim do ano)", negrito=True, **mesma(lambda c, ant: f"=SUM({c}{B['priv']}:{c}{B['atac']})"))
    cresc("cart_g", "cart")
    linha("mix", "% da carteira em consignado privado", fmt=E.PCT, italico=True, **mesma(lambda c, ant: f"={c}{B['priv']}/{c}{B['cart']}"))
    for k, nome in (("priv", "privado"), ("pub", "público/INSS"), ("atac", "atacado"), ("cart", "total")):
        media(k + "_m", k, f"Carteira média — {nome}")
    r += 1

    E.secao(ws, r, "Margem e perdas por produto (o banco não abre por produto: calibrado no histórico, ver notas)", NOTA)
    r += 2
    linha("nim", "NIM total (MFB / carteira média)", fmt=E.PCT, italico=True, **mesma(lambda c, ant: f"=FSM!{c}{{MFB}}/{c}{B['cart_m']}"))
    ws[f"{C22}{B['nim']}"].value = None
    linha("sp_atac", "Spread: Atacado", fmt=E.PCT, hist=lambda c, ant: f"={h('mfb', c)}/{h('cart', c)}" if c == C22 else None,
          h26=f"=${C22}${r}", proj=lambda a, c, ant: f"=${C26}${B['sp_atac']}",
          nota="🟡 2022 = NIM do banco quando ~80% era atacado (melhor dado disponível). Crédito a empresas com garantia: spread estável")
    linha("sp_pub", "Spread: Consignado INSS e público", fmt=E.PCT,
          hist=lambda c, ant: f"=({h('mfb', c)}-{c}{B['sp_atac']}*{c}{B['atac_m']})/{c}{B['pub_m']}" if c == C24 else None,
          h26=f"=${C24}${r}", proj=lambda a, c, ant: f"=${C26}${B['sp_pub']}",
          nota="🟡 2024 = (MFB − spread do atacado × carteira de atacado) / carteira de consignado, último ano sem privado. Estável "
               "porque o teto de juros do INSS é ajustado junto com a Selic (o spread, não a taxa, se mantém)")
    E.celula(ws, f"{C24}{B['sp_atac']}", f"=${C26}${B['sp_atac']}", FORMULA, E.PCT)
    linha("sp_priv", "Spread: Consignado privado", fmt=E.PCT, h26="=0", proj=lambda a, c, ant: conv(a, B["sp_priv"], f"C${K['spread']}"),
          nota="2026E calibrado = o que sobra da MFB de 2026E depois dos outros dois produtos. Converge ao spread maduro")
    linha("cr_atac", "Custo de crédito: Atacado (% da carteira média)", fmt=E.PCT,
          hist=lambda c, ant: f"=-{h('cdc', c)}/{c}{B['atac_m']}" if c == L(COL[2023]) else None,
          h26=0.005, proj=lambda a, c, ant: f"=${C26}${B['cr_atac']}",
          nota="🟡 2022–2023 houve reversões (custo positivo). ~95% com garantia: 0,5% a.a. ao longo do ciclo")
    linha("cr_pub", "Custo de crédito: Consignado INSS e público", fmt=E.PCT,
          hist=lambda c, ant: f"=(-{h('cdc', c)}-{c}{B['cr_atac']}*{c}{B['atac_m']})/{c}{B['pub_m']}" if c == C24 else None,
          h26=f"=${C24}${r}", proj=lambda a, c, ant: f"=${C26}${B['cr_pub']}",
          nota="🟡 2024 calibrado (mesmo método do spread). Risco é óbito/fraude: estável")
    E.celula(ws, f"{C24}{B['cr_atac']}", f"=${C26}${B['cr_atac']}", FORMULA, E.PCT)
    linha("cr_priv", "Custo de crédito: Consignado privado", fmt=E.PCT, h26="=0", proj=lambda a, c, ant: conv(a, B["cr_priv"], f"C${K['perda']}"),
          nota="2026E calibrado (resíduo). Alto porque provisiona na originação e a carteira dobra. Converge à perda madura")
    linha("ajrisco", "Margem ajustada ao risco do privado (spread − custo de crédito)", fmt=E.PCT, italico=True,
          h26=lambda c, ant: f"={c}{B['sp_priv']}-{c}{B['cr_priv']}", proj=lambda a, c, ant: f"={c}{B['sp_priv']}-{c}{B['cr_priv']}",
          nota="Quanto sobra de cada R$100 emprestados no privado depois das perdas")
    r += 1

    E.secao(ws, r, "2026E = 9M26 realizado + 4T26 estimado", NOTA)
    r += 1
    for j, t in enumerate(["9M26", "3T26", "Cresc. 4T vs 3T", "4T26E", "2026E"]):
        c = ws.cell(r, 3 + j, t)
        c.font = E.fonte(b=True)
        c.border = E.BAIXO
    r += 1
    for key, nome, *_ in [*DRE[:3], ("desp", "(-) Despesas de pessoal e administrativas"), *DRE[5:]]:
        if key in ("pes", "adm"):
            continue
        B[key + "_26"] = r
        E.rotulo(ws, r, nome, recuo=1)
        E.celula(ws, f"C{r}", f"={h(key, H9)}", LINK)
        E.celula(ws, f"D{r}", f"={h(key, H3)}", LINK)
        E.celula(ws, f"E{r}", {"mfb": 0.06, "desp": 0.03}.get(key, 0.0), PREMISSA, E.PCT)
        E.celula(ws, f"F{r}", f"=D{r}*(1+E{r})")
        E.celula(ws, f"G{r}", f"=C{r}+F{r}", SOMA)
        r += 1
    E.nota(ws, B["mfb_26"], NOTA, "🟡 4T = 3T + 6%: carteira média do 4T ~6% maior que a do 3T (set/26 → dez/26E), já descontada a securitização de out/26")
    E.nota(ws, B["cdc_26"], NOTA, "🟡 Custo do 4T = 3T26 (provisão na originação segue o ritmo de crescimento)")
    E.nota(ws, B["desp_26"], NOTA, "🟡 +3% no 4T (dissídio em set + crescimento de equipe)")
    ws[f"{C26}{B['sp_priv']}"].value = (f"=(G{B['mfb_26']}-{C26}{B['sp_atac']}*{C26}{B['atac_m']}-{C26}{B['sp_pub']}*{C26}{B['pub_m']})/{C26}{B['priv_m']}")
    ws[f"{C26}{B['cr_priv']}"].value = (f"=(-G{B['cdc_26']}-{C26}{B['cr_atac']}*{C26}{B['atac_m']}-{C26}{B['cr_pub']}*{C26}{B['pub_m']})/{C26}{B['priv_m']}")
    r += 1

    E.secao(ws, r, "Despesas: pessoas × custo por pessoa + administrativas por contrato", NOTA)
    r += 2
    linha("prod_c", "Carteira por colaborador (R$ mi)", fmt=E.NUM1, italico=True,
          hist=lambda c, ant: f"={c}{B['cart']}/{h('colab', c)}", h26=f"={h('cart', s9)}/{h('colab', s9)}",
          proj=lambda a, c, ant: f"={ant}{B['prod_c']}*(1+$C${K['prod']})", nota="2026E = set/26 (R$24,6 bi / 713 pessoas). Cresce com o ganho de produtividade")
    linha("colab", "Colaboradores (fim do ano)", hist=lambda c, ant: f"={h('colab', c)}",
          h26=lambda c, ant: f"={c}{B['cart']}/{c}{B['prod_c']}", proj=lambda a, c, ant: f"={c}{B['cart']}/{c}{B['prod_c']}",
          nota="Colaboradores = carteira ÷ carteira por colaborador")
    cresc("colab_g", "colab")
    linha("custo_p", "Custo anual por colaborador (R$ mil)",
          hist=lambda c, ant: f"=-{h('pes', c)}/AVERAGE({ant}{B['colab']},{c}{B['colab']})*1000" if c != C22 else None,
          h26=lambda c, ant: f"=-{h('pes', s9)}*4/3/AVERAGE({ant}{B['colab']},{c}{B['colab']})*1000",
          proj=lambda a, c, ant: f"={ant}{B['custo_p']}*(1+{c}{B['ipca']})*(1+$C${K['real_sal']})",
          nota="Salário + encargos + benefícios. 2026E = 9M26 anualizado. Projeção: IPCA + aumento real")
    cresc("custo_p_g", "custo_p", de=2024)
    linha("pes", "(-) Despesas de pessoal", negrito=True, hist=lambda c, ant: f"={h('pes', c)}",
          h26=lambda c, ant: f"=G{B['desp_26']}*{h('pes', s9)}/{h('desp', s9)}",
          proj=lambda a, c, ant: f"=-{c}{B['custo_p']}*AVERAGE({ant}{B['colab']},{c}{B['colab']})/1000",
          nota="2026E: total do bloco 2026E na proporção pessoal/adm do 9M26. Projeção: custo por pessoa × pessoas")
    linha("adm_pct", "Despesas administrativas / carteira média", fmt=E.PCT, italico=True,
          hist=lambda c, ant: f"=-{h('adm', c)}/{c}{B['cart_m']}" if c != C22 else None, h26=lambda c, ant: f"=-{c}{r + 1}/{c}{B['cart_m']}",
          proj=lambda a, c, ant: conv(a, B["adm_pct"], f"C${K['adm_lp']}"), nota="Converge ao nível maduro (escala)")
    linha("adm", "(-) Despesas administrativas", negrito=True, hist=lambda c, ant: f"={h('adm', c)}",
          h26=lambda c, ant: f"=G{B['desp_26']}-{c}{B['pes']}", proj=lambda a, c, ant: f"=-{c}{B['adm_pct']}*{c}{B['cart_m']}")
    r += 1

    E.secao(ws, r, "Serviços, tributos, outras, PLR e IR: proporções com motivo", NOTA)
    r += 2
    linha("serv_pct", "Serviços / carteira média de atacado", fmt=E.PCT,
          hist=lambda c, ant: f"={h('serv', c)}/{c}{B['atac_m']}" if c != C22 else None, h26=lambda c, ant: f"=G{B['serv_26']}/{c}{B['atac_m']}",
          proj=lambda a, c, ant: f"=${C26}${B['serv_pct']}",
          nota="🟡 Tarifas vêm do atacado (fianças, estruturação, mercado de capitais): proporção da carteira de empresas. Nível 2026E")
    linha("trib_pct", "Despesas tributárias / (MFB + serviços)", fmt=E.PCT,
          hist=lambda c, ant: f"=-{h('trib', c)}/({h('mfb', c)}+{h('serv', c)})", h26=lambda c, ant: f"=-G{B['trib_26']}/(G{B['mfb_26']}+G{B['serv_26']})",
          proj=lambda a, c, ant: f"=${C26}${B['trib_pct']}",
          nota="🟢 PIS/Cofins (4,65% para bancos) + ISS sobre a receita. 2024 baixo por créditos sobre perdas. Reforma tributária mantém a carga")
    linha("outr_pct", "Outras receitas/despesas / MFB", fmt=E.PCT,
          hist=lambda c, ant: f"={h('outr', c)}/{h('mfb', c)}", h26=lambda c, ant: f"=G{B['outr_26']}/G{B['mfb_26']}",
          proj=lambda a, c, ant: f"=${C26}${B['outr_pct']}",
          nota="🔴 Era receita (equivalência, recuperações) até 2025; virou despesa em 2026 (originação via parceiros/AmigoZ?). Sem "
               "abertura: mantido o nível 2026E. Pergunta em aberto")
    linha("plr_pct", "PLR / resultado operacional", fmt=E.PCT,
          hist=lambda c, ant: f"=-{h('plr', c)}/{h('ro', c)}", h26="=0", proj=lambda a, c, ant: f"=${C26}${B['plr_pct']}",
          nota="🟢 Programa de PLR é um % do resultado (acordo coletivo + bônus): nível 2026E")
    linha("ir_ef", "IR / (resultado operacional − PLR): alíquota efetiva", fmt=E.PCT, italico=True,
          hist=lambda c, ant: f"=-{h('ir', c)}/({h('ro', c)}+{h('plr', c)})", h26="=0", proj=lambda a, c, ant: "=0",
          nota="Resultado, não premissa: 45% menos o JCP (45% × JCP) e outros benefícios. Na projeção sai da conta da FSM")
    linha("ir_out", "Outros benefícios fiscais / (RO − PLR)", fmt=E.PCT, h26="=0", proj=lambda a, c, ant: f"=${C26}${B['ir_out']}",
          nota="🟡 Calibrado em 2026E: a diferença entre 45% e a efetiva que o JCP não explica (créditos tributários)")
    r += 1
    E.secao(ws, r, "Capital", NOTA)
    r += 2
    linha("dens", "RWA / carteira expandida (densidade)", fmt=E.PCT,
          hist=lambda c, ant: f"={h('rwa', c)}/{h('cart', c)}" if c in (C24, L(COL[2025])) else None, h26=f"={h('rwa', s9)}/{h('cart', s9)}",
          proj=lambda a, c, ant: f"=${C26}${B['dens']}", nota="🟡 Ponderação regulatória por produto, mix estável (~83%). Securitizar reduz — não modelado (upside)")
    linha("n1pl", "Nível I / PL", fmt=E.PCT,
          hist=lambda c, ant: f"={h('n1', c)}/{h('pl', c)}" if c in (C24, L(COL[2025])) else None, h26=f"={h('n1', s9)}/{h('pl', s9)}",
          proj=lambda a, c, ant: f"=${C26}${B['n1pl']}", nota="🟡 PL + perpétuas (AT1) − deduções. Supõe novas perpétuas proporcionais ao PL")
    linha("acoes", "Ações (milhões, ON + PN)", fmt=E.NUM1, h26=ACOES, tipo_26=INPUT, proj=lambda a, c, ant: f"=${C26}${B['acoes']}",
          nota="🟢 129,95 mi ON + 123,94 mi PN (set/26). " + cita("3T26", r"AÇÕES TOTAIS"))
    BB = B

    # =========================================================================== FSM
    ws = fsm
    E.preparar(ws, E.CORES_ABA["demonstracoes"], larg, "C4")
    E.cabecalho(ws, 3, "em R$ milhões", ANOS, n_hist=4, col_nota=NOTA)
    F: dict[str, int] = {}
    r = 5
    E.secao(ws, r, "DRE gerencial (histórico + projeção)", NOTA)
    r += 2
    nomes = {k: n for k, n, *_ in DRE} | {"mfl": "(=) Margem financeira líquida", "ro": "(=) Resultado operacional",
                                         "lair": "(=) Lucro antes do IR (após PLR)", "jcp": "Memo: JCP pago (dedutível)",
                                         "ll": "(=) Lucro líquido"}
    for k in ["mfb", "cdc", "mfl", "serv", "pes", "adm", "trib", "outr", "ro", "plr", "lair", "ir", "ll", "jcp"]:
        F[k] = r
        tot = k in ("mfl", "ro", "lair", "ll")
        E.rotulo(ws, r, nomes[k], negrito=tot, italico=k == "jcp", recuo=0 if tot else 1)
        r += 1
        if k in ("mfb", "ll"):
            F[k + "_g"] = r
            E.rotulo(ws, r, "YoY Growth", italico=True)
            r += 1
    for k, nome in (("efic", "Índice de eficiência (pessoal + adm) / (MFB + serviços)"), ("mg", "Lucro líquido / MFB")):
        F[k] = r
        E.rotulo(ws, r, nome, italico=True)
        r += 1
    bu_ = "'Build Up'!"
    for a in ANOS:
        c, ant = L(COL[a]), L(COL[a] - 1)
        if a in ANOS_H:
            for k in ("mfb", "cdc", "serv", "pes", "adm", "trib", "outr", "ir", "plr"):
                E.celula(ws, f"{c}{F[k]}", f"='Histórico'!{c}{HH[k]}", LINK)
        else:
            if a == 2026:
                for k in ("mfb", "cdc", "serv", "trib", "outr", "ir", "plr"):
                    E.celula(ws, f"{c}{F[k]}", f"={bu_}G{BB[k + '_26']}", LINK)
                E.celula(ws, f"{c}{F['jcp']}", "=171/0.75", INPUT)
            else:
                E.celula(ws, f"{c}{F['mfb']}", f"={bu_}{c}{BB['sp_atac']}*{bu_}{c}{BB['atac_m']}+{bu_}{c}{BB['sp_pub']}*{bu_}{c}{BB['pub_m']}+{bu_}{c}{BB['sp_priv']}*{bu_}{c}{BB['priv_m']}")
                E.celula(ws, f"{c}{F['cdc']}", f"=-({bu_}{c}{BB['cr_atac']}*{bu_}{c}{BB['atac_m']}+{bu_}{c}{BB['cr_pub']}*{bu_}{c}{BB['pub_m']}+{bu_}{c}{BB['cr_priv']}*{bu_}{c}{BB['priv_m']})")
                E.celula(ws, f"{c}{F['serv']}", f"={bu_}{c}{BB['serv_pct']}*{bu_}{c}{BB['atac_m']}")
                E.celula(ws, f"{c}{F['trib']}", f"=-{bu_}{c}{BB['trib_pct']}*({c}{F['mfb']}+{c}{F['serv']})")
                E.celula(ws, f"{c}{F['outr']}", f"={bu_}{c}{BB['outr_pct']}*{c}{F['mfb']}")
                E.celula(ws, f"{c}{F['plr']}", f"=-{bu_}{c}{BB['plr_pct']}*{c}{F['ro']}")
                E.celula(ws, f"{c}{F['jcp']}", f"={bu_}$C${K['tjlp']}*{c}{{PLINI}}")
                E.celula(ws, f"{c}{F['ir']}", f"=-({bu_}$C${K['aliq']}-{bu_}{c}{BB['ir_out']})*{c}{F['lair']}+{bu_}$C${K['aliq']}*{c}{F['jcp']}")
            E.celula(ws, f"{c}{F['pes']}", f"={bu_}{c}{BB['pes']}", LINK)
            E.celula(ws, f"{c}{F['adm']}", f"={bu_}{c}{BB['adm']}", LINK)
        E.celula(ws, f"{c}{F['mfl']}", f"={c}{F['mfb']}+{c}{F['cdc']}", SOMA)
        E.celula(ws, f"{c}{F['ro']}", f"={c}{F['mfl']}+{c}{F['serv']}+{c}{F['pes']}+{c}{F['adm']}+{c}{F['trib']}+{c}{F['outr']}", SOMA)
        E.celula(ws, f"{c}{F['lair']}", f"={c}{F['ro']}+{c}{F['plr']}", SOMA)
        E.celula(ws, f"{c}{F['ll']}", f"={c}{F['lair']}+{c}{F['ir']}", SOMA)
        E.celula(ws, f"{c}{F['efic']}", f"=-({c}{F['pes']}+{c}{F['adm']})/({c}{F['mfb']}+{c}{F['serv']})", PCT_LINHA, E.PCT)
        E.celula(ws, f"{c}{F['mg']}", f"={c}{F['ll']}/{c}{F['mfb']}", PCT_LINHA, E.PCT)
        if a > 2022:
            E.celula(ws, f"{c}{F['mfb_g']}", f"={c}{F['mfb']}/{ant}{F['mfb']}-1", PCT_LINHA, E.PCT)
            E.celula(ws, f"{c}{F['ll_g']}", f"={c}{F['ll']}/{ant}{F['ll']}-1", PCT_LINHA, E.PCT)
    E.nota(ws, F["jcp"], NOTA, "JCP reduz o IR (45% do valor). 2026E = R$171 mi do 9M26 anualizados; depois TJLP × PL inicial")
    E.nota(ws, F["ir"], NOTA, "Projeção: −(45% − outros benefícios) × lucro antes do IR + 45% × JCP")
    r += 1

    E.secao(ws, r, "Capital e distribuição: o que passa da meta de Nível I vira dividendo/JCP", NOTA)
    r += 2
    for k, nome in [("cart", "Carteira expandida"), ("rwa", "RWA (ativos ponderados pelo risco)"), ("plmax", "PL máximo para ficar na meta de Nível I"),
                    ("pl_ini", "(=) PL início do período"), ("pl_ll", "(+) Lucro líquido"), ("cap", "(+) Aumento de capital (follow-on)"),
                    ("div", "(-) JCP + dividendos + recompras"), ("pl", "(=) PL fim do período"), ("chk", "Check PL"),
                    ("payout", "Payout (distribuição / lucro)"), ("n1", "Capital Nível I"), ("n1i", "Índice de capital Nível I"),
                    ("n1chk", "Check: acima do mínimo regulatório"), ("alav", "Carteira / PL (x)")]:
        F[k] = r
        E.rotulo(ws, r, nome, negrito=k in ("pl", "n1i", "cart"), italico=k == "payout", borda=E.TB if k in ("pl_ini", "pl") else None)
        r += 1
    for a in ANOS:
        c, ant = L(COL[a]), L(COL[a] - 1)
        E.celula(ws, f"{c}{F['cart']}", f"={bu_}{c}{BB['cart']}", LINK, E.NUM, True)
        E.celula(ws, f"{c}{F['pl_ll']}", f"={c}{F['ll']}")
        if a > 2022:
            E.celula(ws, f"{c}{F['pl_ini']}", f"={ant}{F['pl']}")
        E.celula(ws, f"{c}{F['alav']}", f"={c}{F['cart']}/{c}{F['pl']}", FORMULA, E.MULT)
        if a in ANOS_H:
            E.celula(ws, f"{c}{F['pl']}", f"='Histórico'!{c}{HH['pl']}", LINK, E.NUM, True)
            if a > 2022:
                E.celula(ws, f"{c}{F['div']}", f"={c}{F['pl']}-{c}{F['pl_ini']}-{c}{F['pl_ll']}")
                E.celula(ws, f"{c}{F['payout']}", f"=-{c}{F['div']}/{c}{F['pl_ll']}", PCT_LINHA, E.PCT)
            if a >= 2024:
                E.celula(ws, f"{c}{F['rwa']}", f"='Histórico'!{c}{HH['rwa']}", LINK)
                E.celula(ws, f"{c}{F['n1']}", f"='Histórico'!{c}{HH['n1']}", LINK)
                E.celula(ws, f"{c}{F['n1i']}", f"={c}{F['n1']}/{c}{F['rwa']}", FORMULA, E.PCT, True)
        else:
            E.celula(ws, f"{c}{F['rwa']}", f"={c}{F['cart']}*{bu_}{c}{BB['dens']}")
            E.celula(ws, f"{c}{F['plmax']}", f"={bu_}$C${K['n1meta']}*{c}{F['rwa']}/{bu_}{c}{BB['n1pl']}")
            if a == 2026:
                E.celula(ws, f"{c}{F['cap']}", 245.9, INPUT)
                E.celula(ws, f"{c}{F['div']}", f"=-{c}{F['jcp']}")
            else:
                E.celula(ws, f"{c}{F['div']}", f"=-MAX({c}{F['jcp']},{c}{F['pl_ini']}+{c}{F['pl_ll']}-{c}{F['plmax']})")
            E.celula(ws, f"{c}{F['pl']}", f"=SUM({c}{F['pl_ini']}:{c}{F['div']})", SOMA)
            E.celula(ws, f"{c}{F['chk']}", f'=IF(ROUND({c}{F["pl"]}-{ant}{F["pl"]}-{c}{F["ll"]}-{c}{F["cap"]}-{c}{F["div"]},1)=0,"Ok","Error")', CHECK, None, True)
            E.celula(ws, f"{c}{F['payout']}", f"=-{c}{F['div']}/{c}{F['pl_ll']}", PCT_LINHA, E.PCT)
            E.celula(ws, f"{c}{F['n1']}", f"={c}{F['pl']}*{bu_}{c}{BB['n1pl']}")
            E.celula(ws, f"{c}{F['n1i']}", f"={c}{F['n1']}/{c}{F['rwa']}", FORMULA, E.PCT, True)
            E.celula(ws, f"{c}{F['n1chk']}", f'=IF({c}{F["n1i"]}>={bu_}$C${K["n1min"]},"Ok","Error")', CHECK, None, True)
    for a, c, _ in cols(2027):
        ws[f"{c}{F['jcp']}"].value = f"={bu_}$C${K['tjlp']}*{c}{F['pl_ini']}"
    E.nota(ws, F["div"], NOTA, "Distribui o maior entre (a) JCP = TJLP × PL (dedutível, sempre compensa) e (b) tudo que excede o PL necessário "
           "para Nível I = meta. Payout é consequência, não premissa")
    E.nota(ws, F["cap"], NOTA, "🟢 Follow-on de mar/26: R$245,9 mi a R$11,25/ação (fato relevante de 04/03/2026)")
    E.nota(ws, F["n1i"], NOTA, "Abaixo da meta = o lucro não paga o crescimento (dividendo cai ao JCP); abaixo do mínimo = Error (precisaria captar)")
    E.checks_condicionais(ws, f"{C26}{F['chk']}:{CULT}{F['chk']}")
    E.checks_condicionais(ws, f"{C26}{F['n1chk']}:{CULT}{F['n1chk']}")
    r += 2
    E.secao(ws, r, "Retornos e dados por ação", NOTA)
    r += 2
    for k, nome in [("roe", "ROAE (lucro / PL médio)"), ("nimx", "NIM (MFB / carteira média)"), ("cor", "Custo de crédito / carteira média"),
                    ("acoes", "Ações (milhões)"), ("lpa", "Lucro por ação (R$)"), ("vpa", "Valor patrimonial por ação (R$)"), ("dpa", "Proventos por ação (R$)")]:
        F[k] = r
        E.rotulo(ws, r, nome, negrito=k == "roe")
        r += 1
    for a in ANOS:
        c, ant = L(COL[a]), L(COL[a] - 1)
        if a > 2022:
            E.celula(ws, f"{c}{F['roe']}", f"={c}{F['ll']}/AVERAGE({ant}{F['pl']},{c}{F['pl']})", FORMULA, E.PCT, True)
            E.celula(ws, f"{c}{F['nimx']}", f"={c}{F['mfb']}/{bu_}{c}{BB['cart_m']}", FORMULA, E.PCT)
            E.celula(ws, f"{c}{F['cor']}", f"=-{c}{F['cdc']}/{bu_}{c}{BB['cart_m']}", FORMULA, E.PCT)
        if a in ANOS_P:
            E.celula(ws, f"{c}{F['acoes']}", f"={bu_}{c}{BB['acoes']}", LINK, E.NUM1)
            E.celula(ws, f"{c}{F['lpa']}", f"={c}{F['ll']}/{c}{F['acoes']}", FORMULA, E.NUM2)
            E.celula(ws, f"{c}{F['vpa']}", f"={c}{F['pl']}/{c}{F['acoes']}", FORMULA, E.NUM2)
            E.celula(ws, f"{c}{F['dpa']}", f"=-{c}{F['div']}/{c}{F['acoes']}", FORMULA, E.NUM2)
    FF = F

    # referências Build Up → FSM
    for a, c, _ in cols(2023):
        bu[f"{c}{BB['nim']}"].value = f"=FSM!{c}{FF['mfb']}/{c}{BB['cart_m']}"
        bu[f"{c}{BB['nim']}"].font = E.fonte(E.PRETO, i=True)
    for a, c, _ in cols(2027):
        bu[f"{c}{BB['ir_ef']}"].value = f"=-FSM!{c}{FF['ir']}/FSM!{c}{FF['lair']}"
    bu[f"{C26}{BB['plr_pct']}"].value = f"=-G{BB['plr_26']}/FSM!{C26}{FF['ro']}"
    bu[f"{C26}{BB['ir_ef']}"].value = f"=-G{BB['ir_26']}/FSM!{C26}{FF['lair']}"
    bu[f"{C26}{BB['ir_out']}"].value = f"=$C${K['aliq']}-{C26}{BB['ir_ef']}-$C${K['aliq']}*FSM!{C26}{FF['jcp']}/FSM!{C26}{FF['lair']}"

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
        ("beta", "Beta usado", 1.0, PREMISSA, E.NUM2, "🔴 O beta medido sai baixo porque a ação é pouco negociada, não porque o risco é baixo; usamos 1,0"),
        ("erp", "Prêmio de risco de ações (sobre a NTN-B)", 0.03, PREMISSA, E.PCT, "🔴 Mesmo critério do modelo do BTG (faixa usual 3–5%)"),
        ("tam", "Prêmio de tamanho / liquidez", 0.02, PREMISSA, E.PCT, "🔴 Banco pequeno (R$3 bi de valor de mercado), concentrado em consignado e com pouca liquidez"),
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
    E.celula(ws, f"C{r + 1}", 0.03, PREMISSA, E.PCT)
    E.nota(ws, r + 1, NOTA, "🔴 Escolha do usuário: 3% nominal, abaixo do PIB nominal (~6% = PIB 2% + IPCA 3,9%) para testar a tese de forma conservadora: o banco cresce menos que a inflação + PIB depois de 2035")
    E.rotulo(ws, r + 2, "ROE na perpetuidade = ROE de 2035 do modelo", negrito=True)
    E.celula(ws, f"C{r + 2}", f"=FSM!{CULT}{FF['roe']}", LINK, E.PCT)
    E.nota(ws, r + 2, NOTA, "Não é chute: em 2035 spreads, perdas e despesas já convergiram aos níveis maduros, então o ROE de 2035 é o "
           "de equilíbrio. Para testar outro, veja a sensibilidade abaixo")
    r += 4

    E.secao(ws, r, "Lucro residual (lucro acima do custo do capital)", NOTA)
    r += 2
    V["pli"], V["ll"], V["enc"], V["lr"], V["per"], V["vp"] = r, r + 1, r + 2, r + 3, r + 5, r + 6
    for k, n, b in [("pli", "PL início do período", False), ("ll", "(+) Lucro líquido", False),
                    ("enc", "(-) Custo do capital (Ke × PL inicial)", False), ("lr", "(=) Lucro residual", True),
                    ("per", "Período (anos a partir de 31/12/2026)", False), ("vp", "VP do lucro residual", True)]:
        E.rotulo(ws, V[k], n, negrito=b)
    for a, c, _ in cols(2023):
        E.celula(ws, f"{c}{V['pli']}", f"=FSM!{c}{FF['pl_ini']}", LINK)
        E.celula(ws, f"{c}{V['ll']}", f"=FSM!{c}{FF['ll']}", LINK)
        E.celula(ws, f"{c}{V['enc']}", f"=-Ke*{c}{V['pli']}")
        E.celula(ws, f"{c}{V['lr']}", f"={c}{V['ll']}+{c}{V['enc']}", SOMA)
        if a >= 2027:
            E.celula(ws, f"{c}{V['per']}", a - 2026, FORMULA, "0")
            E.celula(ws, f"{c}{V['vp']}", f"={c}{V['lr']}/(1+Ke)^{c}{V['per']}", SOMA)
    E.nota(ws, V["lr"], NOTA, "O histórico mostra quando o banco passou a criar valor (lucro > Ke × PL)")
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
    E.nota(ws, V["tv"], NOTA, "Lucro residual de 2036 = PL 2035 × (ROE perpetuidade − Ke), crescendo a g")
    E.nota(ws, V["alvo"], NOTA, "Valor justo corrigido por Ke por 1 ano, menos os proventos de 2027")
    E.nota(ws, V["preco"], NOTA, "🟢 B3, último fechamento disponível")
    r += 1
    E.secao(ws, r, "Checagens de coerência", NOTA)
    r += 2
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
                                            ("Ke × ROE na perpetuidade", "roe", f"$C${V['roet']}", [-0.04, -0.02, 0, 0.02, 0.04])]:
        E.secao(ws, r, f"Sensibilidade — preço justo por ação (R$): {titulo}", NOTA)
        r += 1
        E.rotulo(ws, r, "Ke ↓  /  " + ("g" if eixo == "g" else "ROE perpetuidade") + " →", italico=True)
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

    summary(summ, hoje, HH, BB, FF, VV)
    textos(org, info, como)
    if analise:
        E.celula(val, f"C{VV['ke_impl']}", round(analise["ke_impl"], 4), INPUT, E.PCT)
        o_que_revisar(revisar, analise, hoje)
    else:
        E.preparar(revisar, E.CORES_ABA["texto"], {"A": 3, "B": 60})
    refs = {"V": VV, "F": FF, "B": BB, "H": HH, "K": K}
    caminho = saida or PASTA / f"{TICKER}_modelo_{hoje:%Y-%m-%d}.xlsx"
    wb.save(caminho)
    return caminho, refs


COL_IDX = {L(c): c - 3 for c in range(3, 3 + len(ANOS))}


# ----------------------------------------------------------------------------------------------- Summary
def summary(ws, hoje, HH, BB, FF, VV) -> None:
    """Formato da aba Summary do modelo da Ascenty: identidade/valuation à esquerda, indicadores por ano à direita."""
    E.preparar(ws, E.CORES_ABA["organizacao"], {"A": 3.7, "B": 28, "C": 14, "D": 3, "E": 44, "F": 2,
                                                **{L(7 + i): 9.5 for i in range(len(ANOS))}})
    esc = PatternFill("solid", fgColor=E.COR["escuro"])
    claro = PatternFill("solid", fgColor=E.COR["claro"])
    med = Border(bottom=Side(style="medium"))
    SC = {a: L(7 + i) for i, a in enumerate(ANOS)}

    def tit(ref, txt):
        ws[ref] = txt
        ws[ref].font = E.fonte(b=True, nome=E.TITULO)
        ws[ref].border = med
        ws[ref.replace("B", "C")].border = med

    ws["A2"] = "*"
    tit("B2", "Última atualização")
    ws["B3"], ws["C3"] = "Comitê Vellus", hoje.to_pydatetime()
    ws["C3"].number_format = "dd/mm/yyyy"
    tit("B5", "Banco Pine S.A. (PINE4)")
    vl, bu = "Valuation!", "'Build Up'!"
    esq = [
        (6, "Preço-alvo 12m (R$)", "=T.Price", E.NUM2, True), (7, "Preço atual (R$)", "=C.Price", E.NUM2, False),
        (8, "Upside", "=T.Price/C.Price-1", E.PCT, True), (9, "Ke", "=Ke", E.PCT, False),
        (10, "Valor de mercado (R$ mi)", f"=C.Price*{vl}C{VV['un']}", E.NUM, False),
        (11, "P/VP atual (x)", f"=C.Price/('Histórico'!{L(COL[2026])}{HH['pl']}/{vl}C{VV['un']})", E.MULT, False),
        (12, "Cenário em uso", f"={bu}D2", None, False),
        (15, "g na perpetuidade", f"={vl}C{VV['g']}", E.PCT, False), (16, "ROE na perpetuidade", f"={vl}C{VV['roet']}", E.PCT, False),
        (17, "PL dez/26E", f"={vl}C{VV['pl26']}", E.NUM, False), (18, "VP lucros residuais 27–35", f"={vl}C{VV['svp']}", E.NUM, False),
        (19, "VP da perpetuidade", f"={vl}C{VV['tv']}", E.NUM, False), (20, "Valor do equity", f"={vl}C{VV['eq']}", E.NUM, True),
        (21, "Preço justo (R$)", "=Fair.Price", E.NUM2, True),
    ]
    tit("B14", "Lucro residual (Valuation)")
    for rr, nome, f, fmt, neg in esq:
        ws[f"B{rr}"] = nome
        ws[f"B{rr}"].font = E.fonte(nome=E.TITULO, b=neg)
        E.celula(ws, f"C{rr}", f, LINK, fmt, neg)
    fs = "FSM!"
    blocos = [
        ("Key Financials (R$ milhões)", [
            ("Margem financeira bruta", f"{fs}{{c}}{FF['mfb']}", E.NUM, True),
            ("(-) Custo de crédito", f"{fs}{{c}}{FF['cdc']}", E.NUM, False),
            ("Margem financeira líquida", f"{fs}{{c}}{FF['mfl']}", E.NUM, True),
            ("Pessoal + administrativas", f"{fs}{{c}}{FF['pes']}+{fs}{{c}}{FF['adm']}", E.NUM, False),
            ("Resultado operacional", f"{fs}{{c}}{FF['ro']}", E.NUM, True),
            ("Lucro líquido", f"{fs}{{c}}{FF['ll']}", E.NUM, True),
            ("YoY Growth", f"{fs}{{c}}{FF['ll_g']}", E.PCT, False),
        ]),
        ("Balanço e capital", [
            ("Carteira expandida", f"{fs}{{c}}{FF['cart']}", E.NUM, True),
            ("YoY Growth", f"{bu}{{c}}{BB['cart_g']}", E.PCT, False),
            ("Patrimônio líquido", f"{fs}{{c}}{FF['pl']}", E.NUM, True),
            ("RWA", f"{fs}{{c}}{FF['rwa']}", E.NUM, False),
            ("Índice de capital Nível I", f"{fs}{{c}}{FF['n1i']}", E.PCT, False),
            ("Carteira / PL (x)", f"{fs}{{c}}{FF['alav']}", E.MULT, False),
        ]),
        ("Retorno e eficiência", [
            ("ROAE", f"{fs}{{c}}{FF['roe']}", E.PCT, True),
            ("Lucro residual (lucro − Ke × PL)", f"{vl}{{c}}{VV['lr']}", E.NUM, False),
            ("Índice de eficiência", f"{fs}{{c}}{FF['efic']}", E.PCT, False),
            ("Payout", f"{fs}{{c}}{FF['payout']}", E.PCT, False),
        ]),
        ("Indicadores do setor (crédito consignado)", [
            ("NIM (MFB / carteira média)", f"{fs}{{c}}{FF['nimx']}", E.PCT, True),
            ("Custo de crédito / carteira média", f"{fs}{{c}}{FF['cor']}", E.PCT, False),
            ("NIM ajustada ao risco", f"{fs}{{c}}{FF['nimx']}-{fs}{{c}}{FF['cor']}", E.PCT, True),
            ("% da carteira em consignado privado", f"{bu}{{c}}{BB['mix']}", E.PCT, False),
            ("Mercado de consignado privado (R$ bi)", f"{bu}{{c}}{BB['mpriv']}", E.NUM, False),
            ("Participação no consignado privado", f"{bu}{{c}}{BB['sh_priv']}", E.PCT, False),
            ("Spread do consignado privado", f"{bu}{{c}}{BB['sp_priv']}", E.PCT, False),
            ("Carteira por colaborador (R$ mi)", f"{bu}{{c}}{BB['prod_c']}", E.NUM1, False),
            ("Inadimplência > 90 dias (histórico; 2026 = set/26)", f"'Histórico'!{{c}}{HH['o90']}", E.PCT, False),
        ]),
        ("Múltiplos ao preço atual", [
            ("Lucro por ação (R$)", f"{fs}{{c}}{FF['ll']}/{bu}${C26}${BB['acoes']}", E.NUM2, False),
            ("P/L (x)", f"C.Price/({fs}{{c}}{FF['ll']}/{bu}${C26}${BB['acoes']})", E.MULT, True),
            ("P/VP (x)", f"C.Price/({fs}{{c}}{FF['pl']}/{bu}${C26}${BB['acoes']})", E.MULT, True),
            ("Dividend yield", f"-{fs}{{c}}{FF['div']}/{bu}${C26}${BB['acoes']}/C.Price", E.PCT, False),
        ]),
    ]
    r = 2
    for titulo, itens in blocos:
        ws[f"A{r}"] = "*"
        c = ws[f"E{r}"]
        c.value = titulo
        c.font = E.fonte(E.BRANCO, b=True, nome=E.TITULO)
        c.fill = esc
        ws[f"F{r}"].fill = esc
        for a in ANOS:
            cc = ws[f"{SC[a]}{r}"]
            cc.value = a
            cc.font = E.fonte(E.BRANCO, b=True)
            cc.fill = esc if a in ANOS_H else claro
            cc.alignment = Alignment(horizontal="right")
            if a not in ANOS_H:
                cc.number_format = E.ANO_E
        r += 1
        for nome, f, fmt, neg in itens:
            ws[f"E{r}"] = nome
            ws[f"E{r}"].font = E.fonte(b=neg, i=nome == "YoY Growth")
            for a in ANOS:
                if "Histórico" in f and a > 2026:
                    continue
                E.celula(ws, f"{SC[a]}{r}", f'=IFERROR({f.replace("{c}", L(COL[a]))},"-")', LINK, fmt, neg)
                ws[f"{SC[a]}{r}"].alignment = Alignment(horizontal="right")
            r += 1
        r += 1
    E.texto(ws, r, "Tudo aqui é link (verde): mude as premissas na Build Up / Valuation. Anos com 'e' são projeção.", cor="595959", col=5)


# ----------------------------------------------------------------------------------------------- textos
def textos(org, info, como) -> None:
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
    ws["B12"] = "Confiança: 🟢 dado oficial/contrato · 🟡 lógica com dado parcial · 🔴 julgamento do modelo"
    ws["B12"].font = E.fonte()

    ws = info
    E.preparar(ws, E.CORES_ABA["organizacao"], {"A": 3, "B": 120})
    r = E.texto(ws, 2, "Banco Pine (PINE4) — informações e perguntas em aberto", True, sz=13) + 1
    for s in [
        "• Banco médio em transformação: era atacado (empresas); desde 2023 cresce em consignado (INSS, público e privado/Crédito do "
        "Trabalhador), que já é 72% da carteira de R$24,6 bi (set/26). Atacado R$6,8 bi, ~95% com garantia.",
        "• 3T26: lucro R$185 mi, ROAE 40,4%, NIM 15,1%, custo de crédito 6,9% a.a., over-90 3,7%, eficiência 19%, Nível I 10,1%. "
        + cita("3T26", r"Principais Informações"),
        "• Mar/26: follow-on de R$246 mi a R$11,25/ação. Securitiza INSS para liberar capital (R$3,9 bi + R$1,5 bi em out/26).",
        "• O banco não divulga margem nem perda por produto: o modelo calibra o atacado em 2022, o consignado público em 2024 (último "
        "ano sem privado) e o privado como resíduo de 2026E. Se o banco abrir esses números, troque as calibrações pelos dados.",
        "• A DFP contábil da CVM (IFRS) difere do gerencial (BRGAAP): por isso não há check contábil.",
        "",
        "Perguntas em aberto:",
        "1. Spread e perda reais do consignado privado (a calibração dá valores muito altos em 2026): confirmar na teleconferência.",
        "2. 'Outras despesas' de 2026 (−R$51 mi no 9M26): comissões de parceiros/AmigoZ? Se for custo de originação, cai quando o crescimento desacelera.",
        "3. Ritmo de securitizações (libera capital, mas tira margem do balanço): não modelado.",
        "4. Teleconferência do 3T26 não está na base; anexe a transcrição se quiser que eu use.",
    ]:
        r = E.texto(ws, r, s)

    ws = como
    E.preparar(ws, E.CORES_ABA["texto"], {"A": 3, "B": 125})
    r = E.texto(ws, 2, "Como ler este modelo — Banco Pine (PINE4)", True, sz=14)
    r = E.texto(ws, r, f"Gerado em {pd.Timestamp.today():%d/%m/%Y} pelo Comitê Vellus. Dados até o 3T26.", cor="595959") + 1
    for tit, pars in [
        ("1. Comece pela Summary", ["Resumo no formato do seu modelo da Ascenty: preço-alvo, valuation e indicadores por ano (histórico e "
                                   "projeção), incluindo os do setor: NIM, custo de crédito, participação de mercado, spread e produtividade."]),
        ("2. Como um banco de consignado ganha dinheiro", [
            "Empresta com desconto em folha/benefício e capta mais barato. Spread = taxa − custo de captação. Parte não volta (custo de "
            "crédito). Ex.: R$100 no consignado privado a ~3% a.m. (~43% a.a.) com captação de ~16% → spread ~27%; se perde ~15%, sobram ~12%."]),
        ("3. A lógica de cada linha (Build Up)", [
            "Carteira = tamanho do mercado (Banco Central) × participação do Pine. O mercado privado converge a um tamanho maduro e depois "
            "cresce com a massa salarial. Margem = spread de cada produto × carteira média. Perdas = taxa de perda de cada produto × "
            "carteira média. Pessoal = colaboradores (carteira ÷ produtividade) × custo por pessoa (IPCA + real). Toda linha mostra "
            "2022–2025 ao lado da projeção."]),
        ("4. Capital decide o dividendo (FSM)", [
            "Cada R$1 de carteira consome ~R$0,83 de RWA, e o banco quer Nível I de 10,5% do RWA. O lucro que sobra depois de financiar o "
            "crescimento vira dividendo/JCP: o payout é consequência (baixo enquanto cresce rápido, alto quando amadurece)."]),
        ("5. Valuation: lucro residual", [
            "Valor = PL + valor presente do lucro acima do custo de capital (Ke × PL). O ROE da perpetuidade é o ROE de 2035 do próprio "
            "modelo (quando tudo já convergiu), não um número escolhido."]),
        ("6. Cenários", ["Build Up, célula D2. Só têm cenário as premissas que mudam o preço-alvo em mais de ~5% (teste na aba 'O que revisar')."]),
        ("7. Glossário", [
            "NIM: margem / carteira. Custo de crédito: provisões / carteira. Over-90: atrasos > 90 dias. RWA: ativos ponderados pelo risco. "
            "Nível I: capital de melhor qualidade. Securitização: venda da carteira a um fundo. JCP: provento dedutível do IR (até TJLP × PL)."]),
    ]:
        r = E.texto(ws, r + 1, tit, True)
        for p in pars:
            ws.row_dimensions[r].height = 15 * max(1, len(p) // 115 + 1)
            r = E.texto(ws, r, p)


# ----------------------------------------------------------------------------------------------- análise
def premissas_testadas(R: dict, usar: set) -> list:
    B, V, K = R["B"], R["V"], R["K"]
    anos = [L(COL[a]) for a in range(2027, 2036)]
    bu = "Build Up"

    def k(nome):
        return [(bu, f"C{K[nome] + (1 if nome in usar else 0)}")]

    return [
        ("Prêmio de risco (Ke)", [("Valuation", f"C{V['erp']}")], 0.01, "±1 p.p.", "🔴", "Valuation · Custo de capital"),
        ("Spread maduro do consignado privado", k("spread"), 0.02, "±2 p.p.", "🔴", "Build Up · Premissas-chave"),
        ("Perda madura do consignado privado", k("perda"), 0.02, "±2 p.p.", "🔴", "Build Up · Premissas-chave"),
        ("Participação madura no privado", k("share"), 0.01, "±1 p.p.", "🔴", "Build Up · Premissas-chave"),
        ("Mercado privado maduro", k("mpriv"), 50, "±R$50 bi", "🔴", "Build Up · Premissas-chave"),
        ("Meta de Nível I", k("n1meta"), 0.01, "±1 p.p.", "🟡", "Build Up · Premissas-chave"),
        ("Despesas administrativas maduras", k("adm_lp"), 0.0025, "±0,25 p.p.", "🟡", "Build Up · Premissas-chave"),
        ("Ganho de produtividade", k("prod"), 0.02, "±2 p.p./ano", "🟡", "Build Up · Premissas-chave"),
        ("Participação em consignado público", k("sh_pub"), 0.002, "±0,2 p.p.", "🟡", "Build Up · Premissas-chave"),
        ("Outras despesas / MFB", [(bu, f"{c}{B['outr_pct']}") for c in anos], 0.02, "±2 p.p.", "🔴", "Build Up · Outras / MFB"),
        ("g na perpetuidade", [("Valuation", f"C{V['g']}")], 0.01, "±1 p.p.", "🔴", "Valuation · g"),
    ]


def analisar() -> dict:
    from vellus.modelagem.recalculo import definir, erros, perturbar, recalcular

    tmp, R = gerar(Path(tempfile.mkdtemp()) / "todos.xlsx", cenarios=set(CANDIDATOS))
    V, K = R["V"], R["K"]

    def alvo(wb):
        return float(wb["Valuation"][f"C{V['alvo']}"].value)

    base = alvo(recalcular(tmp))
    materialidade = {}
    for k in CANDIDATOS:
        res = []
        for off in (2, 3):
            wb = openpyxl.load_workbook(tmp)
            wb["Build Up"][f"C{K[k]}"].value = f"=C{K[k] + off}"
            t = Path(tempfile.mkdtemp()) / "x.xlsx"
            wb.save(t)
            res.append(alvo(recalcular(t)))
        materialidade[k] = {"upside": res[0], "downside": res[1], "faixa_pct": abs(res[0] - res[1]) / base}
    usar = {k for k, v in materialidade.items() if v["faixa_pct"] >= 0.05}

    caminho, R = gerar(Path(tempfile.mkdtemp()) / "base.xlsx", cenarios=usar)
    V, F = R["V"], R["F"]
    base_wb = recalcular(caminho)
    v = base_wb["Valuation"]
    cs = [L(COL[a]) for a in range(2027, 2036)]
    ll = [float(v[f"{c}{V['ll']}"].value) for c in cs]
    pli = [float(v[f"{c}{V['pli']}"].value) for c in cs]
    pl26, un = float(v[f"C{V['pl26']}"].value), float(v[f"C{V['un']}"].value)
    pl35 = float(base_wb["FSM"][f"{CULT}{F['pl']}"].value)
    roe, g, preco = float(v[f"C{V['roet']}"].value), float(v[f"C{V['g']}"].value), float(v[f"C{V['preco']}"].value)

    def justo(k):
        s = sum((a - k * b) / (1 + k) ** (i + 1) for i, (a, b) in enumerate(zip(ll, pli, strict=True)))
        return (pl26 + s + pl35 * (roe - k) / (k - g) / (1 + k) ** 9) / un

    lo, hi = g + 0.005, 0.80
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if justo(mid) > preco else (lo, mid)
    testes = []
    for nome, cel, d, rot, conf, onde in premissas_testadas(R, usar):
        mais, menos = perturbar(caminho, cel, d, alvo), perturbar(caminho, cel, -d, alvo)
        testes.append({"nome": nome, "delta": rot, "mais": mais, "menos": menos, "impacto": abs(mais - menos) / 2,
                       "conf": conf, "onde": onde})
    testes.sort(key=lambda t: -t["impacto"])
    b = alvo(base_wb)
    cen = {"Base Case": b}
    if usar:
        for c in ("Upside Case", "Downside Case"):
            cen[c] = definir(caminho, "Build Up", "D2", c, alvo)
    fsm, bu = base_wb["FSM"], base_wb["Build Up"]
    serie = {k: [fsm[f"{L(COL[a])}{F[k]}"].value for a in ANOS] for k in ("ll", "roe", "n1i", "payout", "nimx", "cor", "cart")}
    serie |= {k: [bu[f"{L(COL[a])}{R['B'][k]}"].value for a in ANOS] for k in ("sp_priv", "cr_priv", "sp_pub", "sp_atac", "cr_pub", "sh_priv", "mpriv", "colab")}
    return {"base": b, "preco": preco, "ke_impl": (lo + hi) / 2, "testes": testes, "cenarios": cen,
            "materialidade": materialidade, "cenarios_usados": sorted(usar), "erros": erros(base_wb),
            "justo": float(v[f"C{V['justo']}"].value), "ke": float(v[f"C{V['ke']}"].value), "roe_perp": roe, "serie": serie}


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

    def cab(r, cs):
        for j, t in enumerate(cs):
            c = ws.cell(r, 2 + j, t)
            c.font = E.fonte(E.BRANCO, b=True)
            c.fill = PatternFill("solid", fgColor=E.COR["escuro"])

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
    nomes = {"mpriv": "Mercado privado maduro", "share": "Participação madura no privado", "spread": "Spread maduro do privado",
             "perda": "Perda madura do privado"}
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
    import sys

    if "--rapido" in sys.argv:
        from vellus.modelagem.recalculo import erros, recalcular

        p, R = gerar(Path(tempfile.mkdtemp()) / "r.xlsx", cenarios=set())
        wb = recalcular(p)
        print("erros:", erros(wb))
        F, B = R["F"], R["B"]
        for aba, d, ks in (("FSM", F, ["mfb", "cdc", "pes", "adm", "ll", "roe", "n1i", "payout", "nimx", "cor"]),
                           ("Build Up", B, ["mpriv", "sh_priv", "priv", "pub", "atac", "cart", "sp_atac", "sp_pub", "sp_priv", "cr_pub", "cr_priv", "colab", "custo_p", "adm_pct", "serv_pct", "ir_ef", "ir_out", "plr_pct"])):
            for k in ks:
                print(f"{k:9}", [round(c.value, 3) if isinstance(c.value, float) else c.value for c in wb[aba][d[k]][2:16]])
        print("alvo", wb["Valuation"][f"C{R['V']['alvo']}"].value, "roe perp", wb["Valuation"][f"C{R['V']['roet']}"].value)
        sys.exit()
    res = analisar()
    final, _ = gerar(analise=res, cenarios=set(res["cenarios_usados"]))
    (PASTA / "analise.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    print(final, "erros:", res["erros"])
    print({k: res[k] for k in ("base", "justo", "preco", "ke", "ke_impl", "roe_perp", "cenarios", "cenarios_usados")})
    for k, v in res["materialidade"].items():
        print("materialidade", k, f"{v['faixa_pct']:.1%}")
    for t in res["testes"]:
        print(f"{t['nome']:40} {t['impacto']:6.2f} ({t['menos']:.2f} / {t['mais']:.2f})")
