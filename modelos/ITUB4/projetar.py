# ruff: noqa: E501, E731
"""ITUB4 — fase 2: projeção 2026–2030 e valuation (lucro residual), sobre o modelo histórico revisado pelo usuário.

Uso:
    uv run python modelos/ITUB4/projetar.py <modelo_base.xlsx> <ri_antiga.xlsx> <ri_nova.xlsx> <pasta_macro> <pasta_saida> <bba.xlsx> [summary_do_usuario.xlsx]

O modelo base é o arquivo do usuário (abas Histórico, Dados operacionais, Trimestral no layout dele). O script
acrescenta Summary, Revisão, Macro, Correlações, Build Up, FSM e Valuation, sem tocar no histórico.
Nada é versionado além deste script: as planilhas do RI e o modelo do usuário ficam fora do repositório.

Lógica (docs/modelagem/BANCOS.md + seção 0 do PADRAO_MODELO.md):
- Macro = Itaú BBA, sem cenários (o BBA publica um só e o mercado usa ele); depois de 2029 repete 2029.
- Carteira por produto = mercado (crédito do SFN, que se move com o PIB nominal — regressão 2008–2025)
  + diferencial do Itaú por produto (estratégia dita na call do 3T26).
- Margem com clientes em duas partes, como o RI divulga:
  (1) operações sensíveis a spread = saldo médio × taxa; a taxa segue o MIX da carteira (índice de spread por
      produto), porque a regressão contra o CDI deu R² ≈ 0 (o banco repassa a Selic);
  (2) capital de giro próprio = PL × taxa, e a taxa segue o CDI (regressão trimestral, R² ≈ 0,9).
- Custo do crédito = carteira média × (perda estrutural do mix + choque de ciclo pelo desemprego).
- Serviços crescem com o PIB nominal × elasticidade histórica; despesas com IPCA, volume e produtividade.
- Dividendos: tudo o que passa do CET1 de 12% é distribuído (política dita na call), com mínimo legal de 25%.
"""
from __future__ import annotations

import sys
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter as L
from openpyxl.workbook.defined_name import DefinedName

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dados_proj as D  # noqa: E402

from vellus.modelagem import estilo as E  # noqa: E402

FORMULA, SOMA, INPUT, PREMISSA, CHECK, LINK, PCT_LINHA = E.FORMULA, E.SOMA, E.INPUT, E.PREMISSA, E.CHECK, E.LINK, E.PCT_LINHA
ANOS_H = list(range(2021, 2026))
ANO_FIM = 2030  # último ano explícito: o Itaú é maduro e o ROE estabiliza em ~2030 (ver NOTAS.md)
ANOS_P = list(range(2026, ANO_FIM + 1))
ANOS = ANOS_H + ANOS_P
C = {a: L(3 + a - 2021) for a in ANOS}          # 2021 = C … 2030 = L
NC = 3 + ANO_FIM - 2021                         # índice da última coluna de ano
UC = L(NC)                                      # letra da última coluna de ano
NOTA = NC + 2                                   # coluna da nota (uma coluna estreita de folga antes)
PASTA = Path(__file__).resolve().parent
H, OP = "Histórico", "Dados operacionais"
HR = {"mcli": 7, "mmerc": 10, "serv": 15, "seg": 18, "pb": 24, "cc": 38, "sin": 42, "dnj": 45, "trib": 49,
      "com": 52, "ebt": 58, "ir": 62, "part": 65, "min": 68, "ll": 70, "pl": 93, "ativo": 83}
OR = {"cartao": 7, "pessoal": 9, "consig": 11, "veic": 13, "imob": 15, "mpme": 20, "grandes": 22, "latam": 27,
      "total": 29, "colab": 100, "div": 137, "acoes": 140, "basileia": 135, "npl": 44}
PRODUTOS = [  # chave, nome, índice de spread, perda esperada estrutural, diferencial 2027…2030 vs SFN, nota
    ("cartao", "Cartão de crédito", 2.2, 0.050, [-0.01, -0.01, 0, 0, 0, 0, 0, 0, 0],
     "Call 3T26: cresce só em média/alta renda (+16%); total +7,9% a/a. Após 2028 acompanha o mercado."),
    ("pessoal", "Crédito pessoal", 2.6, 0.065, [-0.04, -0.03, -0.02, -0.01, 0, 0, 0, 0, 0],
     "Call: perde espaço para o consignado privado (canibalização dentro do celetista)."),
    ("consig", "Consignado (público + privado)", 1.0, 0.018, [0.08, 0.06, 0.04, 0.02, 0.01, 0, 0, 0, 0],
     "Call: consignado privado +94% a/a, Itaú líder; a vantagem diminui conforme o produto amadurece."),
    ("veic", "Veículos", 1.1, 0.025, [-0.05, -0.03, -0.02, -0.01, 0, 0, 0, 0, 0],
     "Call: 'não esperem crescimento forte'; só correntistas (−3,6% a/a)."),
    ("imob", "Crédito imobiliário", 0.45, 0.0025, [0.05, 0.05, 0.04, 0.03, 0.02, 0.02, 0.01, 0.01, 0.01],
     "Call: mantém o ritmo (+15,8% a/a), funding de poupança; share de 56% entre privados."),
    ("mpme", "Micro, pequenas e médias empresas", 1.3, 0.025, [0.03, 0.02, 0.01, 0, 0, 0, 0, 0, 0],
     "Call: +15% a/a puxado por programas do governo (FGI/Pronampe), 58% garantido."),
    ("grandes", "Grandes empresas", 0.55, 0.004, [0, 0.01, 0, 0, 0, 0, 0, 0, 0],
     "Call: demanda menor em 2027, mas pode ocupar espaço do mercado de capitais."),
]
LATAM_G = [0.055] * 9


def col(a: int) -> str:
    return C[a]


def prev(a: int) -> str:
    return C[a - 1]


class Folha:
    """Escreve linhas anuais (C..Q) com registro de linhas por chave."""

    def __init__(self, ws, cor: str, titulo: str, sub: str, n_hist: int = 5) -> None:
        self.ws, self.R, self.r = ws, {}, 6
        self.grupo: int | None = None
        self.ult: int | None = None
        E.preparar(ws, cor, {"A": 1.7, "B": 52, **{L(c): 11.5 for c in range(3, NC + 1)}, L(NC + 1): 2, L(NOTA): 100}, "C5")
        ws["B1"] = titulo
        ws["B1"].font = E.fonte(b=True, sz=14)
        ws["B2"] = sub
        ws["B2"].font = E.fonte("595959", i=True)
        ws.cell(4, 1, "x")
        E.cabecalho(ws, 4, "R$ milhões", ANOS, n_hist=n_hist, col_nota=NOTA)

    def secao(self, t: str) -> None:
        self.fim()
        E.secao(self.ws, self.r, t, NOTA)
        self.r += 1
        self.grupo = self.r

    def fim(self) -> None:
        """Fecha a seção aberta: linha grossa sob a última linha com conteúdo e agrupamento (+/−) das linhas."""
        if self.ult and self.grupo and self.ult >= self.grupo:
            E.fecha_bloco(self.ws, self.ult, 2, NC)
            E.agrupar(self.ws, self.grupo, self.ult)
        self.grupo = self.ult = None

    def pula(self, n: int = 1) -> None:
        self.r += n

    def linha(self, k: str, nome: str, hist=None, proj=None, fmt=E.NUM, th=LINK, tp=FORMULA, nota="", negrito=False,
              recuo=0, anos_p=ANOS_P) -> int:
        """hist/proj: função(ano) -> valor/fórmula (ou None)."""
        r = self.r
        self.R[k] = r
        self.ult = r
        E.rotulo(self.ws, r, nome, negrito=negrito, recuo=recuo, italico=tp == PCT_LINHA)
        if hist:
            for a in ANOS_H:
                v = hist(a)
                if v is not None:
                    E.celula(self.ws, f"{col(a)}{r}", v, th, fmt, negrito)
        if proj:
            for a in anos_p:
                v = proj(a)
                if v is not None:
                    E.celula(self.ws, f"{col(a)}{r}", v, tp, fmt, negrito)
        if nota:
            E.nota(self.ws, r, NOTA, ("Projeção " + nota) if nota.startswith("=") else nota)
        self.r += 1
        return r

    def yoy(self, k: str, rot: str = "YoY Growth", base: int = 2021) -> int:
        rr = self.R[k]
        f = lambda a: (f'=IFERROR({col(a)}{rr}/{prev(a)}{rr}-1,"-")' if a > base else None)
        return self.linha(k + "_yoy", rot, f, f, E.PCT, FORMULA, PCT_LINHA, recuo=1)

    def pct(self, k: str, den: str, rot: str, sinal: str = "-") -> int:
        rn, rd = self.R[k], self.R[den]
        f = lambda a: f'=IFERROR({sinal}{col(a)}{rn}/{col(a)}{rd},"-")'
        return self.linha(k + "_pct", rot, f, f, E.PCT, FORMULA, PCT_LINHA, recuo=1)

    def premissas(self, k: str, nome: str, hist, vals: list, fmt=E.PCT, nota="", de: int = 2026) -> int:
        anos = list(range(de, ANO_FIM + 1))
        return self.linha(k, nome, hist, lambda a: vals[anos.index(a)] if a in anos else None, fmt, FORMULA,
                          PREMISSA, nota, recuo=1)


# ============================================================================================ BBA
BBA_LINHAS = {  # chave: rótulo na planilha do BBA (aba Brasil, coluna C)
    "pibn_nivel": "PIB nominal – Bilhões de reais", "pib": "Crescimento real do PIB",
    "des": "Taxa de desemprego - média do ano", "ipca": "IPCA", "selic_fim": "Selic – final do ano",
    "selic_med": "Selic – média do ano", "cdi": "CDI - acumulado no ano", "cdi_fim": "CDI - final do ano (anualizado)",
    "tjlp": "TJLP (Taxa nominal) – fim de período", "cambio": "BRL / USD – média do ano",
}
BBA_ULTIMO = 2029  # último ano com projeção na planilha do BBA; depois disso o modelo repete este ano


def ler_bba(caminho: Path) -> dict[str, dict[int, float]]:
    """Lê a aba Brasil da planilha 'Brazil long-term forecasts' do Itaú BBA (anos na linha 2, rótulos na coluna C)."""
    ws = openpyxl.load_workbook(caminho, data_only=True)["Brasil"]
    anos = {}
    for c in ws[2]:
        v = str(c.value or "").rstrip("P")
        if v.isdigit() and 2021 <= int(v) <= BBA_ULTIMO:
            anos[int(v)] = c.column
    rotulos = {str(ws.cell(r, 3).value or "").strip(): r for r in range(1, ws.max_row + 1)}
    out: dict[str, dict[int, float]] = {}
    for k, rot in BBA_LINHAS.items():
        r = rotulos[rot]
        out[k] = {a: float(ws.cell(r, c).value) for a, c in anos.items()}
    return out


# ============================================================================================ Macro
def aba_macro(wb, d: dict) -> dict:
    bba = d["bba"]
    ws = wb.create_sheet("Macro")
    F = Folha(ws, E.CORES_ABA["build"], "Itaú Unibanco (ITUB4) — Premissas macro (Itaú BBA)",
              f"Números do Itaú BBA (Brazil long-term forecasts, aba Brasil), sem cenários. Depois de {BBA_ULTIMO} repete "
              f"{BBA_ULTIMO}. Para atualizar: cole os números novos do BBA nas linhas azuis.")
    ws["B3"], ws["B2"] = ws["B2"].value, "Cenário macro usado no modelo"
    ws["B3"].font = E.fonte("595959", i=True)
    ws["B2"].font = E.fonte(b=True)
    ws["B2"].alignment = E.Alignment(horizontal="right", indent=1)
    ws["B4"] = "Indicador"
    ws["C2"] = "FONTE"
    ws["C2"].font = E.fonte(b=True)
    ws["C2"].border = E.Border(left=E.FINA, top=E.FINA, bottom=E.FINA)
    E.celula(ws, "D2", "Itaú BBA", LINK, None, True)  # a Summary do usuário lê esta célula
    ws["D2"].border = E.Border(right=E.FINA, top=E.FINA, bottom=E.FINA)
    U = col(BBA_ULTIMO)
    macro = {
        "cdi": ("CDI médio do ano", "Itaú BBA, 'CDI – acumulado no ano' (taxa que remunera o capital do banco no ano)"),
        "ipca": ("IPCA", "Itaú BBA"),
        "pib": ("PIB real", "Itaú BBA, 'Crescimento real do PIB'"),
        "des": ("Taxa de desemprego (média do ano)", "Itaú BBA"),
    }
    F.secao(f"Itaú BBA — números da planilha até {BBA_ULTIMO}; depois repete {BBA_ULTIMO}")
    F.pula()
    for k, (nome, nota) in macro.items():
        rr = F.r
        F.linha(k, nome, lambda a, k=k: bba[k][a],
                lambda a, k=k, rr=rr: bba[k][a] if a <= BBA_ULTIMO else f"=${U}{rr}",
                E.PCT, INPUT, INPUT, nota=f"{nota}; depois de {BBA_ULTIMO} repete {BBA_ULTIMO}", negrito=True)
    rn = F.r
    F.linha("pibn_nivel", "PIB nominal (R$ bilhões)", lambda a: bba["pibn_nivel"][a],
            lambda a: bba["pibn_nivel"][a] if a <= BBA_ULTIMO else f"={prev(a)}{rn}*(1+{col(a)}{rn + 4})",
            E.NUM, INPUT, INPUT, nota=f"Itaú BBA, 'PIB nominal – Bilhões de reais'; depois de {BBA_ULTIMO} cresce como {BBA_ULTIMO}")
    F.pula()
    F.secao("Derivados")
    F.pula()
    F.linha("pibn", "PIB nominal (crescimento)",
            lambda a: (f"={col(a)}{rn}/{prev(a)}{rn}-1" if a > 2021 else None),
            lambda a: f"={col(a)}{rn}/{prev(a)}{rn}-1" if a <= BBA_ULTIMO else f"=${U}{F.r}",
            E.PCT, FORMULA, FORMULA, negrito=True,
            nota=f"Nível do ano ÷ nível do ano anterior − 1; depois de {BBA_ULTIMO} repete {BBA_ULTIMO}")
    A = d["anual"]
    cg = {a: A["credito"][a] / A["credito"][a - 1] - 1 for a in ANOS_H}
    F.linha("sfn", "Crédito do sistema financeiro (crescimento)", lambda a: round(cg[a], 5),
            lambda a: f"=Correlações!$D$8+Correlações!$D$9*{col(a)}{F.R['pibn']}", E.PCT, INPUT,
            nota="Histórico: saldo total do SFN em dezembro (BCB/SGS 20539). Projeção: regressão 2008–2025 com o PIB nominal (aba Correlações)")
    F.linha("cdi_real", "Juro real (CDI ÷ IPCA)", lambda a: f"=(1+{col(a)}{F.R['cdi']})/(1+{col(a)}{F.R['ipca']})-1",
            lambda a: f"=(1+{col(a)}{F.R['cdi']})/(1+{col(a)}{F.R['ipca']})-1", E.PCT, FORMULA, PCT_LINHA,
            nota="Checagem de coerência: juro real neutro no Brasil é estimado em 5–6%")
    F.fim()
    return F.R


# ============================================================================================ Correlações
def cab_tabela(ws, r: int, c0: int, textos: list, altura: float = 30) -> None:
    """Cabeçalho de tabela: laranja da empresa, branco em negrito, quebra de linha e centralizado."""
    for j, t in enumerate(textos):
        c = ws.cell(r, c0 + j)
        if t:
            c.value = t
        c.font = E.fonte(E.BRANCO, b=True, sz=10)
        c.fill = E.PatternFill("solid", fgColor=E.COR["escuro"])
        c.alignment = E.Alignment(wrap_text=True, horizontal="left" if j == 0 else "center", vertical="center")
    ws.row_dimensions[r].height = altura


def fecha_tabela(ws, r: int, c0: int, c1: int) -> None:
    for col in range(c0, c1 + 1):
        ws.cell(r, col).border = E.BAIXO


def aba_correlacoes(wb, d: dict) -> None:
    ws = wb.create_sheet("Correlações")
    E.preparar(ws, E.CORES_ABA["build"], {"A": 3.7, "B": 44, "C": 13, "D": 13, "E": 13, "F": 13, "G": 13, "H": 13,
                                          "I": 3, "J": 110})
    ws["B1"] = "Itaú Unibanco (ITUB4) — Correlações que viram premissas"
    ws["B1"].font = E.fonte(b=True, nome=E.TITULO, sz=14)
    ws["B2"] = "Tudo em fórmula viva (INCLINAÇÃO/INTERCEPÇÃO/RQUAD sobre os dados abaixo). Se trocar um dado, a premissa muda."
    ws["B2"].font = E.fonte("595959", i=True)
    A = d["anual"]
    # ---- bloco 1: crédito do SFN × PIB nominal (anual)
    E.secao(ws, 5, "Crédito do sistema (SFN) × PIB nominal — anual 2008–2025", 10)
    cab_tabela(ws, 7, 2, ["Crédito (a/a) = intercepto + elasticidade × PIB (a/a)", "", "Valor"], 20)
    anos = list(range(2008, 2026))
    r0 = 15
    cab_tabela(ws, r0 - 1, 2, ["Ano", "Crédito SFN (a/a)", "PIB nominal (a/a)"])
    for i, a in enumerate(anos):
        r = r0 + i
        ws.cell(r, 2, str(a)).font = E.fonte()
        E.celula(ws, f"C{r}", round(A["credito"][a] / A["credito"][a - 1] - 1, 5), INPUT, E.PCT)
        E.celula(ws, f"D{r}", round(A["pib_nom"][a] / A["pib_nom"][a - 1] - 1, 5), INPUT, E.PCT)
    rf = r0 + len(anos) - 1
    for r, nome, f, fmt in [(8, "Intercepto", f"=INTERCEPT(C{r0}:C{rf},D{r0}:D{rf})", E.PCT),
                            (9, "Elasticidade ao PIB nominal (inclinação)", f"=SLOPE(C{r0}:C{rf},D{r0}:D{rf})", E.NUM2),
                            (10, "R²", f"=RSQ(C{r0}:C{rf},D{r0}:D{rf})", E.NUM2)]:
        E.rotulo(ws, r, nome)
        E.celula(ws, f"D{r}", f, FORMULA, fmt, True)
    fecha_tabela(ws, 10, 2, 4)
    fecha_tabela(ws, rf, 2, 4)
    E.nota(ws, 9, 10, "Leitura: cada 1 p.p. a mais de PIB nominal → ~1,2 p.p. a mais de crédito. Usado em Macro › Crédito do sistema.")
    E.nota(ws, 10, 10, "R² ≈ 0,5: o PIB explica metade; o resto é ciclo de crédito (2008–14 boom, 2016–17 crise). Fontes: SGS 20539 e 4382.")
    # ---- bloco 2: trimestral (RI aba NIM) × CDI × desemprego
    q0 = rf + 4
    E.secao(ws, q0, "Itaú trimestral (RI, aba NIM) × CDI e desemprego — 2T16 a 3T26", 10)
    n, cdi, des = d["nim"], d["tri"]["cdi"], d["tri"]["desemprego"]
    tris = list(n)
    stats = q0 + 2
    t0 = stats + 12
    cab = ["Trimestre", "CDI (a.a.)", "Desemprego", "Taxa cap. de giro", "Taxa sensível a spread", "Custo do crédito ÷ saldo"]
    cab_tabela(ws, t0 - 1, 2, cab, 44)
    cab_tabela(ws, stats - 1, 2, ["Regressões trimestrais (y contra x)", "", "Valor"], 20)
    for i, t in enumerate(tris):
        r = t0 + i
        x = n[t]
        ws.cell(r, 2, t).font = E.fonte()
        E.celula(ws, f"C{r}", round(cdi[t], 5), INPUT, E.PCT)
        E.celula(ws, f"D{r}", round(des[t], 5), INPUT, E.PCT)
        E.celula(ws, f"E{r}", round(x["tx_cgp"], 5), INPUT, E.PCT)
        E.celula(ws, f"F{r}", round(x["tx_sens"], 5), INPUT, E.PCT)
        E.celula(ws, f"G{r}", round(-x["cc"] * 4 / x["saldo_sens"], 5), INPUT, E.PCT)
    tf = t0 + len(tris) - 1
    fecha_tabela(ws, tf, 2, 7)
    rng = lambda c: f"{c}{t0}:{c}{tf}"
    linhas = [
        ("Capital de giro: intercepto", f"=INTERCEPT({rng('E')},{rng('C')})", E.PCT, "cgp_a"),
        ("Capital de giro: sensibilidade ao CDI", f"=SLOPE({rng('E')},{rng('C')})", E.NUM2, "cgp_b"),
        ("Capital de giro: R²", f"=RSQ({rng('E')},{rng('C')})", E.NUM2, None),
        ("Spread: sensibilidade ao CDI", f"=SLOPE({rng('F')},{rng('C')})", E.NUM2, None),
        ("Spread: R² contra o CDI", f"=RSQ({rng('F')},{rng('C')})", E.NUM2, None),
        ("Custo do crédito: sensibilidade ao desemprego", f"=SLOPE({rng('G')},{rng('D')})", E.NUM2, None),
        ("Custo do crédito: R² contra o desemprego", f"=RSQ({rng('G')},{rng('D')})", E.NUM2, None),
        ("Custo do crédito: R² contra o CDI", f"=RSQ({rng('G')},{rng('C')})", E.NUM2, None),
    ]
    notas = [
        "O capital próprio do banco fica aplicado a CDI: a taxa acompanha a Selic quase 1 a 1 (após hedge e impostos).",
        "→ usado em Build Up › Taxa do capital de giro próprio = intercepto + sensibilidade × CDI.",
        "R² ≈ 0,9: relação forte e estável. É por aqui que a Selic entra no lucro do Itaú.",
        "Quase zero: a taxa das operações de crédito NÃO segue a Selic (o banco repassa o custo de captação ao cliente).",
        "→ por isso a margem de spread é projetada pelo MIX de produtos, e não pelo CDI (CEO: 'NIM estável no ciclo').",
        "Sinal e tamanho instáveis: com a regra nova de perda esperada (Res. CMN 4.966, desde 2025) e a mudança de mix, o desemprego sozinho não explica a perda.",
        "→ por isso o custo do crédito = perda estrutural do mix + choque de ciclo (premissa de sensibilidade, ver Build Up).",
        "Também fraco: juro alto pesa com defasagem e o banco ajusta a concessão antes.",
    ]
    for i, (nome, f, fmt, _k) in enumerate(linhas):
        r = stats + i
        E.rotulo(ws, r, nome)
        E.celula(ws, f"D{r}", f, FORMULA, fmt, True)
        E.nota(ws, r, 10, notas[i])
    fecha_tabela(ws, stats + len(linhas) - 1, 2, 4)
    ws["J" + str(stats - 1)] = "Fonte: RI Itaú (aba NIM, planilhas 2016–2024 e 2024–2026), BCB/SGS 4391 e 24369"
    ws["J" + str(stats - 1)].font = E.fonte("595959", i=True, sz=10)
    # ---- bloco 3: elasticidade de serviços
    s0 = tf + 3
    E.secao(ws, s0, "Receita de serviços × PIB nominal — 2021–2025 (Histórico)", 10)
    E.rotulo(ws, s0 + 2, "Crescimento anual composto dos serviços 2021–2025")
    E.celula(ws, f"D{s0 + 2}", f"=({H}!G{HR['serv']}/{H}!C{HR['serv']})^(1/4)-1", LINK, E.PCT)
    E.rotulo(ws, s0 + 3, "Crescimento anual composto do PIB nominal 2021–2025")
    E.celula(ws, f"D{s0 + 3}", "=((1+Macro!D{pibn})*(1+Macro!E{pibn})*(1+Macro!F{pibn})*(1+Macro!G{pibn}))^(1/4)-1", LINK, E.PCT)
    E.rotulo(ws, s0 + 4, "Elasticidade dos serviços ao PIB nominal", negrito=True)
    E.celula(ws, f"D{s0 + 4}", f"=D{s0 + 2}/D{s0 + 3}", SOMA, E.NUM2)
    E.nota(ws, s0 + 4, 10, "Serviços crescem bem menos que a economia: Pix e contas digitais derrubam tarifas. "
           "→ usado em Build Up › Serviços = ano anterior × (1 + elasticidade × PIB nominal).")
    rob = robustez_correlacoes(ws, s0 + 7, A, anos, n, cdi, des, tris)
    ws.sheet_properties.tabColor = E.CORES_ABA["build"]
    return {"cgp_a": f"Correlações!$D${stats}", "cgp_b": f"Correlações!$D${stats + 1}", "elas_serv": f"Correlações!$D${s0 + 4}",
            "_fix": s0 + 3, "_rob": rob, "_cel": {"cred": "D8", "cgp": f"D{stats}"}}


def robustez_correlacoes(ws, r0: int, A: dict, anos: list, n: dict, cdi: dict, des: dict, tris: list) -> dict:
    """Bloco 4: as regressões acima são confiáveis? (calculado em Python na geração do modelo)."""
    from vellus.modelagem.estatistica import robustez

    cred = [round(A["credito"][a] / A["credito"][a - 1] - 1, 5) for a in anos]
    pibn = [round(A["pib_nom"][a] / A["pib_nom"][a - 1] - 1, 5) for a in anos]
    xc = [round(cdi[t], 5) for t in tris]
    xd = [round(des[t], 5) for t in tris]
    cgp = [round(n[t]["tx_cgp"], 5) for t in tris]
    sen = [round(n[t]["tx_sens"], 5) for t in tris]
    cc = [round(-n[t]["cc"] * 4 / n[t]["saldo_sens"], 5) for t in tris]
    regs = {
        "cred": ("Crédito SFN × PIB nominal", robustez(cred, pibn, [str(a) for a in anos], em_nivel=False),
                 "USADA em Macro › Crédito do sistema. O IC é largo e a elasticidade caiu de uma metade para a outra: "
                 "por isso o impacto dela no preço-alvo está na aba Revisão."),
        "cgp": ("Capital de giro × CDI", robustez(cgp, xc, tris),
                "USADA em Build Up › Taxa do capital de giro. Passa em todos os testes: é por aqui que a Selic entra no lucro."),
        "spr": ("Spread × CDI", robustez(sen, xc, tris),
                "NÃO usada: o spread é projetado pelo mix de produtos. O teste confirma que o CDI não explica o spread."),
        "cus": ("Custo do crédito × desemprego", robustez(cc, xd, tris),
                "NÃO usada direto: o custo = perda estrutural do mix + choque de ciclo (premissa de sensibilidade no Build Up)."),
    }
    E.secao(ws, r0, "Dá para confiar nessas regressões? Testes de robustez (calculados na geração do modelo)", 10)
    ws.cell(r0 + 1, 2, "Correlação alta engana: séries que só sobem juntas, um ano atípico ou erro autocorrelacionado "
            "fazem a regressão parecer melhor do que é. Cada linha abaixo é um teste; a coluna J explica.").font = \
        E.fonte("595959", i=True)
    h = r0 + 3
    cab_tabela(ws, h, 2, ["Teste"] + [v[0] for v in regs.values()], 44)
    P3 = "0.000"
    linhas = [
        ("Inclinação (o número que vira premissa)", lambda r: r.base.b, E.NUM2,
         "Quanto y muda para cada 1 de x. Ex.: 0,55 = taxa do capital de giro sobe 0,55 p.p. a cada 1 p.p. de CDI."),
        ("IC 95% robusto: de", lambda r: r.base.ic()[0], E.NUM2,
         "Faixa onde a inclinação verdadeira deve estar (95%). Usa erro-padrão de Newey-West, que não se ilude com"
         " erros que se repetem trimestre a trimestre."),
        ("IC 95% robusto: até", lambda r: r.base.ic()[1], E.NUM2, "Se a faixa cruza zero, não dá para afirmar nem o sinal."),
        ("p-valor robusto", lambda r: r.base.p_hac, P3,
         "Chance de achar uma inclinação assim só por acaso, se a relação fosse zero. Abaixo de 0,05 = confiável."),
        ("R²", lambda r: r.base.r2, E.NUM2, "Quanto de y o x explica. Sozinho, engana: duas séries com tendência dão R² alto"
         " sem ter nada a ver uma com a outra."),
        ("Durbin-Watson", lambda r: r.base.dw, E.NUM2,
         "≈ 2 = erros independentes. Perto de 0 = o erro de um trimestre se repete no seguinte, e o p-valor comum fica"
         " otimista demais (por isso usamos o robusto)."),
        ("Em variações: inclinação", lambda r: r.dif.b, E.NUM2,
         "Refaz a regressão com a variação de y contra a variação de x. Se a relação some aqui, era só tendência em comum"
         " (correlação espúria). Crédito × PIB já é em taxas de crescimento: o teste não se aplica."),
        ("Em variações: p-valor", lambda r: r.dif.p_hac, P3, "Abaixo de 0,10 = a relação sobrevive em variações."),
        ("Observação mais influente", lambda r: r.sem_rotulo, None,
         "O ponto que mais puxa a reta (distância de Cook). Costuma ser um ano ou trimestre atípico (pandemia, choque)."),
        ("Sem ela: inclinação", lambda r: r.sem.b, E.NUM2, "Se mudar muito ou perder significância, o resultado dependia de um ponto só."),
        ("Sem ela: p-valor", lambda r: r.sem.p_hac, P3, ""),
        ("Tirando 1 ponto por vez: menor inclinação", lambda r: r.loo_min, E.NUM2,
         "Refaz a regressão tirando cada observação, uma de cada vez. Faixa estreita = resultado estável."),
        ("Tirando 1 ponto por vez: maior inclinação", lambda r: r.loo_max, E.NUM2, ""),
        ("1ª metade da amostra: inclinação", lambda r: r.metade1.b, E.NUM2,
         "A relação de hoje é a mesma de antes? Compara a 1ª metade do período com a 2ª."),
        ("2ª metade da amostra: inclinação", lambda r: r.metade2.b, E.NUM2, ""),
        ("Diferença entre metades (desvios-padrão)", lambda r: r.z_metades, E.NUM2,
         "Acima de 2 = a relação mudou de tamanho; a média do período inteiro pode não valer para frente."),
    ]
    r = h + 1
    for nome, f, fmt, nt in linhas:
        E.rotulo(ws, r, nome)
        for j, (_n, rb, _u) in enumerate(regs.values()):
            v = f(rb)
            c = ws.cell(r, 3 + j, v if isinstance(v, str) else round(float(v), 4))
            c.font = E.fonte(b=r == h + 1)
            c.alignment = E.Alignment(horizontal="center")
            if fmt:
                c.number_format = fmt
        if nt:
            E.nota(ws, r, 10, nt)
        if (r - h) % 2 == 0:  # linhas alternadas levemente sombreadas, para o olho seguir a linha
            for col in range(2, 7):
                ws.cell(r, col).fill = E.PatternFill("solid", fgColor="F2F2F2")
        r += 1
    fecha_tabela(ws, r - 1, 2, 6)
    ws.cell(r, 2, "Períodos das metades: " + " | ".join(f"{nm}: {rb.rotulos[0]} vs {rb.rotulos[1]}"
                                                     for nm, rb, _u in regs.values())).font = E.fonte("595959", i=True, sz=9)
    r += 2
    cab_tabela(ws, r, 2, ["Regressão", "Veredito", "", "", "", ""], 20)
    ws.cell(r, 10, "Como o modelo usa").font = E.fonte(E.COR["escuro"], b=True)
    r += 1
    for nome, rb, uso in regs.values():
        v = rb.veredito
        cor, fundo = (("375623", "E2EFDA") if v == "Robusta" else ("9C0006", "FFC7CE") if v.startswith("Sem")
                      else ("7F6000", "FFEB9C"))
        ws.cell(r, 2, nome).font = E.fonte(b=True)
        for col in range(3, 7):
            ws.cell(r, col).fill = E.PatternFill("solid", fgColor=fundo)
        ws.cell(r, 3, v).font = E.fonte(cor, b=True)
        for col in range(2, 7):
            ws.cell(r, col).border = E.Border(bottom=E.FIO)
        E.nota(ws, r, 10, uso)
        ws.row_dimensions[r].height = 18
        r += 1
    return {k: v[1] for k, v in regs.items()}


# ============================================================================================ Build Up
def aba_build(wb, d: dict, M: dict, CR: dict) -> dict:
    ws = wb.create_sheet("Build Up")
    F = Folha(ws, E.CORES_ABA["build"], "Itaú Unibanco (ITUB4) — Build Up (motores da projeção)",
              "Azul com fundo amarelo = premissa (mude aqui). Cada premissa tem a lógica na coluna de nota, à direita dos anos.")
    mac = lambda k, a: f"Macro!{col(a)}${M[k]}"
    nim = d["nim"]

    def anual(campo: str, a: int, soma: bool) -> float:
        v = [nim[f"{q}T{a % 100:02d}"][campo] for q in range(1, 5)]
        return sum(v) if soma else sum(v) / 4

    # ------------------------------------------------------------------ carteira
    F.secao("Carteira de crédito por produto (saldo em dezembro) = mercado + diferencial do Itaú")
    F.pula()
    for k, nome, _s, _p, dif, nt in PRODUTOS:
        rv = F.r
        g = rv + 1
        F.linha(k, nome, lambda a, k=k: f"='{OP}'!{col(a)}{OR[k]}",
                lambda a, g=g, rv=rv: f"={prev(a)}{rv}*(1+{col(a)}{g})", negrito=False)
        F.linha(k + "_g", "Crescimento", lambda a, rv=rv: (f"={col(a)}{rv}/{prev(a)}{rv}-1" if a > 2021 else None),
                lambda a, k=k, g=g: (f"=('{OP}'!$H{OR[k]}/'{OP}'!$G{OR[k]})^(12/9)-1" if a == 2026
                                     else f"={mac('sfn', a)}+{col(a)}{g + 1}"),
                E.PCT, FORMULA, PCT_LINHA, recuo=1,
                nota="2026 = ritmo dos 9 meses (set/26 ÷ dez/25, anualizado). Depois: crédito do sistema (Macro) + diferencial abaixo")
        F.linha(k + "_dif", "Diferencial vs sistema (p.p.)",
                lambda a, g=g: (f"={col(a)}{g}-Macro!{col(a)}${M['sfn']}" if a > 2021 else None),
                lambda a, dif=dif: dif[a - 2027] if a >= 2027 else None, E.PCT, FORMULA, PREMISSA, nt, recuo=1)
        F.pula()
    rv = F.r
    F.linha("latam", "América Latina", lambda a: f"='{OP}'!{col(a)}{OR['latam']}",
            lambda a: f"={prev(a)}{rv}*(1+{col(a)}{rv + 1})")
    F.linha("latam_g", "Crescimento", lambda a: (f"={col(a)}{rv}/{prev(a)}{rv}-1" if a > 2021 else None),
            lambda a: (f"=('{OP}'!$H{OR['latam']}/'{OP}'!$G{OR['latam']})^(12/9)-1" if a == 2026 else LATAM_G[a - 2027]),
            E.PCT, FORMULA, PREMISSA, "Confiança média: PIB nominal de Chile/Uruguai/Paraguai ~5–6%; 2026 inclui a venda do varejo da Colômbia",
            recuo=1)
    F.pula()
    ks = [p[0] for p in PRODUTOS] + ["latam"]
    soma = lambda a: "=" + "+".join(f"{col(a)}{F.R[k]}" for k in ks)
    F.linha("cart", "(=) Carteira total", soma, soma, E.NUM, FORMULA, SOMA, negrito=True)
    F.yoy("cart")
    F.linha("cart_chk", "Check: soma = carteira total do RI",
            lambda a: f'=IF(ABS({col(a)}{F.R["cart"]}-\'{OP}\'!{col(a)}{OR["total"]})<5,"Ok","Error")', None, None, CHECK)
    E.checks_condicionais(ws, f"C{F.R['cart_chk']}:G{F.R['cart_chk']}")
    F.linha("cart_med", "Carteira média", lambda a: (f"=AVERAGE({prev(a)}{F.R['cart']},{col(a)}{F.R['cart']})" if a > 2021 else None),
            lambda a: f"=AVERAGE({prev(a)}{F.R['cart']},{col(a)}{F.R['cart']})", E.NUM, FORMULA, FORMULA)
    F.pula()

    # ------------------------------------------------------------------ índices por produto (tabela)
    F.secao("Índices por produto (calibrados para fechar com 2026)")
    F.pula()
    for j, t in enumerate(["Produto", "Spread", "Perda"]):
        c = ws.cell(F.r, 2 + j, t)
        c.font = E.fonte(E.BRANCO, b=True)
        c.fill = E.PatternFill("solid", fgColor=E.COR["escuro"])
        c.alignment = E.Alignment(horizontal="left" if j == 0 else "right")
    F.r += 1
    idx = {}
    for k, nome, s, p, _d, _n in PRODUTOS + [("latam", "América Latina", 0.8, 0.010, None, "")]:
        idx[k] = F.r
        E.rotulo(ws, F.r, nome, recuo=1)
        E.celula(ws, f"C{F.r}", s, PREMISSA, E.NUM2)
        E.celula(ws, f"D{F.r}", p, PREMISSA, E.PCT)
        F.r += 1
    E.nota(ws, idx["cartao"], NOTA, "Confiança baixa: Spread relativo (1,0 = consignado): proporcional às taxas médias por modalidade do BCB "
           "menos o custo de captação. Só a PROPORÇÃO entre produtos importa: o nível é calibrado em 2026.")
    E.nota(ws, idx["pessoal"], NOTA, "Confiança baixa: Perda estrutural = perda anual esperada de cada produto num ano normal "
           "(NPL 90 por segmento do RI × severidade). Também só a proporção importa: o nível é calibrado em 2026.")
    E.nota(ws, idx["consig"], NOTA, "Efeito: quando o Itaú troca cartão/pessoal por consignado/imobiliário, o spread cai E a "
           "perda cai — a NIM ajustada ao risco fica mais estável que a NIM (exatamente o que o CEO descreveu).")
    F.pula()
    mix = lambda coluna, a: ("=(" + "+".join(f"{col(a)}{F.R[k]}*$" + coluna + f"${idx[k]}" for k in ks)
                             + f")/{col(a)}{F.R['cart']}")
    F.linha("mix_s", "Índice de spread do mix (média ponderada)", lambda a: mix("C", a), lambda a: mix("C", a),
            E.NUM2, FORMULA, FORMULA, "Sobe quando a carteira vai para produtos de spread alto; cai com mix garantido")
    F.linha("mix_p", "Perda estrutural do mix (média ponderada)", lambda a: mix("D", a), lambda a: mix("D", a),
            E.PCT, FORMULA, FORMULA)
    F.pula()

    # ------------------------------------------------------------------ margem com clientes
    F.secao("Margem financeira com clientes = operações sensíveis a spread + capital de giro próprio")
    F.pula()
    q26 = [nim[f"{q}T26"] for q in (1, 2, 3)]
    r9 = {c: sum(x[c] for x in q26) / 3 for c in ("saldo_sens", "saldo_cgp")}
    r9.update({c: sum(x[c] for x in q26) for c in ("marg_sens", "marg_cgp", "cc")})
    E.texto(ws, F.r, "2026 parte do realizado 1T26–3T26 (RI, aba NIM), anualizado; 2027 em diante calibra a partir de 2026.",
            cor="595959")
    ws.cell(F.r, 2).alignment = E.Alignment(wrap_text=False)
    F.pula()
    sal = F.linha("sal_s", "Saldo médio das operações sensíveis a spread",
                  lambda a: round(anual("saldo_sens", a, False), 1), lambda a: f"={col(a)}{F.R['cart_med']}*{col(a)}{F.r + 1}",
                  E.NUM, INPUT, FORMULA, "Histórico: média dos 4 trimestres (RI, aba NIM). Projeção: carteira média × fator")
    F.linha("sal_f", "Saldo sensível ÷ carteira média", lambda a: (f"={col(a)}{sal}/{col(a)}{F.R['cart_med']}" if a > 2021 else None),
            lambda a: (f"={r9['saldo_sens']:.0f}/AVERAGE(G{F.R['cart']},'{OP}'!H{OR['total']})" if a == 2026 else f"=$H{F.r}"),
            E.PCT, FORMULA, PREMISSA,
            f"Confiança alta: 2026: saldo médio 9M26 (R$ {r9['saldo_sens'] / 1e3:,.0f} bi) ÷ carteira média dez/25–set/26. Depois mantém a "
            "estrutura de 2026 (crédito + títulos privados)", recuo=1)
    tx = F.linha("tx_s", "Taxa média das operações sensíveis a spread",
                 lambda a: round(anual("marg_sens", a, True) / anual("saldo_sens", a, False), 5),
                 lambda a: (round(r9["marg_sens"] / r9["saldo_sens"] * 4 / 3, 5) if a == 2026 else
                            f"=$H{F.r}*{col(a)}{F.R['mix_s']}/$H{F.R['mix_s']}+{col(a)}{F.r + 1}"),
                 E.PCT, INPUT, FORMULA, "Taxa de 2026 (9M26 anualizado) × (índice de spread do ano ÷ índice de 2026) + ajuste. "
                 "Não depende do CDI (R² ≈ 0, aba Correlações)")
    F.linha("tx_aj", "Ajuste de spread (repricing / concorrência)", lambda a: None,
            lambda a: {2027: 0.001, 2028: 0.0005}.get(a, 0) if a > 2026 else None, E.PCT, FORMULA, PREMISSA,
            "Confiança baixa: CEO: 'o portfólio é altamente reprecificável' e o custo de capital subiu → +10 bps em 2027 e +5 bps em 2028 "
            "(reprecificação). Zero depois.", recuo=1)
    F.linha("m_s", "Margem das operações sensíveis a spread", lambda a: round(anual("marg_sens", a, True), 1),
            lambda a: f"={col(a)}{sal}*{col(a)}{tx}", E.NUM, INPUT, FORMULA)
    F.yoy("m_s")
    F.pula()
    salc = F.linha("sal_c", "Saldo médio do capital de giro próprio", lambda a: round(anual("saldo_cgp", a, False), 1),
                   lambda a: f"=FSM!{prev(a)}{{pl}}*{col(a)}{F.r + 1}", E.NUM, INPUT, FORMULA,
                   "Projeção: PL do fim do ano anterior × fator (evita referência circular com o lucro do ano)")
    F.linha("sal_cf", "Capital de giro ÷ PL do início do ano",
            lambda a: (f"={col(a)}{salc}/{H}!{prev(a)}{HR['pl']}" if a > 2021 else None),
            lambda a: (f"={r9['saldo_cgp']:.0f}/{H}!G{HR['pl']}" if a == 2026 else f"=$H{F.r}"),
            E.PCT, FORMULA, PREMISSA, "Confiança alta: 2026: saldo médio 9M26 ÷ PL de dez/25. Depois mantém (parte do PL fica em ágio, "
            "créditos tributários e participações)", recuo=1)
    txc = F.linha("tx_c", "Taxa do capital de giro próprio", lambda a: round(anual("marg_cgp", a, True) / anual("saldo_cgp", a, False), 5),
                  lambda a: (round(r9["marg_cgp"] / r9["saldo_cgp"] * 4 / 3, 5) if a == 2026 else
                             f"={CR['cgp_a']}+{CR['cgp_b']}*{mac('cdi', a)}"), E.PCT, INPUT, FORMULA,
                  "2026: 9M26 anualizado. Depois: intercepto + sensibilidade × CDI (regressão trimestral 2016–2026, aba "
                  "Correlações). É aqui que a Selic entra no lucro")
    F.linha("m_c", "Margem do capital de giro próprio", lambda a: round(anual("marg_cgp", a, True), 1),
            lambda a: f"={col(a)}{salc}*{col(a)}{txc}", E.NUM, INPUT, FORMULA)
    F.yoy("m_c")
    F.pula()
    F.linha("mcli", "(=) Margem financeira com clientes", lambda a: f"={col(a)}{F.R['m_s']}+{col(a)}{F.R['m_c']}",
            lambda a: f"={col(a)}{F.R['m_s']}+{col(a)}{F.R['m_c']}", E.NUM, FORMULA, SOMA, negrito=True,
            nota="Guidance 2026: +5% a +9%")
    F.yoy("mcli")
    F.linha("mcli_chk", "Check: igual à DRE do Histórico",
            lambda a: (f'=IF(ABS({col(a)}{F.R["mcli"]}-{H}!{col(a)}{HR["mcli"]})<50,"Ok","Error")' if a >= 2024 else None),
            None, None, CHECK,
            nota="Só 2024–25: a planilha antiga do RI (até 2023) usa outro critério de margem (diferença de R$ 2–4 bi)")
    E.checks_condicionais(ws, f"F{F.R['mcli_chk']}:G{F.R['mcli_chk']}")
    F.linha("nim", "NIM com clientes (margem ÷ saldo médio total)",
            lambda a: f"={col(a)}{F.R['mcli']}/({col(a)}{sal}+{col(a)}{salc})",
            lambda a: f"={col(a)}{F.R['mcli']}/({col(a)}{sal}+{col(a)}{salc})", E.PCT, FORMULA, PCT_LINHA, recuo=1)
    F.pula()

    # ------------------------------------------------------------------ custo do crédito
    F.secao("Custo do crédito = carteira média × (perda estrutural do mix × calibração + choque de ciclo)")
    F.pula()
    cr = F.linha("cr", "Custo do risco (custo do crédito ÷ carteira média)",
                 lambda a: (f"=-{H}!{col(a)}{HR['cc']}/{col(a)}{F.R['cart_med']}" if a > 2021 else None),
                 lambda a: (f"={-r9['cc']:.0f}*4/3/H{F.R['cart_med']}" if a == 2026 else
                            f"={col(a)}{F.R['mix_p']}*$H{F.r + 1}+{col(a)}{F.r + 3}"), E.PCT, FORMULA, FORMULA,
                 f"2026: custo 9M26 (R$ {-r9['cc'] / 1e3:,.1f} bi) anualizado. Depois: perda do mix × calibração + choque de ciclo")
    F.linha("cal", "Calibração (custo real 2026 ÷ perda estrutural do mix 2026)", None,
            lambda a: (f"=H{cr}/H{F.R['mix_p']}" if a == 2026 else None), E.NUM2, FORMULA, FORMULA, recuo=1,
            nota="Ajusta o nível dos índices por produto ao custo efetivo do Itaú no ano mais recente")
    F.linha("sens", "Sensibilidade ao desemprego (p.p. de custo por p.p. de desemprego)", None,
            lambda a: 0.25 if a > 2026 else None, E.NUM2, FORMULA, PREMISSA,
            "Confiança baixa: A regressão não estima isso bem (aba Correlações, R² baixo). 0,25: em 2015–16 o desemprego subiu ~4 p.p. e o "
            "custo do risco do sistema subiu ~1 p.p. O Itaú hoje tem carteira mais garantida, então tende a ser menos.", recuo=1)
    F.linha("choque", "Choque de ciclo = sensibilidade × (desemprego do ano − desemprego de 2026)", None,
            lambda a: f"={col(a)}{F.r - 1}*({mac('des', a)}-Macro!$H${M['des']})" if a > 2026 else None,
            E.PCT, FORMULA, FORMULA, recuo=1)
    F.linha("cc", "(=) Custo do crédito", lambda a: f"={H}!{col(a)}{HR['cc']}",
            lambda a: f"=-{col(a)}{cr}*{col(a)}{F.R['cart_med']}", E.NUM, LINK, SOMA,
            "Guidance 2026: R$ 38,5–43,5 bi (mantido no 3T26)", negrito=True)
    F.yoy("cc")
    F.linha("nim_aj", "NIM ajustada ao risco ((margem − custo do crédito) ÷ saldo médio)",
            lambda a: f"=({col(a)}{F.R['mcli']}+{col(a)}{F.R['cc']})/({col(a)}{sal}+{col(a)}{salc})",
            lambda a: f"=({col(a)}{F.R['mcli']}+{col(a)}{F.R['cc']})/({col(a)}{sal}+{col(a)}{salc})", E.PCT, FORMULA,
            PCT_LINHA, "O indicador que o CEO diz acompanhar", recuo=1)
    F.pula()

    # ------------------------------------------------------------------ demais receitas
    F.secao("Margem com o mercado, serviços e seguros")
    F.pula()
    mm = F.linha("mmerc", "Margem financeira com o mercado (tesouraria)", lambda a: f"={H}!{col(a)}{HR['mmerc']}",
                 lambda a: f"=FSM!{prev(a)}{{pl}}*{col(a)}{F.r + 1}", E.NUM, LINK, FORMULA)
    F.linha("mm_pct", "Margem com o mercado ÷ PL do início do ano",
            lambda a: (f"={col(a)}{mm}/{H}!{prev(a)}{HR['pl']}" if a > 2021 else None),
            lambda a: 0.020 if a == 2026 else 0.017, E.PCT, FORMULA, PREMISSA,
            "Confiança alta: 2026: guidance R$ 2,5–5,5 bi; 9M26 rodou ~R$ 3 bi → ~2,0% do PL. Depois 1,7% = nível de 2025: tesouraria é "
            "retorno sobre o capital alocado às mesas, não cresce sozinha", recuo=1)
    F.pula()
    sv = F.linha("serv", "Receitas de prestação de serviços", lambda a: f"={H}!{col(a)}{HR['serv']}",
                 lambda a: f"={prev(a)}{F.r}*(1+{col(a)}{F.r + 1})", E.NUM, LINK, FORMULA)
    F.linha("serv_g", "Crescimento", lambda a: (f"={col(a)}{sv}/{prev(a)}{sv}-1" if a > 2021 else None),
            lambda a: f"={CR['elas_serv']}*{mac('pibn', a)}", E.PCT, FORMULA, FORMULA,
            "= elasticidade histórica (aba Correlações) × PIB nominal. Guidance 2026 (serviços + seguros): piso de +2%", recuo=1)
    F.pula()
    sg = F.linha("seg", "Resultado de seguros, previdência e capitalização", lambda a: f"={H}!{col(a)}{HR['seg']}",
                 lambda a: f"={prev(a)}{F.r}*(1+{col(a)}{F.r + 1})", E.NUM, LINK, FORMULA)
    F.linha("seg_g", "Crescimento", lambda a: (f"={col(a)}{sg}/{prev(a)}{sg}-1" if a > 2021 else None),
            lambda a: {2026: 0.08, 2027: 0.08, 2028: 0.07}.get(a, f"={mac('pibn', a)}+0.01"), E.PCT, FORMULA, PREMISSA,
            "Confiança média: Bancassurance ainda ganha penetração (+17% em 2025, +8% nos 9M26). Converge para PIB nominal + 1 p.p.", recuo=1)
    sn = F.linha("sin", "Despesas com sinistros", lambda a: f"={H}!{col(a)}{HR['sin']}",
                 lambda a: f"=-{col(a)}{sg}*{col(a)}{F.r + 1}", E.NUM, LINK, FORMULA)
    F.linha("sin_pct", "Sinistralidade (sinistros ÷ resultado de seguros)", lambda a: f"=-{col(a)}{sn}/{col(a)}{sg}",
            lambda a: f"=$G{F.r}", E.PCT, FORMULA, PREMISSA, "Confiança média: Nível de 2025 (carteira de riscos estável)", recuo=1)
    F.pula()

    # ------------------------------------------------------------------ despesas e impostos
    F.secao("Despesas, impostos e capital")
    F.pula()
    F.linha("dnj", "Despesas não decorrentes de juros", lambda a: f"={H}!{col(a)}{HR['dnj']}",
                 lambda a: f"={prev(a)}{F.r}*(1+{mac('ipca', a)})*(1+{col(a)}{F.r + 2}*({col(a)}{F.R['cart_yoy']}-{mac('ipca', a)}))*(1-{col(a)}{F.r + 3})",
                 E.NUM, LINK, FORMULA, "= ano anterior × (1 + IPCA) × (1 + elasticidade × crescimento real da carteira) × (1 − produtividade)")
    F.yoy("dnj")
    F.linha("dnj_el", "Elasticidade da despesa ao volume", None, lambda a: 0.3, E.NUM2, FORMULA, PREMISSA,
            "Confiança média: Parte da despesa é fixa (prédios, tecnologia); 0,3 = cada 10% de volume real a mais custa 3% de despesa", recuo=1)
    F.linha("dnj_prod", "Ganho de produtividade", None,
            lambda a: {2026: 0.025, 2027: 0.005, 2028: 0.01, 2029: 0.01}.get(a, 0.005), E.PCT, FORMULA, PREMISSA,
            "Confiança média: 2026: despesas +1,5–3% (call). 2027: pressão de salários (IPCA 6%), prédios e TI → pouco ganho. "
            "Depois: fim dos mainframes em 2028 e IA; longo prazo 0,5%/ano", recuo=1)
    F.pula()
    tb = F.linha("trib", "Despesas tributárias (ISS, PIS, Cofins)", lambda a: f"={H}!{col(a)}{HR['trib']}",
                 lambda a: f"=-FSM!{col(a)}{{pb}}*{col(a)}{F.r + 1}", E.NUM, LINK, FORMULA)
    F.linha("trib_pct", "% do produto bancário", lambda a: f"=-{col(a)}{tb}/{H}!{col(a)}{HR['pb']}",
            lambda a: f"=$G{F.r}", E.PCT, FORMULA, PREMISSA,
            "Confiança média: Alíquotas sobre receita: nível de 2025. Reforma tributária: banco não deve pagar mais (regime específico, call)", recuo=1)
    F.pula()
    F.linha("aliq", "Alíquota efetiva de IR/CS", lambda a: f"=-{H}!{col(a)}{HR['ir']}/{H}!{col(a)}{HR['ebt']}",
            lambda a: 0.285 if a == 2026 else 0.30, E.PCT, FORMULA, PREMISSA,
            "Confiança alta: 2026: guidance 28–29%. Depois 30%: 45% nominal menos o benefício do JCP (TJLP alta ajuda) — meio do range histórico")
    F.linha("min_pct", "Minoritários ÷ lucro antes dos minoritários",
            lambda a: f"=-{H}!{col(a)}{HR['min']}/({H}!{col(a)}{HR['ll']}-{H}!{col(a)}{HR['min']})", lambda a: f"=$G{F.r}",
            E.PCT, FORMULA, PREMISSA, "Confiança média: Nível de 2025")
    F.pula()
    F.linha("dens", "Ativos ponderados pelo risco ÷ carteira", None, lambda a: 0.95, E.NUM2, FORMULA, PREMISSA,
            "Confiança média: Calibrado para o CET1 de 12,7% de set/26 (RWA não vem na planilha do RI; o Pilar 3 traz o detalhe)")
    F.linha("fcap", "Capital principal ÷ PL", None, lambda a: 0.85, E.NUM2, FORMULA, PREMISSA,
            "Confiança média: PL menos ágio/intangíveis (8% do PL) e créditos tributários deduzidos (call 3T26: capital tangível = 60% do PL)")
    F.linha("cet1_alvo", "CET1 de referência para distribuir dividendos", None, lambda a: 0.12, E.PCT, FORMULA, PREMISSA,
            "Confiança alta: Call 3T26: apetite 11,5%, referência de 12% para a distribuição adicional")
    F.linha("pay_min", "Payout mínimo", None, lambda a: 0.25, E.PCT, FORMULA, PREMISSA,
            "Confiança alta: Dividendo mínimo obrigatório (estatuto/Lei das S.A.)")
    F.linha("acoes", "Ações em circulação (milhões)", lambda a: f"='{OP}'!{col(a)}{OR['acoes']}",
            lambda a: f"={prev(a)}{F.r}", E.NUM1, LINK, FORMULA, "Sem recompras projetadas (o banco prefere dividendo adicional)")
    F.fim()
    return F.R


# ============================================================================================ FSM
def aba_fsm(wb, B: dict) -> dict:
    ws = wb.create_sheet("FSM")
    F = Folha(ws, E.CORES_ABA["demonstracoes"], "Itaú Unibanco (ITUB4) — DRE, capital e retorno (histórico + projeção)",
              "Histórico = aba Histórico (DRE gerencial). Projeção = Build Up. Nada para mexer aqui.")
    bu = lambda k: (lambda a: f"='Build Up'!{col(a)}{B[k]}")
    hi = lambda k: (lambda a: f"={H}!{col(a)}{HR[k]}")
    F.secao("DRE gerencial recorrente")
    F.pula()
    F.linha("mcli", "Margem financeira com clientes", hi("mcli"), bu("mcli"))
    F.yoy("mcli")
    F.linha("mmerc", "Margem financeira com o mercado", hi("mmerc"), bu("mmerc"))
    F.linha("serv", "Receitas de prestação de serviços", hi("serv"), bu("serv"))
    F.yoy("serv")
    F.linha("seg", "Resultado de seguros, previdência e capitalização", hi("seg"), bu("seg"))
    F.linha("outros", "Outras receitas (participações, não operacional)",
            lambda a: f"={H}!{col(a)}24-{H}!{col(a)}12-{H}!{col(a)}15-{H}!{col(a)}18", lambda a: 0, tp=PREMISSA,
            nota="Zero na projeção: não recorrente")
    pb = lambda a: f"=SUM({col(a)}{F.R['mcli']},{col(a)}{F.R['mmerc']},{col(a)}{F.R['serv']},{col(a)}{F.R['seg']},{col(a)}{F.R['outros']})"
    F.linha("pb", "(=) Produto bancário", pb, pb, E.NUM, SOMA, SOMA, negrito=True)
    F.yoy("pb")
    F.linha("pb_chk", "Check: igual ao Histórico", lambda a: f'=IF(ABS({col(a)}{F.R["pb"]}-{H}!{col(a)}{HR["pb"]})<5,"Ok","Error")',
            None, None, CHECK)
    E.checks_condicionais(ws, f"C{F.R['pb_chk']}:G{F.R['pb_chk']}")
    F.pula()
    F.linha("cc", "Custo do crédito", hi("cc"), bu("cc"))
    F.pct("cc", "pb", "% do produto bancário")
    F.linha("sin", "Despesas com sinistros", hi("sin"), bu("sin"))
    F.linha("dnj", "Despesas não decorrentes de juros", hi("dnj"), bu("dnj"))
    F.yoy("dnj")
    F.linha("efic", "Índice de eficiência (despesas ÷ produto bancário)",
            lambda a: f"=-{col(a)}{F.R['dnj']}/{col(a)}{F.R['pb']}", lambda a: f"=-{col(a)}{F.R['dnj']}/{col(a)}{F.R['pb']}",
            E.PCT, FORMULA, PCT_LINHA, recuo=1)
    F.linha("trib", "Despesas tributárias e outras", lambda a: f"=SUM({H}!{col(a)}{HR['trib']},{H}!{col(a)}{HR['com']})", bu("trib"))
    ebt = lambda a: f"={col(a)}{F.R['pb']}+{col(a)}{F.R['cc']}+{col(a)}{F.R['sin']}+{col(a)}{F.R['dnj']}+{col(a)}{F.R['trib']}"
    F.linha("ebt", "(=) Resultado antes de tributos", ebt, ebt, E.NUM, SOMA, SOMA, negrito=True)
    F.yoy("ebt")
    F.linha("ir", "Imposto de renda e contribuição social", hi("ir"),
            lambda a: f"=-{col(a)}{F.R['ebt']}*'Build Up'!{col(a)}{B['aliq']}")
    F.linha("min", "Participações (minoritários e no lucro)", lambda a: f"=SUM({H}!{col(a)}{HR['min']},{H}!{col(a)}{HR['part']})",
            lambda a: f"=-({col(a)}{F.R['ebt']}+{col(a)}{F.R['ir']})*'Build Up'!{col(a)}{B['min_pct']}")
    ll = lambda a: f"={col(a)}{F.R['ebt']}+{col(a)}{F.R['ir']}+{col(a)}{F.R['min']}"
    F.linha("ll", "(=) Lucro líquido recorrente", ll, ll, E.NUM, SOMA, SOMA, negrito=True)
    F.yoy("ll")
    F.linha("ll_chk", "Check: igual ao Histórico", lambda a: f'=IF(ABS({col(a)}{F.R["ll"]}-{H}!{col(a)}{HR["ll"]})<5,"Ok","Error")',
            None, None, CHECK)
    E.checks_condicionais(ws, f"C{F.R['ll_chk']}:G{F.R['ll_chk']}")
    F.pula()
    F.secao("Patrimônio, capital e distribuição")
    F.pula()
    F.linha("cart", "Carteira de crédito (dezembro)", bu("cart"), bu("cart"))
    F.linha("rwa", "Ativos ponderados pelo risco (estimado)", None,
            lambda a: f"={col(a)}{F.R['cart']}*'Build Up'!{col(a)}{B['dens']}", nota="Carteira × densidade (Build Up)")
    F.linha("pl_ini", "PL no início do ano", lambda a: (f"={H}!{prev(a)}{HR['pl']}" if a > 2021 else None),
            lambda a: f"={prev(a)}{F.r + 4}")
    F.linha("ll2", "(+) Lucro líquido", lambda a: f"={col(a)}{F.R['ll']}", lambda a: f"={col(a)}{F.R['ll']}", recuo=1)
    F.linha("div", "(−) Dividendos e JCP (líquidos)", lambda a: f"=-'{OP}'!{col(a)}{OR['div']}",
            lambda a: (f"=-MAX('Build Up'!{col(a)}{B['pay_min']}*{col(a)}{F.R['ll']},"
                        f"{col(a)}{F.R['pl_ini']}+{col(a)}{F.R['ll']}-'Build Up'!{col(a)}{B['cet1_alvo']}*{col(a)}{F.R['rwa']}/'Build Up'!{col(a)}{B['fcap']})"),
            recuo=1, nota="Projeção: distribui tudo acima do CET1 de 12% (política da call), com mínimo de 25% do lucro")
    F.linha("aj", "(±) Outros (ajustes de avaliação, câmbio, recompras)",
            lambda a: (f"={H}!{col(a)}{HR['pl']}-{col(a)}{F.R['pl_ini']}-{col(a)}{F.R['ll']}-{col(a)}{F.R['div']}" if a > 2021 else None),
            lambda a: 0, tp=PREMISSA, recuo=1, nota="Zero na projeção")
    pl = lambda a: f"=SUM({col(a)}{F.R['pl_ini']}:{col(a)}{F.R['aj']})"
    F.linha("pl", "(=) PL no fim do ano", lambda a: f"={H}!{col(a)}{HR['pl']}", pl, E.NUM, LINK, SOMA, negrito=True)
    F.yoy("pl")
    F.linha("cet1", "CET1 estimado (capital principal ÷ RWA)", None,
            lambda a: f"={col(a)}{F.R['pl']}*'Build Up'!{col(a)}{B['fcap']}/{col(a)}{F.R['rwa']}", E.PCT, tp=FORMULA,
            nota="Real: 12,3% dez/25, 12,7% set/26 (antes do dividendo adicional anual)")
    F.linha("cet1_chk", "Check: CET1 acima do apetite de 11,5%", None,
            lambda a: f'=IF({col(a)}{F.R["cet1"]}>=0.115-0.0001,"Ok","Error")', None, tp=CHECK)
    E.checks_condicionais(ws, f"H{F.R['cet1_chk']}:{UC}{F.R['cet1_chk']}")
    F.pula()
    F.secao("Retorno e dados por ação")
    F.pula()
    roe = lambda a: f"={col(a)}{F.R['ll']}/AVERAGE({col(a)}{F.R['pl_ini']},{col(a)}{F.R['pl']})"
    F.linha("roe", "ROE (lucro ÷ PL médio)", lambda a: roe(a) if a > 2021 else None, roe, E.PCT, FORMULA, FORMULA, negrito=True,
            nota="Itaú divulgou 23,4% em 2025 (PL médio trimestral; aqui é média do início e fim do ano)")
    F.linha("payout", "Payout (dividendos ÷ lucro)", lambda a: f"=-{col(a)}{F.R['div']}/{col(a)}{F.R['ll']}",
            lambda a: f"=-{col(a)}{F.R['div']}/{col(a)}{F.R['ll']}", E.PCT, FORMULA, FORMULA)
    F.linha("cresc_sust", "Crescimento sustentável (ROE × retenção)",
            lambda a: f"={col(a)}{F.R['roe']}*(1-{col(a)}{F.R['payout']})" if a > 2021 else None,
            lambda a: f"={col(a)}{F.R['roe']}*(1-{col(a)}{F.R['payout']})", E.PCT, FORMULA, FORMULA, recuo=1,
            nota="Quanto o PL (e a carteira) pode crescer sem diluir o capital")
    F.linha("acoes", "Ações (milhões)", bu("acoes"), bu("acoes"), E.NUM1)
    F.linha("lpa", "Lucro por ação (R$)", lambda a: f"={col(a)}{F.R['ll']}/{col(a)}{F.R['acoes']}",
            lambda a: f"={col(a)}{F.R['ll']}/{col(a)}{F.R['acoes']}", E.NUM2)
    F.yoy("lpa")
    F.linha("dpa", "Dividendo por ação (R$, líquido)", lambda a: f"=-{col(a)}{F.R['div']}/{col(a)}{F.R['acoes']}",
            lambda a: f"=-{col(a)}{F.R['div']}/{col(a)}{F.R['acoes']}", E.NUM2)
    F.linha("vpa", "Valor patrimonial por ação (R$)", lambda a: f"={col(a)}{F.R['pl']}/{col(a)}{F.R['acoes']}",
            lambda a: f"={col(a)}{F.R['pl']}/{col(a)}{F.R['acoes']}", E.NUM2)
    F.linha("nim", "NIM com clientes", bu("nim"), bu("nim"), E.PCT)
    F.linha("nim_aj", "NIM ajustada ao risco", bu("nim_aj"), bu("nim_aj"), E.PCT)
    F.linha("cr", "Custo do risco", bu("cr"), bu("cr"), E.PCT)
    F.fim()
    return F.R


# ============================================================================================ Valuation
def _comentar(ws, ref: str, texto: str) -> None:
    from openpyxl.comments import Comment

    ws[ref].comment = Comment(texto, "Comitê Vellus", width=360, height=120)


def _tabela_sens(ws, r0: int, c0: int, titulo: str, eixo: str, eixo_vals: list[str], ke_vals: list[str],
                 formula) -> int:
    """Caixa de sensibilidade no estilo do modelo-exemplo: título na faixa escura, Ke nas linhas, eixo nas colunas,
    caso-base destacado em amarelo. formula(ref_ke, ref_eixo) -> fórmula da célula."""
    n = len(eixo_vals)
    c1 = c0 + n
    for cc in range(c0, c1 + 1):
        c = ws.cell(r0, cc)
        c.fill = E.PatternFill("solid", fgColor=E.COR["escuro"])
        c.font = E.fonte(E.BRANCO, b=True)
    ws.cell(r0, c0, titulo).alignment = E.Alignment(horizontal="center")
    ws.merge_cells(start_row=r0, start_column=c0, end_row=r0, end_column=c1)
    ws.cell(r0 + 1, c0, "Ke ↓").font = E.fonte(i=True)
    ws.cell(r0 + 1, c0 + 1, eixo + " →").font = E.fonte(i=True)
    for j, v in enumerate(eixo_vals):
        E.celula(ws, f"{L(c0 + 1 + j)}{r0 + 2}", v, FORMULA, E.PCT, True)
        ws.cell(r0 + 2, c0 + 1 + j).alignment = E.Alignment(horizontal="center")
    for i, kv in enumerate(ke_vals):
        r = r0 + 3 + i
        E.celula(ws, f"{L(c0)}{r}", kv, FORMULA, E.PCT, True)
        ws.cell(r, c0).alignment = E.Alignment(horizontal="center")
        for j in range(n):
            ref = f"{L(c0 + 1 + j)}{r}"
            E.celula(ws, ref, formula(f"${L(c0)}{r}", f"{L(c0 + 1 + j)}${r0 + 2}"), FORMULA, E.NUM2)
            ws[ref].alignment = E.Alignment(horizontal="center")
    meio_r, meio_c = r0 + 3 + len(ke_vals) // 2, c0 + 1 + n // 2
    for rr, cc in [(meio_r, meio_c), (meio_r, c0), (r0 + 2, meio_c)]:
        ws.cell(rr, cc).fill = E.PatternFill("solid", fgColor=E.AMARELO)
        ws.cell(rr, cc).border = E.CAIXA
    rf = r0 + 2 + len(ke_vals)
    for rr in range(r0, rf + 1):
        for cc in range(c0, c1 + 1):
            c = ws.cell(rr, cc)
            b = c.border
            c.border = E.Border(left=E.FINA if cc == c0 else b.left, right=E.FINA if cc == c1 else b.right,
                                top=E.FINA if rr == r0 else b.top, bottom=E.FINA if rr in (rf, r0 + 2) else b.bottom)
    return rf


def aba_valuation(wb, FR: dict, preco: float, data_preco: str, ntnb: tuple, beta: float) -> dict:
    ws = wb.create_sheet("Valuation")
    F = Folha(ws, E.CORES_ABA["valuation"], "Itaú Unibanco (ITUB4) — Valuation por lucro residual",
              f"Valor = PL de 2026 + valor presente do lucro acima do custo de capital (2027–{ANO_FIM}) + perpetuidade.")
    V = F.R
    PJ = range(2027, ANO_FIM + 1)
    F.secao("Lucro residual (o que o banco ganha acima do custo do capital)")
    F.pula()
    V["pli"] = F.linha("pli", "PL no início do ano", None, lambda a: f"=FSM!{col(a)}{FR['pl_ini']}", tp=LINK, anos_p=PJ)
    V["ll"] = F.linha("ll", "(+) Lucro líquido", None, lambda a: f"=FSM!{col(a)}{FR['ll']}", tp=LINK, anos_p=PJ)
    V["enc"] = F.linha("enc", "(−) Custo do capital (Ke × PL inicial)", None, lambda a: f"=-Ke*{col(a)}{V['pli']}", anos_p=PJ)
    V["lr"] = F.linha("lr", "(=) Lucro residual", None, lambda a: f"={col(a)}{V['ll']}+{col(a)}{V['enc']}", tp=SOMA,
                      negrito=True, anos_p=PJ, nota="Criação de valor do ano (o Itaú divulga a sua: R$ 15,8 bi nos 9M26)")
    V["roe_ano"] = F.linha("roe_ano", "ROE sobre o PL inicial", None,
                           lambda a: f"={col(a)}{V['ll']}/{col(a)}{V['pli']}", E.PCT, tp=PCT_LINHA, recuo=1, anos_p=PJ,
                           nota="Lucro residual é positivo enquanto este ROE ficar acima do Ke")
    F.pula()
    V["per"] = F.linha("per", "Período (anos desde 31/12/2026)", None, lambda a: a - 2026, fmt="0", anos_p=PJ)
    V["vp"] = F.linha("vp", "(=) VP do lucro residual", None, lambda a: f"={col(a)}{V['lr']}/(1+Ke)^{col(a)}{V['per']}",
                      tp=SOMA, negrito=True, anos_p=PJ)
    F.fim()

    r0 = F.r + 2
    ws.cell(r0, 1, "x")
    cap = E.caixa(ws, r0, 2, "Custo de capital (CAPM)", [
        ("ntnb", "NTN-B 2035 (juro real)", ntnb[0], INPUT, E.PCT, False),
        ("ipca", "(×) Inflação de longo prazo", f"=Macro!{UC}{{ipca}}", LINK, E.PCT, False),
        ("rf", "(=) Taxa livre de risco nominal", None, FORMULA, E.PCT, False),
        ("beta_m", "Beta medido (2 anos, semanal)", round(beta, 2), INPUT, E.NUM2, False),
        ("beta", "Beta ajustado (Blume)", None, PREMISSA, E.NUM2, False),
        ("erp", "Prêmio de risco de ações", 0.03, PREMISSA, E.PCT, False),
        ("ke", "(=) Ke", None, SOMA, E.PCT, True),
        ("ke_itau", "Custo de capital do próprio Itaú", 0.1525, INPUT, E.PCT, False),
    ])
    V.update(cap)
    E.celula(ws, f"C{V['rf']}", f"=(1+C{V['ntnb']})*(1+C{V['ipca']})-1", FORMULA, E.PCT)
    E.celula(ws, f"C{V['beta']}", f"=2/3*C{V['beta_m']}+1/3", PREMISSA, E.NUM2)
    E.celula(ws, f"C{V['ke']}", f"=C{V['rf']}+C{V['beta']}*C{V['erp']}", SOMA, E.PCT, True)
    for k, t in [("ntnb", f"Confiança alta: Tesouro Direto, taxa de compra de {ntnb[1]}"), ("ipca", f"Macro (Itaú BBA), {ANO_FIM}"),
                 ("beta_m", "Confiança alta: Cotações da B3 no armazém, contra o Ibovespa"),
                 ("beta", "Confiança média: Ajuste de Blume: 2/3 × medido + 1/3 × 1 (betas tendem a voltar para 1)"),
                 ("erp", "Confiança baixa: A NTN-B já embute o risco-Brasil: prêmio de 3% (faixa usual 3–5%). Mesmo critério do BPAC11"),
                 ("ke_itau", "Confiança alta: Fato relevante de nov/26: só para comparar, não entra na conta")]:
        _comentar(ws, f"C{V[k]}", t)

    r1 = V["ke_itau"] + 3
    ws.cell(r1, 1, "x")
    val = E.caixa(ws, r1, 2, "Lucro residual → preço-alvo", [
        ("g", "Crescimento na perpetuidade (g)", f"=(1+Macro!{UC}{{ipca}})*(1+Macro!{UC}{{pib}})-1", LINK, E.PCT, False),
        ("roelp", "ROE de longo prazo", f"=FSM!{UC}{FR['roe']}", PREMISSA, E.PCT, False),
        ("pl26", "PL em 31/12/2026e", f"=FSM!H{FR['pl']}", LINK, E.NUM, False),
        ("svp", f"(+) VP lucros residuais 2027–{ANO_FIM % 100}", None, FORMULA, E.NUM, False),
        ("tv", "(+) VP da perpetuidade", None, FORMULA, E.NUM, False),
        ("eq", "(=) Valor do equity", None, SOMA, E.NUM, True),
        ("un", "Ações (milhões)", f"=FSM!H{FR['acoes']}", LINK, E.NUM1, False),
        ("justo", "Preço justo (31/12/2026)", None, SOMA, E.NUM2, False),
        ("alvo", "Preço-alvo (dez/2027)", None, SOMA, E.NUM2, True),
        ("preco", f"Preço atual ({data_preco})", preco, INPUT, E.NUM2, False),
        ("up", "Upside", "=T.Price/C.Price-1", FORMULA, E.PCT, True),
    ])
    V.update(val)
    E.celula(ws, f"C{V['svp']}", f"=SUM(I{V['vp']}:{UC}{V['vp']})", FORMULA, E.NUM)
    E.celula(ws, f"C{V['tv']}", f"=FSM!{UC}{FR['pl']}*(C{V['roelp']}-Ke)/(Ke-C{V['g']})/(1+Ke)^{UC}{V['per']}", FORMULA, E.NUM)
    E.celula(ws, f"C{V['eq']}", f"=SUM(C{V['pl26']}:C{V['tv']})", SOMA, E.NUM, True)
    E.celula(ws, f"C{V['justo']}", f"=C{V['eq']}/C{V['un']}", SOMA, E.NUM2)
    E.celula(ws, f"C{V['alvo']}", f"=C{V['justo']}*(1+Ke)-FSM!I{FR['dpa']}", SOMA, E.NUM2, True)
    for k, t in [("g", f"(1 + IPCA LP) × (1 + PIB LP) − 1: o lucro residual cresce com a economia nominal depois de {ANO_FIM}"),
                 ("roelp", f"Confiança baixa: Padrão = ROE projetado de {ANO_FIM} (sai dos motores). Pode digitar um número. Crédito rende ~15% e "
                           "serviços/seguros ~48% (call 3T26)"),
                 ("tv", f"Lucro residual de {ANO_FIM + 1} = PL {ANO_FIM} × (ROE LP − Ke), crescendo a g para sempre"),
                 ("alvo", "Preço justo corrigido pelo Ke por um ano, menos os dividendos pagos em 2027"),
                 ("preco", "Confiança alta: B3, último fechamento no armazém do Comitê")]:
        _comentar(ws, f"C{V[k]}", t)

    r2 = V["up"] + 3
    ws.cell(r2, 1, "x")
    coe = E.caixa(ws, r2, 2, "Checagens de coerência", [
        ("pvp_j", "P/VP justificado ((ROE − g) ÷ (Ke − g))", f"=(C{V['roelp']}-C{V['g']})/(Ke-C{V['g']})", FORMULA, E.MULT, False),
        ("pvp_i", "P/VP implícito no preço justo", f"=C{V['eq']}/C{V['pl26']}", FORMULA, E.MULT, False),
        ("pvp_a", "P/VP atual (sobre 2026e)", f"=C.Price/FSM!H{FR['vpa']}", FORMULA, E.MULT, False),
        ("ke_impl", "Ke implícito (macro Ke_Seek)", None, INPUT, E.PCT, True),
        ("chk", "Check: Ke > g + 2 p.p.", f'=IF(Ke>C{V["g"]}+0.02,"Ok","Error")', CHECK, None, False),
    ])
    V.update(coe)
    _comentar(ws, f"C{V['ke_impl']}", "Ke que faz o preço justo = preço atual (Atingir Meta, como no modelo da T&F). "
                                      "Mudou premissa? Rode a macro Ke_Seek (Alt+F8), instalada uma vez na Pasta Pessoal "
                                      "de Macros: docs/modelagem/macros/Ke_Seek.bas no repositório.")
    E.checks_condicionais(ws, f"C{V['chk']}:C{V['chk']}")

    # ---- lado direito: sensibilidades e múltiplos
    def rim(ref_ke: str, ref_g: str, ref_roe: str) -> str:
        return (f"=($C${V['pl26']}+SUMPRODUCT(($I${V['ll']}:${UC}${V['ll']}-{ref_ke}*$I${V['pli']}:${UC}${V['pli']})"
                f"/(1+{ref_ke})^$I${V['per']}:${UC}${V['per']})+FSM!${UC}${FR['pl']}*({ref_roe}-{ref_ke})/({ref_ke}-{ref_g})"
                f"/(1+{ref_ke})^${UC}${V['per']})/$C${V['un']}")

    kes = [f"=Ke+({d})" for d in (-0.02, -0.01, 0, 0.01, 0.02)]
    fim_s1 = _tabela_sens(ws, r0, 6, "Sensibilidade — preço justo (R$): Ke × g", "g",
                          [f"=$C${V['g']}+({d})" for d in (-0.01, -0.005, 0, 0.005, 0.01)], kes,
                          lambda k, e: rim(k, e, f"$C${V['roelp']}"))
    fim_s2 = _tabela_sens(ws, fim_s1 + 2, 6, "Sensibilidade — preço justo (R$): Ke × ROE de longo prazo", "ROE LP",
                 [f"=$C${V['roelp']}+({d})" for d in (-0.04, -0.02, 0, 0.02, 0.04)], kes,
                 lambda k, e: rim(k, f"$C${V['g']}", e))
    # múltiplos (preço atual) em caixa, abaixo das sensibilidades
    m0, c0 = fim_s2 + 2, 6
    cab = ["Múltiplos", "2026e", "2027e", "2028e"]
    for j, t in enumerate(cab):
        c = ws.cell(m0, c0 + j, t)
        c.fill = E.PatternFill("solid", fgColor=E.COR["escuro"])
        c.font = E.fonte(E.BRANCO, b=True)
        c.alignment = E.Alignment(horizontal="left" if j == 0 else "center")
    itens = [("P/L", lambda c: f"=C.Price/FSM!{c}{FR['lpa']}", E.MULT, True),
             ("P/VP", lambda c: f"=C.Price/FSM!{c}{FR['vpa']}", E.MULT, False),
             ("Div. yield", lambda c: f"=FSM!{c}{FR['dpa']}/C.Price", E.PCT, False),
             ("ROE", lambda c: f"=FSM!{c}{FR['roe']}", E.PCT, True),
             ("Payout", lambda c: f"=FSM!{c}{FR['payout']}", E.PCT, False),
             ("CET1", lambda c: f"=FSM!{c}{FR['cet1']}", E.PCT, False)]
    for i, (nome, f, fmt, dest) in enumerate(itens):
        r = m0 + 1 + i
        ws.cell(r, c0, nome).font = E.fonte(b=dest)
        for j, cc in enumerate(["H", "I", "J"]):
            E.celula(ws, f"{L(c0 + 1 + j)}{r}", f(cc), FORMULA, fmt, dest)
            ws.cell(r, c0 + 1 + j).alignment = E.Alignment(horizontal="center")
    mf = m0 + len(itens)
    for rr in range(m0, mf + 1):
        for cc in range(c0, c0 + 4):
            c = ws.cell(rr, cc)
            b = c.border
            c.border = E.Border(left=E.FINA if cc == c0 else b.left, right=E.FINA if cc == c0 + 3 else b.right,
                                top=E.FINA if rr == m0 else b.top, bottom=E.FINA if rr == mf else b.bottom)
    for nome, ref in [("Ke", f"'Valuation'!$C${V['ke']}"), ("T.Price", f"'Valuation'!$C${V['alvo']}"),
                      ("Ke.Impl", f"'Valuation'!$C${V['ke_impl']}"),
                      ("C.Price", f"'Valuation'!$C${V['preco']}"), ("Fair.Price", f"'Valuation'!$C${V['justo']}")]:
        if nome in wb.defined_names:
            del wb.defined_names[nome]
        wb.defined_names[nome] = DefinedName(nome, attr_text=ref)
    return V


# ============================================================================================ Summary
def aba_summary(wb, FR: dict, V: dict, B: dict, hoje: str) -> None:
    ws = wb.create_sheet("Summary", 0)
    E.preparar(ws, E.CORES_ABA["organizacao"], {"A": 1.7, "B": 30, "C": 13, "D": 3, "E": 34,
                                                **{L(c): 11.5 for c in range(6, 14)}})
    ws["B2"] = "Itaú Unibanco (ITUB4)"
    ws["B2"].font = E.fonte(b=True, sz=16)
    ws["B3"] = "Banco · valuation por lucro residual · R$ milhões"
    ws["B3"].font = E.fonte("595959", i=True)
    rec = E.caixa(ws, 5, 2, "Recomendação", [
        ("dt", "Última atualização", hoje, INPUT, None, False),
        ("cen", "Macro", "=Macro!D2", LINK, None, False),
        ("alvo", "Preço-alvo dez/27 (R$)", "=T.Price", LINK, E.NUM2, True),
        ("justo", "Preço justo hoje (R$)", "=Fair.Price", LINK, E.NUM2, False),
        ("preco", "Preço atual (R$)", "=C.Price", LINK, E.NUM2, False),
        ("up", "Upside", "=T.Price/C.Price-1", LINK, E.PCT, True),
        ("ke", "Ke (CAPM)", "=Ke", LINK, E.PCT, False),
        ("kei", "Ke implícito", "=Ke.Impl", LINK, E.PCT, False),
        ("roe", "ROE de longo prazo", f"=Valuation!C{V['roelp']}", LINK, E.PCT, False),
    ])
    for k in ("dt", "cen"):
        ws[f"C{rec[k]}"].alignment = E.Alignment(horizontal="right")
    r = rec["roe"] + 2
    E.caixa(ws, r, 2, "Mercado", [
        ("vm", "Valor de mercado (R$ mi)", f"=C.Price*FSM!H{FR['acoes']}", FORMULA, E.NUM, False),
        ("pvp", "P/VP 2026e", f"=C.Price/FSM!H{FR['vpa']}", FORMULA, E.MULT, False),
        ("pl", "P/L 2027e", f"=C.Price/FSM!I{FR['lpa']}", FORMULA, E.MULT, False),
        ("dy", "Dividend yield 2027e", f"=FSM!I{FR['dpa']}/C.Price", FORMULA, E.PCT, False),
    ])
    r += 7
    E.caixa(ws, r, 2, "Valuation (R$ mi)", [
        ("pl26", "PL 2026e", f"=Valuation!C{V['pl26']}", LINK, E.NUM, False),
        ("svp", f"(+) VP lucro residual 2027–{ANO_FIM % 100}", f"=Valuation!C{V['svp']}", LINK, E.NUM, False),
        ("tv", "(+) VP perpetuidade", f"=Valuation!C{V['tv']}", LINK, E.NUM, False),
        ("eq", "(=) Valor do equity", f"=Valuation!C{V['eq']}", LINK, E.NUM, True),
    ])
    anos = list(range(2023, 2031))
    cols = {a: L(6 + i) for i, a in enumerate(anos)}
    blocos = [
        ("DRE (R$ mi)", [("Margem com clientes", "mcli", E.NUM, False), ("Produto bancário", "pb", E.NUM, True),
                         ("Custo do crédito", "cc", E.NUM, False), ("Despesas não juros", "dnj", E.NUM, False),
                         ("Lucro líquido recorrente", "ll", E.NUM, True), ("Crescimento do lucro", "ll_yoy", E.PCT, False)]),
        ("Balanço e capital", [("Carteira de crédito", "cart", E.NUM, False), ("Patrimônio líquido", "pl", E.NUM, False),
                               ("CET1 estimado", "cet1", E.PCT, False)]),
        ("Retorno e eficiência", [("ROE", "roe", E.PCT, True), ("Índice de eficiência", "efic", E.PCT, False),
                                  ("Payout", "payout", E.PCT, False)]),
        ("Indicadores de banco", [("NIM com clientes", "nim", E.PCT, False), ("NIM ajustada ao risco", "nim_aj", E.PCT, False),
                                  ("Custo do risco", "cr", E.PCT, False)]),
        ("Por ação e múltiplos", [("LPA (R$)", "lpa", E.NUM2, False), ("DPA (R$)", "dpa", E.NUM2, False),
                                  ("VPA (R$)", "vpa", E.NUM2, False), ("P/L", "pl_mult", E.MULT, True),
                                  ("P/VP", "pvp_mult", E.MULT, False), ("Dividend yield", "dy", E.PCT, False)]),
    ]
    r = 5
    for titulo, itens in blocos:
        c = ws.cell(r, 5, titulo)
        c.font = E.fonte(E.BRANCO, b=True)
        c.fill = E.PatternFill("solid", fgColor=E.COR["escuro"])
        for a in anos:
            c = ws.cell(r, 6 + anos.index(a), a)
            c.font = E.fonte(E.BRANCO, b=True)
            c.fill = E.PatternFill("solid", fgColor=E.COR["claro"] if a >= 2026 else E.COR["escuro"])
            c.alignment = E.Alignment(horizontal="right")
            if a >= 2026:
                c.number_format = E.ANO_E
        r += 1
        for nome, k, fmt, dest in itens:
            ws.cell(r, 5, nome).font = E.fonte(b=dest, i=fmt == E.PCT and not dest and k.endswith("yoy"))
            for a in anos:
                c = col(a)
                f = {"pl_mult": f"=C.Price/FSM!{c}{FR['lpa']}", "pvp_mult": f"=C.Price/FSM!{c}{FR['vpa']}",
                     "dy": f"=FSM!{c}{FR['dpa']}/C.Price"}.get(k, f'=IF(ISBLANK(FSM!{c}{FR.get(k, 0)}),"–",FSM!{c}{FR.get(k, 0)})')
                E.celula(ws, f"{cols[a]}{r}", f, LINK, fmt, dest)
            r += 1
        E.fecha_bloco(ws, r - 1, 5, 13)
        r += 1


def summary_usuario(ws) -> None:
    """Na Summary que o usuário montou: põe 'Ke implícito' logo abaixo de 'Ke (CAPM)', descendo só o bloco B:C
    (as tabelas da direita ficam onde estão). Idempotente."""
    from copy import copy

    rke = next((r for r in range(1, ws.max_row + 1) if ws.cell(r, 2).value == "Ke (CAPM)"), None)
    if rke is None or ws.cell(rke + 1, 2).value == "Ke implícito":
        return
    fim = max(r for r in range(1, ws.max_row + 1) if ws.cell(r, 2).value is not None or ws.cell(r, 3).value is not None)
    mescladas = [m for m in ws.merged_cells.ranges if m.min_col >= 2 and m.max_col <= 3 and m.min_row > rke]
    for m in mescladas:
        ws.unmerge_cells(str(m))
    ws.move_range(f"B{rke + 1}:C{fim}", rows=1)
    for m in mescladas:
        ws.merge_cells(start_row=m.min_row + 1, start_column=m.min_col, end_row=m.max_row + 1, end_column=m.max_col)
    for c, v in ((2, "Ke implícito"), (3, "=Ke.Impl")):
        o, n = ws.cell(rke, c), ws.cell(rke + 1, c)
        n.value = v
        n.font, n.fill, n.border = copy(o.font), copy(o.fill), copy(o.border)
        n.alignment, n.number_format = copy(o.alignment), o.number_format


# ============================================================================================ Revisão
def _faixa(ws, r: int, cab: list[str], c0: int = 2) -> None:
    for j, t in enumerate(cab):
        c = ws.cell(r, c0 + j, t)
        c.font = E.fonte(E.BRANCO, b=True)
        c.fill = E.PatternFill("solid", fgColor=E.COR["escuro"])
        c.alignment = E.Alignment(wrap_text=True, vertical="center")


def aba_revisao(wb, M: dict, B: dict, FR: dict, V: dict, analise: dict | None) -> None:
    """Uma aba só para revisar: (1) as premissas que mais mexem no preço-alvo, medidas recalculando a planilha;
    (2) o roteiro na ordem em que o modelo é calculado (cada passo só usa os anteriores), com checklist."""
    ws = wb.create_sheet("Revisão", 1)
    E.preparar(ws, E.CORES_ABA["texto"], {"A": 1.7, "B": 5, "C": 16, "D": 52, "E": 52, "F": 62, "G": 16, "H": 12, "I": 45})
    ws["B1"] = "Revisão do modelo — o que mais mexe no preço e o passo a passo"
    ws["B1"].font = E.fonte(b=True, sz=14)
    ws["B2"] = ("Comece pelas premissas do topo da primeira tabela (confiança baixa = mais incerta). Depois siga o roteiro: clique em 'Onde', "
                "confira a conta de 2027e, marque 'S' e anote o que quer mudar. Ctrl+[ mostra de onde vem a fórmula.")
    ws["B2"].font = E.fonte("595959", i=True)
    r = 4
    if analise:
        ws.cell(r, 1, "x")
        E.secao(ws, r, "Premissas que mais mexem no preço-alvo (testadas recalculando a planilha inteira)", 9)
        r += 1
        _faixa(ws, r, ["Nº", "Confiança", "Premissa", "Onde mudar", "Teste → preço-alvo (pior a melhor)", "Impacto (R$)"])
        for i, t in enumerate(analise["testes"]):
            r += 1
            lo, hi = sorted([t["mais"], t["menos"]])
            ws.cell(r, 2, i + 1).font = E.fonte(b=True)
            ws.cell(r, 3, {"🟢": "Alta", "🟡": "Média", "🔴": "Baixa"}.get(t["conf"], t["conf"])).font = E.fonte()
            ws.cell(r, 4, t["nome"]).font = E.fonte(b=i < 3)
            ws.cell(r, 5, t["onde"]).font = E.fonte("595959", i=True)
            br = lambda x: f"{x:.2f}".replace(".", ",")
            ws.cell(r, 6, f"{t['delta']} → R$ {br(lo)} a R$ {br(hi)}").font = E.fonte()
            E.celula(ws, f"G{r}", round(t["impacto"], 2), INPUT, E.NUM2, i < 3)
        E.fecha_bloco(ws, r, 2, 7)
        r += 1
        ws.cell(r, 2, "Impacto = metade da distância entre os dois testes, em R$ por ação. Calculado na geração do modelo.").font = \
            E.fonte("595959", i=True)
        r += 3
    ws.cell(r, 1, "x")
    E.secao(ws, r, "Roteiro — siga na ordem (cada passo só depende dos anteriores)", 9)
    r0 = r + 1
    C27 = col(2027)
    bu = lambda k: ("Build Up", B[k])
    passos = [
        ("Macro", ("Macro", M["cdi"]), "Números do Itaú BBA (CDI, IPCA, PIB, desemprego, PIB nominal), sem cenários.",
         "Bater 2 ou 3 números com a planilha original do BBA. 2030 repete 2029.", f"=Macro!{C27}{M['cdi']}", E.PCT),
        ("Macro", ("Macro", M["des"]), "Desemprego — é o que mais mexe no preço (via custo do crédito).",
         "BBA vai a 7,3% em 2029 e o modelo repete 7,3% para sempre. Pergunta: é um pico de ciclo ou o novo normal?",
         f"=Macro!{C27}{M['des']}", E.PCT),
        ("Macro", ("Macro", M["sfn"]), "Crescimento do crédito do sistema = 0,89% + 1,25 × PIB nominal.",
         "PIB nominal 2027 (linha acima) × 1,2466 + 0,0089.", f"=Macro!{C27}{M['sfn']}", E.PCT),
        ("Correlações", ("Correlações", 8), "Regressões que viram premissas (crédito × PIB, capital de giro × CDI, serviços).",
         "Olhar os dados de cada regressão: algum ano atípico distorce? R² baixo = premissa fraca.", "=Correlações!D9", E.NUM2),
        ("Carteira", bu("cartao"), "Cada produto = ano anterior × (1 + crédito do sistema + diferencial do Itaú).",
         "Consignado 2027: crédito do sistema + 8 p.p. Diferenciais batem com a call? Zeram com o tempo?",
         f"='Build Up'!{C27}{B['consig_g']}", E.PCT),
        ("Carteira", bu("cart"), "Carteira total e carteira média (base da margem e do custo).",
         "Check 'Ok' em 2021–25. Carteira média = média de dez do ano anterior e dez do ano.", f"='Build Up'!{C27}{B['cart_yoy']}", E.PCT),
        ("Carteira", bu("mix_s"), "Índices de spread e de perda por produto (tabela acima) → média ponderada pelo mix.",
         "A ordem dos produtos faz sentido? O índice deve cair devagar (mix mais garantido).", f"='Build Up'!{C27}{B['mix_s']}", E.NUM2),
        ("Margem", bu("tx_s"), "Taxa das operações sensíveis a spread (não depende da Selic).",
         "Taxa 2026 × (índice do mix 2027 ÷ índice 2026) + ajuste de spread (linha de baixo).", f"='Build Up'!{C27}{B['tx_s']}", E.PCT),
        ("Margem", bu("tx_c"), "Taxa do capital de giro próprio = 2,84% + 0,555 × CDI (onde a Selic entra).",
         "0,0284 + 0,5554 × CDI 2027 (Macro). Cai quando a Selic cai.", f"='Build Up'!{C27}{B['tx_c']}", E.PCT),
        ("Margem", bu("mcli"), "Margem com clientes = saldo × taxa das duas partes.",
         "2026e dentro do guidance (+5% a +9%)? NIM (linhas abaixo) estável ou caindo devagar?", f"='Build Up'!{C27}{B['mcli_yoy']}", E.PCT),
        ("Crédito", bu("cr"), "Custo do risco = perda do mix × calibração + choque de desemprego.",
         "Perda do mix 2027 × calibração (2026) + 0,25 × (desemprego 2027 − desemprego 2026). 2026e no guidance (R$ 38,5–43,5 bi)?",
         f"='Build Up'!{C27}{B['cr']}", E.PCT),
        ("Crédito", bu("sens"), "Confiança baixa: Sensibilidade do custo ao desemprego (0,25). Premissa nº 1 em impacto.",
         "Sem regressão boa: 0,25 vem de 2015–16 (desemprego +4 p.p. → custo +1 p.p.). Testar 0,15 e 0,35.",
         f"='Build Up'!{C27}{B['sens']}", E.NUM2),
        ("Receitas", bu("mmerc"), "Tesouraria = 1,7% do PL do início do ano.", "2026e entre R$ 2,5 e 5,5 bi (guidance)?",
         f"='Build Up'!{C27}{B['mmerc']}", E.NUM),
        ("Receitas", bu("serv_g"), "Serviços crescem 0,30 × PIB nominal (Pix e tarifas zeradas).",
         "0,30 × PIB nominal 2027. Pode ser ainda menor?", f"='Build Up'!{C27}{B['serv_g']}", E.PCT),
        ("Receitas", bu("seg_g"), "Seguros: +8% em 2026–27, depois PIB nominal + 1 p.p.; sinistralidade fixa.",
         "Bancassurance ainda ganhando penetração?", f"='Build Up'!{C27}{B['seg_g']}", E.PCT),
        ("Despesas", bu("dnj"), "Despesas = ano anterior × (1 + IPCA) × (1 + 0,3 × crescimento real da carteira) × (1 − produtividade).",
         "Refazer a conta de 2027. 2026e entre +1,5% e +5,5% (guidance)? Eficiência caindo devagar (FSM)?",
         f"='Build Up'!{C27}{B['dnj_yoy']}", E.PCT),
        ("Despesas", bu("aliq"), "Tributárias (% do produto bancário), IR (28,5% em 2026, 30% depois) e minoritários.",
         "IR 2026 entre 28% e 29% (guidance).", f"='Build Up'!{C27}{B['aliq']}", E.PCT),
        ("Capital", bu("dens"), "RWA ÷ carteira (0,95), capital ÷ PL (0,85), CET1 de 12% e payout mínimo.",
         "Atenção: Ponto fraco: fatores fixos calibrados no CET1 de 12,7% de set/26. Trocar pelo Pilar 3 se tiver.",
         f"='Build Up'!{C27}{B['dens']}", E.NUM2),
        ("DRE", ("FSM", FR["ll"]), "DRE: só soma o que veio da Build Up (nada para mexer aqui).",
         "Checks 'Ok' no histórico. O lucro de 2027 faz sentido para você?", f"=FSM!{C27}{FR['ll']}", E.NUM),
        ("DRE", ("FSM", FR["div"]), "Dividendos = tudo o que passa do CET1 de 12% (mínimo 25% do lucro).",
         "PL inicial + lucro − 12% × RWA ÷ 0,85. CET1 fica em 12% e o check 'Ok'?", f"=FSM!{C27}{FR['div']}", E.NUM),
        ("DRE", ("FSM", FR["roe"]), "ROE, payout, LPA, DPA e crescimento sustentável.",
         "ROE converge para onde? Crescimento sustentável ≈ crescimento da carteira?", f"=FSM!{C27}{FR['roe']}", E.PCT),
        ("Valuation", ("Valuation", V["lr"]), "Lucro residual = lucro − Ke × PL do início do ano.",
         "Lucro 2027 − Ke × PL inicial. ROE (linha abaixo) sempre acima do Ke?", f"=Valuation!{C27}{V['lr']}", E.NUM),
        ("Valuation", ("Valuation", V["ke"]), "Ke = (1 + NTN-B) × (1 + IPCA LP) − 1 + beta × prêmio.",
         "Comparar com o custo de capital do próprio Itaú (15,25%). Prêmio de 3% é a premissa Confiança baixa: .", f"=Valuation!C{V['ke']}", E.PCT),
        ("Valuation", ("Valuation", V["roelp"]), "Perpetuidade: ROE de longo prazo e g (IPCA e PIB do BBA de 2029).",
         f"O ROE LP = ROE de {ANO_FIM} do modelo; pode digitar outro. g = (1 + IPCA) × (1 + PIB) − 1.",
         f"=Valuation!C{V['roelp']}", E.PCT),
        ("Valuation", ("Valuation", V["alvo"]), "Preço-alvo = preço justo × (1 + Ke) − dividendo de 2027.",
         "Perpetuidade pesa quanto do valor? Ver as tabelas de sensibilidade ao lado.", f"=Valuation!C{V['alvo']}", E.NUM2),
        ("Valuation", ("Valuation", V["ke_impl"]), "Ke implícito: o Ke que faz o preço justo = preço de hoje (Atingir Meta).",
         "Mudou premissa? Rode a macro Ke_Seek. Compare com o Ke do CAPM.", f"=Valuation!C{V['ke_impl']}", E.PCT),
    ]
    _faixa(ws, r0, ["Nº", "Bloco", "Onde (clique)", "O que é", "Como conferir", "2027e (ao vivo)", "Conferido?",
                    "Minhas observações"])
    from openpyxl.worksheet.datavalidation import DataValidation as DV

    dv = DV(type="list", formula1='"S,N"', allow_blank=True)
    ws.add_data_validation(dv)
    bloco_ant = None
    for i, (bloco, (aba, linha), oque, como, val, fmt) in enumerate(passos):
        r = r0 + 1 + i
        if bloco != bloco_ant and bloco_ant is not None:
            E.fecha_bloco(ws, r - 1, 2, 9)
        bloco_ant = bloco
        ws.cell(r, 2, i + 1).font = E.fonte(b=True)
        ws.cell(r, 3, bloco).font = E.fonte(b=True)
        c = ws.cell(r, 4, f'=HYPERLINK("#\'{aba}\'!B{linha}","{aba} › linha {linha}")')
        c.font = E.Font(name=E.FONTE, size=11, color="0563C1", underline="single")
        for cc, t in ((5, oque), (6, como)):
            x = ws.cell(r, cc, t)
            x.font = E.fonte()
            x.alignment = E.Alignment(wrap_text=True, vertical="top")
        if val:
            E.celula(ws, f"G{r}", val, LINK, fmt)
        E.celula(ws, f"H{r}", None, PREMISSA, None)
        dv.add(f"H{r}")
        E.celula(ws, f"I{r}", None, PREMISSA, None)
        ws[f"I{r}"].alignment = E.Alignment(wrap_text=True, vertical="top")
        for cc in (2, 3, 4, 7, 8):
            ws.cell(r, cc).alignment = E.Alignment(vertical="top", horizontal=ws.cell(r, cc).alignment.horizontal)
        ws.row_dimensions[r].height = 46
    fim = r0 + 1 + len(passos)
    E.fecha_bloco(ws, fim - 1, 2, 9)
    ws.cell(fim + 1, 2, "Feitos:").font = E.fonte(b=True)
    E.celula(ws, f"D{fim + 1}", f'=COUNTIF(H{r0 + 1}:H{fim - 1},"S")&" de {len(passos)}"', FORMULA, None, True)


# ============================================================================================ Organization
def organizacao(wb) -> None:
    """Organization (padrão do modelo-exemplo): legenda de células + mapa das abas + avisos de leitura.
    Substitui as antigas abas 'Como ler' e 'Information' da fase 1."""
    ws = wb["Organization"]
    for nome in ("Como ler", "Information"):
        if nome in wb.sheetnames:
            del wb[nome]
    r = ws.max_row + 2
    ws.cell(r, 2, "Mapa das abas (na ordem em que o modelo calcula)").font = E.fonte(b=True, sz=13)
    r += 1
    for aba, t in [
        ("Summary", "Preço-alvo, upside, Ke (CAPM e implícito) e as tabelas por ano. Tudo link."),
        ("Revisão", "As premissas que mais mexem no preço e o roteiro passo a passo com checklist."),
        ("Macro", "Itaú BBA (CDI, IPCA, PIB, desemprego, PIB nominal), sem cenários; 2030 repete 2029. Crédito do SFN pela regressão."),
        ("Correlações", "Regressões que viram premissas: crédito × PIB nominal; taxa do capital de giro × CDI; spread e custo × macro."),
        ("Build Up", "Os motores: carteira por produto, margem (spread pelo mix + capital de giro pelo CDI), custo do crédito, "
                     "serviços, seguros, despesas, impostos e capital."),
        ("FSM", "DRE, PL, CET1, ROE, payout, LPA e DPA: histórico e projeção, com checks."),
        ("Valuation", "Lucro residual: Ke pelo CAPM, perpetuidade, preço-alvo, Ke implícito (Atingir Meta) e sensibilidades."),
        ("Histórico / Dados operacionais / Trimestral", "Os números do RI (azul), sem projeção."),
    ]:
        ws.cell(r, 2, aba).font = E.fonte(b=True)
        ws.cell(r, 3, t).font = E.fonte()
        r += 1
    r += 1
    ws.cell(r, 2, "Para ler certo").font = E.fonte(b=True, sz=13)
    r += 1
    for t in [
        "• Só mude células azuis com fundo amarelo (premissas). A coluna de nota, à direita dos anos, diz a lógica e a "
        "confiança: alta = dado ou guidance, média = estimativa com base, baixa = julgamento.",
        "• Quebra de série em 2024 (cabeçalho '4.966 →'): a Res. 4.966 mudou o provisionamento para perda esperada. O RI "
        "refez 2024 no critério novo; 2021–2023 estão no antigo. Compare taxas, não níveis, através de 2024.",
        "• 2026 = 9M26 realizado anualizado (âncora). A projeção começa em 2027 e vai até 2030; depois, perpetuidade.",
    ]:
        ws.cell(r, 2, t).font = E.fonte()
        r += 1


# ============================================================================================ análise
def premissas_testadas(B: dict, V: dict) -> list:
    anos = [col(a) for a in range(2027, ANO_FIM + 1)]
    bu = "Build Up"
    ic = B.get("_ic", {})
    reg = [("Crédito do SFN × PIB (regressão, IC 95%)", [("Correlações", B["_cel"]["cred"])], ic["cred"],
            f"±{ic['cred'] * 100:.1f}".replace(".", ",") + " p.p./ano", "🔴", "Correlações · Crédito × PIB e robustez"),
           ("Capital de giro × CDI (regressão, IC 95%)", [("Correlações", B["_cel"]["cgp"])], ic["cgp"],
            f"±{ic['cgp'] * 100:.2f}".replace(".", ",") + " p.p.", "🟢", "Correlações · Capital de giro × CDI e robustez")] if ic else []
    return reg + [
        ("Prêmio de risco (Ke)", [("Valuation", f"C{V['erp']}")], 0.01, "±1 p.p.", "🔴", "Valuation · Custo de capital"),
        ("ROE de longo prazo", [("Valuation", f"C{V['roelp']}")], 0.02, "±2 p.p.", "🔴", "Valuation · ROE LP"),
        ("Ajuste de spread (todos os anos)", [(bu, f"{c}{B['tx_aj']}") for c in anos], 0.002, "±20 bps", "🔴",
         "Build Up · Ajuste de spread"),
        ("Sensibilidade do custo ao desemprego", [(bu, f"{c}{B['sens']}") for c in anos], 0.25, "±0,25", "🔴",
         "Build Up · Custo do crédito"),
        ("Diferencial do consignado", [(bu, f"{c}{B['consig_dif']}") for c in anos], 0.03, "±3 p.p./ano", "🟡",
         "Build Up · Consignado"),
        ("Diferencial do imobiliário", [(bu, f"{c}{B['imob_dif']}") for c in anos], 0.03, "±3 p.p./ano", "🟡",
         "Build Up · Imobiliário"),
        ("Produtividade das despesas", [(bu, f"{c}{B['dnj_prod']}") for c in anos], 0.005, "±0,5 p.p./ano", "🟡",
         "Build Up · Despesas"),
        ("Margem com o mercado ÷ PL", [(bu, f"{c}{B['mm_pct']}") for c in anos], 0.005, "±0,5 p.p.", "🟡",
         "Build Up · Margem com o mercado"),
        ("Alíquota de IR", [(bu, f"{c}{B['aliq']}") for c in anos], 0.02, "±2 p.p.", "🟢", "Build Up · Alíquota"),
        ("CET1 de referência", [(bu, f"{c}{B['cet1_alvo']}") for c in anos], 0.01, "±1 p.p.", "🟢", "Build Up · Capital"),
        ("Crescimento de seguros", [(bu, f"{c}{B['seg_g']}") for c in anos[:2]], 0.03, "±3 p.p. (2027–28)", "🟡",
         "Build Up · Seguros"),
    ]


def analisar(caminho: Path, B: dict, V: dict) -> dict:
    from vellus.modelagem.recalculo import erros, perturbar, recalcular

    alvo = lambda wb: float(wb["Valuation"][f"C{V['alvo']}"].value)
    base_wb = recalcular(caminho)
    v = base_wb["Valuation"]
    cols = [col(a) for a in range(2027, ANO_FIM + 1)]
    ll = [float(v[f"{c}{V['ll']}"].value) for c in cols]
    pli = [float(v[f"{c}{V['pli']}"].value) for c in cols]
    pl26, un = float(v[f"C{V['pl26']}"].value), float(v[f"C{V['un']}"].value)
    pl35 = float(base_wb["FSM"][UC + str(B["_fsm_pl"])].value)
    roe, g, preco = float(v[f"C{V['roelp']}"].value), float(v[f"C{V['g']}"].value), float(v[f"C{V['preco']}"].value)

    def justo(k: float) -> float:
        s = sum((x - k * y) / (1 + k) ** (i + 1) for i, (x, y) in enumerate(zip(ll, pli, strict=True)))
        return (pl26 + s + pl35 * (roe - k) / (k - g) / (1 + k) ** len(cols)) / un

    lo, hi = g + 0.005, 0.40
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if justo(mid) > preco else (lo, mid)
    # incerteza das regressões no ponto em que o modelo as usa (média 2027–fim do PIB nominal e do CDI projetados)
    mc, M = base_wb["Macro"], B["_macro"]
    x0 = lambda k: sum(float(mc[f"{c}{M[k]}"].value) for c in cols) / len(cols)
    B["_ic"] = {"cred": B["_rob"]["cred"].base.meia_ic_previsao(x0("pibn")),
                "cgp": B["_rob"]["cgp"].base.meia_ic_previsao(x0("cdi"))}
    testes = []
    for nome, cel, d, rot, conf, onde in premissas_testadas(B, V):
        mais, menos = perturbar(caminho, cel, d, alvo), perturbar(caminho, cel, -d, alvo)
        testes.append({"nome": nome, "delta": rot, "mais": mais, "menos": menos, "impacto": abs(mais - menos) / 2,
                       "conf": conf, "onde": onde})
    testes.sort(key=lambda t: -t["impacto"])
    return {"base": alvo(base_wb), "preco": preco, "ke_impl": (lo + hi) / 2, "testes": testes,
            "erros": erros(base_wb), "justo": float(v[f"C{V['justo']}"].value), "ke": float(v[f"C{V['ke']}"].value)}


# ============================================================================================ montagem
def montar(base: Path, d: dict, mercado: dict, saida: Path, analise: dict | None = None) -> tuple[Path, dict, dict]:
    E.usar_cores("EC7000", "F7A35C", "003A70")
    wb = openpyxl.load_workbook(base)
    for nome in ("Summary", "Roteiro", "Revisão", "BBA", "Macro", "Correlações", "Build Up", "FSM", "Valuation", "O que revisar"):
        if nome in wb.sheetnames:
            del wb[nome]
    M = aba_macro(wb, d)
    CR = aba_correlacoes(wb, d)
    fix = CR.pop("_fix")
    wc = wb["Correlações"]
    wc[f"D{fix}"] = wc[f"D{fix}"].value.replace("{pibn}", str(M["pibn"]))
    rob, cel = CR.pop("_rob"), CR.pop("_cel")
    B = aba_build(wb, d, M, CR)
    B["_rob"], B["_cel"], B["_macro"] = rob, cel, M
    FR = aba_fsm(wb, B)
    for row in wb["Build Up"].iter_rows():
        for c in row:
            if isinstance(c.value, str) and "{" in c.value:
                c.value = c.value.replace("{pl}", str(FR["pl"])).replace("{pb}", str(FR["pb"]))
    V = aba_valuation(wb, FR, mercado["preco"], mercado["data"], d["ntnb"], mercado["beta"])
    for row in wb["Valuation"].iter_rows():
        for c in row:
            if isinstance(c.value, str) and "{" in c.value:
                c.value = c.value.replace("{ipca}", str(M["ipca"])).replace("{pib}", str(M["pib"]))
    aba_summary(wb, FR, V, B, mercado["hoje"])
    aba_revisao(wb, M, B, FR, V, analise)
    organizacao(wb)
    E.celula(wb["Valuation"], f"C{V['ke_impl']}", round(analise["ke_impl"], 6) if analise else 0.15, INPUT, E.PCT, True)
    ordem = ["Summary", "Revisão", "Organization", "Macro", "Correlações", "Build Up", "FSM", "Valuation", H, OP, "Trimestral"]
    wb._sheets = [wb[n] for n in ordem if n in wb.sheetnames] + [s for s in wb._sheets if s.title not in ordem]
    E.pele(wb)
    E.sem_emoji(wb)
    wb.active = 0
    for s in wb._sheets:
        s.sheet_view.tabSelected = s.title == "Summary"
    B["_fsm_pl"] = FR["pl"]
    wb.save(saida)
    return saida, B, V


def mercado() -> dict:
    import pandas as pd

    from vellus.armazenamento.armazem import Armazem

    a = Armazem()
    p = a.sql("select data, fechamento from cotacoes where ticker='ITUB4' order by data desc limit 1")
    pr = a.sql("select data, fechamento from cotacoes where ticker='ITUB4' and data >= current_date - 760")
    i = a.sql("select data, fechamento from indices where indice='IBOV' and data >= current_date - 760")
    x = pd.concat([pr.set_index("data")["fechamento"], i.set_index("data")["fechamento"]], axis=1, keys=["b", "i"],
                  sort=True).dropna()
    x.index = pd.to_datetime(x.index)
    w = x.resample("W-FRI").last().pct_change().dropna()
    return {"preco": float(p.fechamento.iloc[0]), "data": pd.Timestamp(p.data.iloc[0]).strftime("%d/%m/%Y"),
            "beta": float(w.cov().iloc[0, 1] / w["i"].var()), "hoje": pd.Timestamp.today().strftime("%d/%m/%Y")}


if __name__ == "__main__":
    import json
    import tempfile

    base, antiga, nova = (Path(x) for x in sys.argv[1:4])
    pasta = Path(sys.argv[4]) if len(sys.argv) > 4 else Path(tempfile.gettempdir()) / "itub_macro"
    d = D.carregar(antiga, nova, pasta)
    d["bba"] = ler_bba(Path(sys.argv[6]))  # planilha macro do Itaú BBA (não versionada)
    m = mercado()
    rasc, B, V = montar(base, d, m, Path(tempfile.mkdtemp()) / "rascunho.xlsx")
    res = analisar(rasc, B, V)
    hoje = m["hoje"][6:] + "-" + m["hoje"][3:5] + "-" + m["hoje"][:2]
    saida = Path(sys.argv[5]) if len(sys.argv) > 5 else Path(tempfile.gettempdir())
    final, _, _ = montar(base, d, m, saida / f"ITUB4_modelo_{hoje}.xlsx", res)
    if len(sys.argv) > 7:  # Summary editada à mão pelo usuário: entra exatamente como ele deixou
        import openpyxl

        wb = openpyxl.load_workbook(final)
        E.copiar_aba(openpyxl.load_workbook(sys.argv[7])["Summary"], wb, 0)
        summary_usuario(wb["Summary"])
        wb.active = 0
        wb.save(final)
    (saida / "analise.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    print(final, "erros:", res["erros"])
    print({k: res[k] for k in ("base", "justo", "preco", "ke", "ke_impl")})
    for t in res["testes"]:
        print(f"{t['nome']:40} {t['impacto']:6.2f} ({t['menos']:.2f} / {t['mais']:.2f})")
