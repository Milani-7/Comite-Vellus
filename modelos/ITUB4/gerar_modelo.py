# ruff: noqa: E501
"""ITUB4 (Itaú Unibanco) — modelo, fase 1: HISTÓRICO + DADOS OPERACIONAIS (sem projeção nem valuation).

Fonte: planilhas de séries históricas do RI do Itaú (o usuário envia; NÃO ficam no repositório):
- "Planilha de Séries Históricas - Descontinuada" (regra contábil antiga, 1T15–4T24) → anos até 2023;
- "planilha_series_historicas_brgaap_ifrs_3T26" (Resolução CMN 4.966, 2024 pro forma até 3T26) → 2024 em diante.
A quebra entre 2023 e 2024 é de critério contábil (4.966: perda esperada no lugar da PDD), marcada no modelo.

Uso:  uv run python modelos/ITUB4/gerar_modelo.py <planilha_antiga.xlsx> <planilha_nova.xlsx>
"""

from __future__ import annotations

import datetime as dt
import re
import sys
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl import Workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter as L

from vellus.modelagem import estilo as E
from vellus.modelagem.estilo import CHECK, FORMULA, INPUT, LINK, PCT_LINHA, SOMA

AQUI = Path(__file__).resolve().parent
ANOS = list(range(2018, 2026))
UDM = "UDM 3T26"
COLS = [*ANOS, UDM]                       # colunas C..K
C0 = 3
CN = C0 + len(COLS)                       # coluna da Fonte / nota
TRI = [f"{a}T{t}" for a in (2024, 2025, 2026) for t in (1, 2, 3, 4)][:11]  # 1T24..3T26
ROT_TRI = [f"{p[-1]}T{p[2:4]}" for p in TRI]
QUEBRA = 2024                             # primeiro ano pela 4.966
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


# =============================================================================================== leitura
def norm(s: object) -> str:
    t = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"\(\s*[\d*]+\s*\)|[¹²³*]", " ", t)
    return re.sub(r"\s+", " ", t).strip(" :")


def periodo(v: object) -> str | None:
    if isinstance(v, dt.datetime | dt.date):
        return f"{v.year}T{(v.month - 1) // 3 + 1}"
    if isinstance(v, int | float) and 2000 <= v <= 2100 and float(v).is_integer():
        return str(int(v))
    s = str(v or "").strip()
    if re.fullmatch(r"20\d\d", s):
        return s
    m = re.fullmatch(r"([1-4])T(\d{2})", s)
    if m:
        return f"20{m[2]}T{m[1]}"
    m = re.fullmatch(r"\d{1,2}/([a-z]{3})/(\d{2}|\d{4})", s.lower())
    if m and m[1] in MESES:
        a = m[2] if len(m[2]) == 4 else f"20{m[2]}"
        return f"{a}T{(MESES.index(m[1])) // 3 + 1}"
    m = re.search(r"([1-4])\D{0,3}Trim\.?/(\d{2,4})", s)
    if m:
        a = m[2] if len(m[2]) == 4 else f"20{m[2]}"
        return f"{a}T{m[1]}"
    return None


class Planilha:
    def __init__(self, caminho: Path) -> None:
        self.wb = openpyxl.load_workbook(caminho, read_only=True, data_only=True)
        self._cache: dict[str, list[tuple]] = {}

    def linhas(self, aba: str) -> list[tuple]:
        if aba not in self._cache:
            self._cache[aba] = list(self.wb[aba].iter_rows(values_only=True))
        return self._cache[aba]

    def _cab(self, aba: str) -> tuple[int, dict[int, str]]:
        for i, row in enumerate(self.linhas(aba)[:10]):
            cols = {j: p for j, v in enumerate(row) if (p := periodo(v))}
            if len(cols) >= 5:
                return i, cols
        raise ValueError(f"{aba}: cabeçalho de períodos não encontrado")

    @staticmethod
    def _rot(row: tuple) -> str:
        return next((norm(x) for x in row[:3] if isinstance(x, str) and x.strip()), "")

    def _achar(self, aba: str, rotulo: str, n: int = 1, ini: int = 0) -> tuple:
        alvo, k = norm(rotulo), 0
        for row in self.linhas(aba)[ini:]:
            if self._rot(row).startswith(alvo):
                k += 1
                if k == n:
                    return row
        raise KeyError(f"{aba}: linha '{rotulo}' (#{n}) não encontrada")

    def serie(self, aba: str, rotulo: str, n: int = 1) -> dict[str, float]:
        i, cols = self._cab(aba)
        row = self._achar(aba, rotulo, n, i + 1)
        return {p: float(row[j]) for j, p in cols.items() if j < len(row) and isinstance(row[j], int | float)}

    def nim(self, rotulo: str, campo: int, aba: str = "NIM") -> dict[str, float]:
        """Aba NIM: três colunas por trimestre (0 saldo médio, 1 margem, 2 taxa a.a.)."""
        i, cols = self._cab(aba)
        row = self._achar(aba, rotulo, 1, i + 1)
        out = {}
        for j, p in cols.items():
            v = row[j + campo] if j + campo < len(row) else None
            if isinstance(v, int | float):
                out[p] = float(v)
        return out


# ============================================================================== séries anuais/UDM
def anual(s: dict[str, float], tipo: str, col: int | str) -> float | None:
    if col == UDM:
        if tipo == "fluxo":
            q = [s.get(p) for p in ("2025T4", "2026T1", "2026T2", "2026T3")]
            return sum(q) if all(x is not None for x in q) else None  # type: ignore[misc]
        return s.get("2026T3")
    a = str(col)
    if tipo == "fluxo":
        if a in s:
            return s[a]
        q = [s.get(f"{a}T{t}") for t in range(1, 5)]
        return sum(q) if all(x is not None for x in q) else None  # type: ignore[misc]
    if tipo == "taxa" and a in s:
        return s[a]
    return s.get(f"{a}T4")


class Fontes:
    def __init__(self, antiga: Path, nova: Path) -> None:
        self.a, self.n = Planilha(antiga), Planilha(nova)

    def valores(self, spec: tuple, tipo: str) -> list[float | None]:
        """spec = (aba_antiga, rótulo_antiga, aba_nova, rótulo_nova[, n_antiga, n_nova]); None = não existe."""
        aa, ra, an, rn, *ns = spec
        na, nn = (ns + [1, 1])[:2]
        sa = self.a.serie(aa, ra, na) if aa else {}
        sn = self.n.serie(an, rn, nn) if an else {}
        return [anual(sa if (c != UDM and c < QUEBRA) else sn, tipo, c) for c in COLS]

    def tri(self, aba: str, rotulo: str, n: int = 1) -> list[float | None]:
        s = self.n.serie(aba, rotulo, n)
        return [s.get(p) for p in TRI]


# =================================================================================== escrita
class Aba:
    """Escreve linhas com valores por coluna (C..), YoY e notas; guarda a linha de cada chave."""

    def __init__(self, ws: Any, cols: list, col_nota: int) -> None:
        self.ws, self.cols, self.cn, self.r, self.R = ws, cols, col_nota, 5, {}
        self.estoque = False  # saldo: a coluna UDM (set/26) não tem YoY comparável
        self.ult = L(C0 + len(cols) - 1)

    def secao(self, titulo: str) -> None:
        self.r += 1
        E.secao(self.ws, self.r, titulo, ate_col=self.cn)
        self.r += 1

    def linha(self, chave: str, rotulo: str, vals: list | None = None, fmt: str = E.NUM, tipo: str = INPUT,
              formula: Callable[[str, str], str] | None = None, nota: str = "", negrito: bool = False,
              recuo: int = 0, yoy: bool = False, primeira: int = 0, estoque: bool | None = None) -> int:
        """vals: números (input azul) ou None; formula(col, col_anterior) → fórmula em todas as colunas."""
        r = self.r
        E.rotulo(self.ws, r, rotulo, negrito=negrito or tipo == SOMA, italico=tipo == PCT_LINHA, recuo=recuo)
        for k, _ in enumerate(self.cols):
            col, ant = L(C0 + k), L(C0 + k - 1)
            ref = f"{col}{r}"
            if formula is not None:
                if k < primeira:
                    E.celula(self.ws, ref, "-", tipo, None)
                    self.ws[ref].alignment = Alignment(horizontal="right")
                else:
                    E.celula(self.ws, ref, formula(col, ant), tipo, fmt)
            else:
                v = vals[k] if vals else None
                E.celula(self.ws, ref, v if v is not None else "-", tipo if v is not None else FORMULA, fmt if v is not None else None)
                if v is None:
                    self.ws[ref].alignment = Alignment(horizontal="right")
        if nota:
            E.nota(self.ws, r, self.cn, nota)
        self.R[chave] = r
        self.r += 1
        if yoy:
            self.var(chave, estoque=self.estoque if estoque is None else estoque)
        return r

    def var(self, chave: str, rotulo: str = "YoY Growth", estoque: bool = False) -> None:
        x = self.R[chave]
        r = self.linha(f"{chave}_yoy", rotulo, tipo=PCT_LINHA, fmt=E.PCT, recuo=1, primeira=1,
                       formula=lambda c, a: f'=IFERROR(IF(AND(ISNUMBER({c}{x}),ISNUMBER({a}{x})),{c}{x}/{a}{x}-1,"-"),"-")')
        if estoque and self.cols[-1] == UDM:
            c = self.ws.cell(r, C0 + len(self.cols) - 1, "-")
            c.alignment = Alignment(horizontal="right")
            E.nota(self.ws, r, self.cn, "UDM = saldo de set/26: compare com o mesmo trimestre na aba Trimestral")

    def razao(self, chave: str, rotulo: str, num: str, den: str, nota: str = "", fmt: str = E.PCT,
              media: bool = False, escala: str = "", primeira: int = 0) -> None:
        """num/den (den = média do ano e do anterior se media=True)."""
        n_, d_ = self.R[num], self.R[den]

        def f(c: str, a: str) -> str:
            den_ = f"AVERAGE({a}{d_},{c}{d_})" if media else f"{c}{d_}"
            return f'=IFERROR({c}{n_}{escala}/{den_},"-")'
        self.linha(chave, rotulo, formula=f, tipo=PCT_LINHA if fmt == E.PCT else FORMULA, fmt=fmt, nota=nota, recuo=1,
                   primeira=1 if media else primeira)

    def check(self, chave: str, rotulo: str, alvo: str, partes: list[str], sinal: str = "+", tol: float = 1.5) -> None:
        def f(c: str, a: str) -> str:
            soma = sinal.join(f"N({c}{self.R[p]})" for p in partes)
            return f'=IF(ISNUMBER({c}{self.R[alvo]}),IF(ABS({c}{self.R[alvo]}-({soma}))<{tol},"Ok","Error"),"Ok")'
        self.linha(chave, rotulo, formula=f, tipo=CHECK, fmt=None)
        E.checks_condicionais(self.ws, f"C{self.R[chave]}:{self.ult}{self.R[chave]}")


def cab(ws: Any, titulo: str, sub: str, cols: list, col_nota: int) -> None:
    ws["B1"] = titulo
    ws["B1"].font = E.fonte(b=True, nome=E.TITULO, sz=14)
    ws["B2"] = sub
    ws["B2"].font = E.fonte("595959", i=True, sz=10)
    E.cabecalho(ws, 3, "R$ milhões", cols, n_hist=len(cols), col_nota=col_nota)
    for k, c in enumerate(cols):
        if c == QUEBRA:
            ws.cell(4, C0 + k, "4.966 →").font = E.fonte(E.VERMELHO, b=True, sz=9)


# =============================================================================== Histórico
def historico(ws: Any, F: Fontes) -> Aba:
    E.preparar(ws, E.CORES_ABA["demonstracoes"], {"A": 3, "B": 46, **{L(C0 + k): 11 for k in range(len(COLS))}, L(CN): 70}, "C5")
    cab(ws, "Itaú Unibanco (ITUB4) — Histórico gerencial", "Anos fechados (dez) e últimos 12 meses até o 3T26. Até 2023: regra antiga (PDD); "
        "de 2024 em diante: Resolução 4.966 (perda esperada), 2024 pro forma. Valores negativos = despesa.", COLS, CN)
    A = Aba(ws, COLS, CN)
    DA, DN = "DRE_PB_PRO FORMA", "DRE_PB_PRO FORMA"
    fx = "fluxo"
    src = "RI Itaú — DRE gerencial (aba DRE_PB) das planilhas de séries históricas 🟢"

    def d(rot_a: str | None, rot_n: str | None) -> list:
        return F.valores((DA if rot_a else None, rot_a, DN if rot_n else None, rot_n), fx)

    A.secao("DRE gerencial (resultado recorrente)")
    A.linha("mf_cli", "Margem financeira com clientes", d("Margem Financeira com Clientes", "Margem Financeira com Clientes"), recuo=1, yoy=True, nota=src)
    A.linha("mf_mer", "Margem financeira com o mercado", d("Margem Financeira com o Mercado", "Margem Financeira com o Mercado"), recuo=1, yoy=True, nota="Tesouraria: volátil, não cresce com a carteira")
    A.linha("mfg", "(=) Margem financeira gerencial", d("Margem Financeira Gerencial", "Margem Financeira Gerencial"), tipo=SOMA, yoy=True)
    A.check("ck_mfg", "Check: clientes + mercado", "mfg", ["mf_cli", "mf_mer"])
    A.linha("serv", "Receitas de prestação de serviços", d("Receitas de Prestação de Serviços", "Receitas de Prestação de Serviços"), recuo=1, yoy=True, nota="Detalhe na aba Dados operacionais")
    A.linha("seg", "Resultado de seguros, previdência e capitalização", d("Resultado de Operações com Seg", "Resultado de Operações com Seg"), recuo=1, yoy=True, nota="Bruto de sinistros (sinistros abaixo)")
    A.linha("out_rec", "Outras receitas operacionais", d("Outras Receitas Operacionais", None), recuo=1, nota="Só na regra antiga; a 4.966 não abre a linha")
    A.linha("colig", "Resultado de participações em coligadas", d("Resultado de Participações em Coligadas", None), recuo=1)
    A.linha("nop", "Resultado não operacional", d("Resultado não Operacional", None), recuo=1)
    A.linha("pb", "(=) Produto bancário", d("Produto Bancário", "Produto Bancário"), tipo=SOMA, yoy=True)
    A.check("ck_pb", "Check: soma das receitas", "pb", ["mfg", "serv", "seg", "out_rec", "colig", "nop"])
    A.linha("pdd", "Despesa de provisão (PDD) / perda esperada", d("Despesa de Provisão", "Despesa de Perda Esperada"), recuo=1, nota="Até 2023 PDD (Res. 2.682); desde 2024 perda esperada (Res. 4.966) — quebra de série")
    A.linha("imp", "Impairment", d("Impairment", None), recuo=1, nota="Na 4.966 entra na perda esperada")
    A.linha("desc", "Descontos concedidos", d("Descontos Concedidos", "Descontos Concedidos"), recuo=1)
    A.linha("recup", "Recuperação de créditos baixados como prejuízo", d("Recuperação de Créditos", "Recuperação de Créditos"), recuo=1)
    A.linha("cc", "(=) Custo do crédito", d("Custo do Crédito", "Custo do Crédito"), tipo=SOMA, yoy=True)
    A.check("ck_cc", "Check: componentes do custo do crédito", "cc", ["pdd", "imp", "desc", "recup"])
    A.linha("sin", "Despesas com sinistros", d("Despesas com Sinistros", "Despesas com Sinistros"), recuo=1)
    A.linha("dndj", "Despesas não decorrentes de juros", d("Despesas não Decorrentes de Juros", "Despesas não Decorrentes de Juros"), recuo=1, yoy=True, nota="Pessoal + administrativas + outras; detalhe de pessoas na aba Dados operacionais")
    A.linha("trib", "Despesas tributárias (ISS, PIS, Cofins)", d("Despesas Tributárias", "Despesas Tributárias"), recuo=1)
    A.linha("com_seg", "Despesas de comercialização de seguros", d("Despesas de Comercialização", None), recuo=1, nota="Só na regra antiga")
    A.linha("odo", "(=) Outras despesas operacionais", d("Outras Despesas Operacionais", "Outras Despesas Operacionais"), tipo=SOMA, yoy=True)
    A.check("ck_odo", "Check: componentes das despesas", "odo", ["dndj", "trib", "com_seg"])
    A.linha("rat", "(=) Resultado antes de tributos e participações", d("Resultado antes da Tributação", "Resultado antes da Tributação"), tipo=SOMA, yoy=True)
    A.check("ck_rat", "Check: produto bancário + custos", "rat", ["pb", "cc", "sin", "odo"])
    A.linha("ir", "Imposto de renda e contribuição social", d("Imposto de Renda e Contribuição Social", "Imposto de Renda e Contribuição Social"), recuo=1)
    A.linha("plr", "Participações no lucro", d("Participações no Lucro", None), recuo=1, nota="Na 4.966 a PLR está dentro das despesas de pessoal")
    A.linha("mino", "Participações minoritárias", d("Participações Minoritárias", "Participações Minoritárias"), recuo=1)
    A.linha("ll", "(=) Lucro líquido recorrente", d("Lucro Líquido Recorrente", "Lucro Líquido Recorrente"), tipo=SOMA, yoy=True, nota=src)
    A.check("ck_ll", "Check: resultado antes − IR − participações", "ll", ["rat", "ir", "plr", "mino"])
    A.razao("aliq", "Alíquota efetiva (IR ÷ resultado antes)", "ir", "rat", nota="Negativa por convenção de sinal; JCP reduz a alíquota abaixo de 45%")
    A.razao("ie_calc", "Despesas ÷ produto bancário", "dndj", "pb", nota="Aproximação do índice de eficiência (o oficial está em Dados operacionais)")

    sm = "Sumário_PRO FORMA"
    A.secao("Balanço gerencial e retorno")
    A.estoque = True
    A.linha("ativo", "Ativos totais", F.valores((sm, "Ativos Totais", sm, "Ativos Totais"), "estoque"), yoy=True, nota="RI Itaú — Sumário executivo 🟢")
    A.linha("cart", "Carteira de crédito (com garantias e títulos privados)", F.valores((sm, "Total de Operações de Crédito", sm, "Total de Operações de Crédito"), "estoque"), yoy=True)
    A.linha("capt", "Captações (depósitos + debêntures + obrigações)", F.valores((sm, "Depósitos + Debêntures", sm, "Depósitos + Debêntures"), "estoque"), yoy=True)
    A.razao("cart_capt", "Carteira ÷ captações", "cart", "capt")
    A.linha("pl", "Patrimônio líquido", F.valores((sm, "Patrimônio Líquido", sm, "Patrimônio Líquido"), "estoque"), yoy=True, nota="4.966: ajuste de adoção reduziu o PL em jan/25 (ver Sumário, nota 10)")
    A.razao("roe", "ROE recorrente (lucro ÷ PL médio)", "ll", "pl", media=True, nota="Calculado com PL médio do ano; o RI divulga o ROE trimestral (aba Trimestral)")
    A.razao("roa", "ROA recorrente (lucro ÷ ativo médio)", "ll", "ativo", media=True)
    A.razao("alav", "Alavancagem (ativo ÷ PL)", "ativo", "pl", fmt=E.MULT)
    return A


# ======================================================================== Dados operacionais
def operacionais(ws: Any, F: Fontes, H: Aba) -> Aba:
    E.preparar(ws, E.CORES_ABA["build"], {"A": 3, "B": 50, **{L(C0 + k): 11 for k in range(len(COLS))}, L(CN): 70}, "C5")
    cab(ws, "Itaú Unibanco (ITUB4) — Dados operacionais para modelagem", "Os motores que a projeção vai usar: carteira por produto, "
        "inadimplência, margem por saldo médio, serviços, pessoas e captação. Estoques em dezembro (UDM = set/26).", COLS, CN)
    A = Aba(ws, COLS, CN)
    A.estoque = True

    def h(chave: str) -> Callable[[str, str], str]:
        return lambda c, a: f"='Histórico'!{c}{H.R[chave]}"

    def link(chave: str, rotulo: str, nota: str = "", fmt: str = E.NUM) -> None:
        A.linha(chave, rotulo, formula=h(chave), tipo=LINK, fmt=fmt, recuo=1, nota=nota)

    # ---------------------------------------------------------------- carteira
    ca, cn = "Carteira_Nova segm. e títulos", "Carteira_Nova segm. e títul"
    A.secao("Carteira de crédito por produto (saldo em dezembro)")
    prods = [("cartao", "Cartão de crédito", "Cartão de Crédito"), ("pessoal", "Crédito pessoal", "Crédito Pessoal"),
             ("consig", "Consignado", "Crédito Consignado"), ("veic", "Veículos", "Veículos"),
             ("imob", "Crédito imobiliário", "Crédito Imobiliário")]
    for k, rot, lab in prods:
        A.linha(k, rot, F.valores((ca, lab, cn, lab), "estoque"), recuo=1, yoy=True,
                nota="RI Itaú — Carteira (nova segmentação, com títulos privados) 🟢" if k == "cartao" else "")
    A.linha("pf", "(=) Pessoas físicas", F.valores((ca, "Pessoas Físicas", cn, "Pessoas Físicas"), "estoque"), tipo=SOMA, yoy=True)
    A.check("ck_pf", "Check: soma dos produtos PF", "pf", [p[0] for p in prods], tol=5)
    A.linha("mpme", "Micro, pequenas e médias empresas", F.valores((ca, "Micro, Pequenas e Médias Empresas", cn, "Micro, Pequenas e Médias Empresas"), "estoque"), recuo=1, yoy=True, nota="Inclui crédito rural PF")
    A.linha("ge", "Grandes empresas", F.valores((ca, "Grandes Empresas", cn, "Grandes Empresas"), "estoque"), recuo=1, yoy=True, nota="Inclui títulos privados e garantias prestadas")
    A.linha("br", "(=) Total Brasil", F.valores((ca, "Total Brasil", cn, "Total Brasil"), "estoque"), tipo=SOMA, yoy=True)
    A.check("ck_br", "Check: PF + MPME + grandes", "br", ["pf", "mpme", "ge"], tol=5)
    A.linha("latam", "América Latina", F.valores((ca, "América Latina", cn, "América Latina"), "estoque"), recuo=1, yoy=True, nota="Argentina, Chile, Colômbia, Paraguai, Uruguai; oscila com o câmbio")
    A.linha("tot", "(=) Carteira total", F.valores((ca, "Total com Garantias Financeiras Prestada", cn, "Total com Garantias Financeiras Prestada"), "estoque"), tipo=SOMA, yoy=True)
    A.check("ck_tot", "Check: Brasil + América Latina", "tot", ["br", "latam"], tol=5)
    A.r += 1
    E.rotulo(ws, A.r, "Participação no total", italico=True)
    A.r += 1
    for k, rot in [("cartao", "Cartão"), ("pessoal", "Pessoal"), ("consig", "Consignado"), ("veic", "Veículos"), ("imob", "Imobiliário"),
                   ("mpme", "MPME"), ("ge", "Grandes empresas"), ("latam", "América Latina")]:
        A.razao(f"{k}_pct", f"% {rot}", k, "tot")

    # ---------------------------------------------------------------- qualidade
    na, nn = "NPL_Nova segmentação", "NPL_com_TVM"
    A.secao("Qualidade do crédito")
    for k, rot, lab in [("npl", "NPL 90 dias — total", "NPL 90 dias - Total"), ("npl_br", "NPL 90 — Brasil", "NPL 90 dias - Brasil"),
                        ("npl_pf", "NPL 90 — pessoas físicas (Brasil)", "NPL 90 dias - Pessoas Físicas"),
                        ("npl_mpme", "NPL 90 — MPME (Brasil)", "NPL 90 dias - Micro"), ("npl_ge", "NPL 90 — grandes empresas (Brasil)", "NPL 90 dias - Grandes"),
                        ("npl_la", "NPL 90 — América Latina", "NPL 90 dias - América Latina"),
                        ("npl15", "NPL 15-90 dias — total", "NPL 15-90 dias - Total"), ("npl15_pf", "NPL 15-90 — pessoas físicas", "NPL 15-90 dias - Pessoas Físicas")]:
        A.linha(k, rot, F.valores((na, lab, nn, lab), "taxa"), fmt=E.PCT, recuo=1,
                nota="RI Itaú — NPL (4.966: inclui títulos privados; regra antiga não) 🟢" if k == "npl" else "")
    A.linha("npl_saldo", "Saldo NPL 90 dias", F.valores((na, "Saldo NPL 90 dias - Total", nn, "Saldo NPL 90 dias - Total"), "estoque"), yoy=True)
    A.linha("pdd_saldo", "Saldo de provisão (PDD / perda esperada)", F.valores((ca, "Saldo de PDD - Total", cn, "Saldo de PDD - Total"), "estoque"), yoy=True,
            nota="4.966 cobre também estágios 1–2 (perda esperada); não é comparável com a PDD antiga")
    A.razao("cob", "Cobertura (provisão ÷ NPL 90)", "pdd_saldo", "npl_saldo", fmt=E.PCT)
    A.linha("npl_cri", "NPL creation (entrada de novos atrasos > 90 dias)", F.valores((ca, "NPL Creation - Total", cn, "NPL Creation - Total"), "fluxo"), yoy=True, estoque=False,
            nota="Melhor indicador antecedente da perda: quanto entra em atraso no ano")
    A.linha("npl_cri_var", "NPL creation — varejo Brasil", F.valores((ca, "NPL Creation - Varejo", cn, "NPL Creation - Varejo"), "fluxo"), recuo=1)
    A.linha("npl_cri_ata", "NPL creation — atacado Brasil", F.valores((ca, "NPL Creation - Atacado", cn, "NPL Creation - Atacado"), "fluxo"), recuo=1)
    A.razao("npl_cri_pct", "NPL creation ÷ carteira média", "npl_cri", "tot", media=True)
    link("cc", "Custo do crédito (DRE)")
    A.razao("cc_pct", "Custo do crédito ÷ carteira média", "cc", "tot", media=True, nota="Motor da perda na projeção: custo por produto × carteira")
    A.razao("cc_npl", "Custo do crédito ÷ NPL creation", "cc", "npl_cri", nota="≈ −100% = provisiona o que entra em atraso")

    # ---------------------------------------------------------------- margem
    A.secao("Margem financeira com clientes (NIM)")
    sa = {c: None for c in COLS}
    for nome, rot in [("saldo_spread", "Sensíveis à Spreads"), ("saldo_cli", "Margem Financeira com Clientes")]:
        sa_ant, sa_nov = F.a.nim(rot, 0), F.n.nim(rot, 0)
        vals = []
        for c in COLS:
            s = sa_nov if (c == UDM or c >= QUEBRA) else sa_ant
            qs = ["2025T4", "2026T1", "2026T2", "2026T3"] if c == UDM else [f"{c}T{t}" for t in range(1, 5)]
            v = [s.get(q) for q in qs]
            vals.append(sum(v) / 4 if all(x is not None for x in v) else None)  # type: ignore[misc]
        sa[nome] = vals  # type: ignore[assignment]
    A.estoque = False
    A.linha("saldo_cli", "Saldo médio remunerado (clientes)", sa["saldo_cli"], yoy=True,
            nota="Média dos saldos médios trimestrais da aba NIM do RI 🟢")
    A.linha("saldo_spread", "  dos quais: operações sensíveis a spread", sa["saldo_spread"], recuo=1, yoy=True)
    link("mf_cli", "Margem financeira com clientes (DRE)")
    A.razao("nim", "NIM clientes (margem ÷ saldo médio)", "mf_cli", "saldo_cli", nota="Motor da receita: saldo médio × spread por produto")
    A.linha("mf_cli_pos", "Margem com clientes após custo do crédito", formula=lambda c, a: f"={c}{A.R['mf_cli']}+{c}{A.R['cc']}")
    A.razao("nim_aj", "NIM ajustada ao risco", "mf_cli_pos", "saldo_cli")
    cdi_a, cdi_n = F.a.serie("Sumário_PRO FORMA", "CDI – Taxa do Período"), F.n.serie("Sumário_PRO FORMA", "CDI – Taxa do Período")
    cdi = []
    for c in COLS:
        s = cdi_n if (c == UDM or c >= QUEBRA) else cdi_a
        qs = ["2025T4", "2026T1", "2026T2", "2026T3"] if c == UDM else [f"{c}T{t}" for t in range(1, 5)]
        v = [s.get(q) for q in qs]
        p = 1.0
        for x in v:
            p *= 1 + (x or 0)
        cdi.append(p - 1 if all(x is not None for x in v) else None)
    A.linha("cdi", "CDI do período", cdi, fmt=E.PCT, nota="Composto dos trimestres (Sumário do RI). Margem com mercado e capital de giro próprio andam com o CDI")

    # ---------------------------------------------------------------- serviços
    sa_, sn_ = "Serviços_PRO FORMA", "Serviços_PRO FORMA"
    A.secao("Receitas de serviços por linha")
    serv = [("s_cart", "Cartões", "Cartões de Crédito e Débito", "Cartões Emissor", "Antiga: emissão + adquirência; nova: só emissor (adquirência vai para pagamentos)"),
            ("s_cc", "Conta corrente", "Serviços de Conta Corrente", "Conta corrente pessoa física", "Antiga inclui PJ; nova só PF"),
            ("s_cred", "Operações de crédito e garantias", "Operações de Crédito e Garantias", "Operações de Crédito e Garantias", ""),
            ("s_pag", "Pagamentos e recebimentos", "Serviços de Recebimentos", "Pagamentos e Recebimentos", ""),
            ("s_adm", "Administração de recursos (fundos e consórcios)", "Administração de Recursos", "Administração de Recursos", "Cresce com ativos sob gestão"),
            ("s_ass", "Assessoria econômico-financeira e corretagem", None, "Assessoria Econ", "Na regra antiga estava em 'Outros'"),
            ("s_out", "Outros", "Outros", "Outros", ""), ("s_la", "América Latina", "América Latina", "América Latina", "")]
    for k, rot, la, ln, nt in serv:
        A.linha(k, rot, F.valores((sa_ if la else None, la, sn_, ln), "fluxo"), recuo=1, yoy=True, nota=nt)
    A.linha("serv", "(=) Receitas de serviços", F.valores((sa_, "Total", sn_, "Receitas de Prestação de Serviços"), "fluxo"), tipo=SOMA, yoy=True,
            nota="Linhas reagrupadas em 2024: compare a evolução pelo total")
    A.check("ck_serv", "Check: soma das linhas", "serv", [s[0] for s in serv], tol=5)
    A.razao("serv_cli", "Serviços ÷ clientes (proxy: carteira PF + MPME)", "serv", "pf", fmt=E.PCT)

    # ---------------------------------------------------------------- pessoas e eficiência
    sm = "Sumário_PRO FORMA"
    A.secao("Pessoas, rede e eficiência")
    A.estoque = True
    A.linha("colab", "Colaboradores (dezembro)", F.valores((sm, "Colaboradores do Conglomerado", sm, "Colaboradores do Conglomerado"), "estoque"), yoy=True, nota="RI Itaú — Sumário 🟢")
    A.linha("colab_br", "  no Brasil", F.valores((sm, "Brasil", sm, "Brasil"), "estoque"), recuo=1, yoy=True)
    A.linha("agen", "Agências e PAs", F.valores((sm, "Agências e PAs", sm, "Agências e PAs"), "estoque"), recuo=1, yoy=True, nota="Série só a partir de 2023")
    A.linha("atm", "Caixas eletrônicos", F.valores((sm, "Caixas Eletrônicos", sm, "Caixas Eletrônicos"), "estoque"), recuo=1, yoy=True,
            nota="Nova série (set/24) exclui pontos de terceiros: quebra em 2024")
    link("dndj", "Despesas não decorrentes de juros (DRE)")
    A.linha("custo_pess", "Despesa por colaborador (R$ mil/ano)", formula=lambda c, a: f'=IFERROR(-{c}{A.R["dndj"]}/AVERAGE({a}{A.R["colab"]},{c}{A.R["colab"]})*1000,"-")',
            primeira=1, nota="Toda a despesa não decorrente de juros ÷ colaboradores médios — motor de custo: pessoas × custo por pessoa")
    A.var("custo_pess", estoque=False)
    link("pb", "Produto bancário (DRE)")
    A.linha("pb_colab", "Produto bancário por colaborador (R$ mil/ano)", formula=lambda c, a: f'=IFERROR({c}{A.R["pb"]}/AVERAGE({a}{A.R["colab"]},{c}{A.R["colab"]})*1000,"-")', primeira=1)
    ie = "IE_PRO FORMA"
    ie_vals = F.valores((ie, "Índice de Eficiência", "IE_Atual_PRO FORMA", "Índice de Eficiência"), "taxa")
    a_, b_, c_ = (F.n.serie("IE_Atual_PRO FORMA", x) for x in ("Despesas Não Decorrentes de Juros (A)", "Produto Bancário Liq", "Despesas Tributárias"))
    q = ("2025T4", "2026T1", "2026T2", "2026T3")
    ie_vals[-1] = -sum(a_[p] for p in q) / (sum(b_[p] for p in q) + sum(c_[p] for p in q))
    A.linha("ie", "Índice de eficiência (oficial do RI)", ie_vals, fmt=E.PCT, nota="Despesas ÷ (produto bancário líquido de sinistros − tributos). UDM recalculado com os 4 trimestres")

    # ---------------------------------------------------------------- captação
    fa, fn = "Captações_PRO FORMA", "Captações_PRO FORMA"
    A.secao("Captação (saldo em dezembro)")
    A.estoque = True
    caps = [("vista", "Depósitos à vista", "Depósitos à Vista", "Depósitos à Vista", "Custo zero: quanto maior, maior a margem"),
            ("poup", "Poupança", "Depósitos de Poupança", "Depósitos de Poupança", "Custo regulado (TR + 6,17% ou 70% da Selic)"),
            ("prazo", "Depósitos a prazo", "Depósitos a Prazo", "Depósitos a Prazo", ""),
            ("letras", "Letras (LCA, LCI, LF) e certificados", "Recursos de Letras", "Recursos de Letras", ""),
            ("repas", "Repasses", "Obrigações por Repasses", "Obrigações por Repasses", ""),
            ("empr", "Empréstimos no exterior", "Obrigações por Empréstimos", "Obrigações por Empréstimos", ""),
            ("tvm_ext", "Títulos emitidos no exterior", "Obrigações por TVM no Exterior", "Obrigações por TVM no Exterior", "")]
    for k, rot, la, ln, nt in caps:
        A.linha(k, rot, F.valores((fa, la, fn, ln), "estoque"), recuo=1, yoy=True,
                nota=nt or ("RI Itaú — Captações 🟢" if k == "prazo" else ""))
    A.linha("capt_sel", "(=) Captações selecionadas", formula=lambda c, a: "=" + "+".join(f"N({c}{A.R[x[0]]})" for x in caps), tipo=SOMA, yoy=True,
            nota="Soma das linhas acima; o total do RI (Histórico) inclui outras obrigações")
    A.razao("vista_pct", "% à vista + poupança (funding barato)", "vista", "capt_sel")
    ws.cell(A.R["vista_pct"], C0).value = None
    for k in range(len(COLS)):
        c = L(C0 + k)
        E.celula(ws, f"{c}{A.R['vista_pct']}", f'=IFERROR((N({c}{A.R["vista"]})+N({c}{A.R["poup"]}))/{c}{A.R["capt_sel"]},"-")', PCT_LINHA, E.PCT)

    # ---------------------------------------------------------------- capital e acionista
    A.secao("Capital e acionista")
    A.linha("basileia", "Índice de Basileia", F.valores((sm, "Índice de Basileia", sm, "Índice de Basileia"), "estoque"), fmt=E.PCT, nota="RI Itaú — Sumário 🟢")
    link("ll", "Lucro líquido recorrente (DRE)")
    A.linha("div", "Dividendos e JCP líquidos (anunciados no período)", F.valores((sm, "Dividendos/JCP Líquidos", sm, "Dividendos/JCP Líquidos"), "fluxo"), yoy=True, estoque=False)
    A.razao("payout", "Payout (dividendos ÷ lucro recorrente)", "div", "ll", nota="Itaú paga o mínimo trimestral e complementa em dezembro/fevereiro com o capital acima da meta")
    acoes_a = F.a.serie(sm, "Número de Ações em Circulação")
    acoes_n = F.n.serie(sm, "Número de Ações em Circulação")
    fator = acoes_n["2024T1"] / acoes_a["2024T1"]
    acoes = [(anual(acoes_n if (c == UDM or c >= QUEBRA) else acoes_a, "estoque", c) or 0) * (1 if (c == UDM or c >= QUEBRA) else fator) / 1000 or None for c in COLS]
    A.linha("acoes", "Ações em circulação (milhões)", acoes, nota=f"Anos até 2023 ajustados pela bonificação (fator {fator:.4f} = 1T24 nova ÷ antiga)")
    link("pl", "Patrimônio líquido (Histórico)")
    A.linha("vpa", "Valor patrimonial por ação (R$)", formula=lambda c, a: f'=IFERROR({c}{A.R["pl"]}/{c}{A.R["acoes"]},"-")', fmt=E.NUM2)
    A.linha("lpa", "Lucro recorrente por ação (R$)", formula=lambda c, a: f'=IFERROR({c}{A.R["ll"]}/{c}{A.R["acoes"]},"-")', fmt=E.NUM2)
    A.var("lpa", estoque=False)
    A.linha("mcap", "Valor de mercado (fim do período)", F.valores((sm, "Market Capitalization", sm, "Market Capitalization"), "estoque"), yoy=True, nota="Bloomberg, via RI")
    A.razao("pvp", "P/VP", "mcap", "pl", fmt=E.MULT)
    A.razao("pl_mult", "P/L (valor de mercado ÷ lucro recorrente)", "mcap", "ll", fmt=E.MULT)
    return A


# ============================================================================== Trimestral
def trimestral(ws: Any, F: Fontes) -> None:
    cols = ROT_TRI
    cn = C0 + len(cols)
    E.preparar(ws, E.CORES_ABA["demonstracoes"], {"A": 3, "B": 46, **{L(C0 + k): 10 for k in range(len(cols))}, L(cn): 60}, "C5")
    ws["B1"] = "Itaú Unibanco (ITUB4) — Trimestral (Resolução 4.966, 2024 pro forma)"
    ws["B1"].font = E.fonte(b=True, nome=E.TITULO, sz=14)
    ws["B2"] = "Para ver a tendência recente. YoY = contra o mesmo trimestre do ano anterior."
    ws["B2"].font = E.fonte("595959", i=True, sz=10)
    E.cabecalho(ws, 3, "R$ milhões", cols, n_hist=len(cols), col_nota=cn)
    A = Aba(ws, cols, cn)

    dre = "DRE_PB_PRO FORMA"
    A.secao("Resultado")
    for k, rot, lab in [("mf_cli", "Margem financeira com clientes", "Margem Financeira com Clientes"),
                        ("mf_mer", "Margem financeira com o mercado", "Margem Financeira com o Mercado"),
                        ("serv", "Receitas de serviços", "Receitas de Prestação de Serviços"),
                        ("seg", "Seguros, previdência e capitalização", "Resultado de Operações com Seg"),
                        ("pb", "(=) Produto bancário", "Produto Bancário"), ("cc", "Custo do crédito", "Custo do Crédito"),
                        ("dndj", "Despesas não decorrentes de juros", "Despesas não Decorrentes de Juros"),
                        ("ll", "(=) Lucro líquido recorrente", "Lucro Líquido Recorrente")]:
        A.linha(k, rot, F.tri(dre, lab), tipo=SOMA if rot.startswith("(=)") else INPUT, recuo=0 if rot.startswith("(=)") else 1,
                nota="RI Itaú — DRE gerencial 🟢" if k == "mf_cli" else "")
        x = A.R[k]
        A.linha(f"{k}_yoy", "YoY", tipo=PCT_LINHA, fmt=E.PCT, recuo=2, primeira=4,
                formula=lambda c, a, x=x: f'=IFERROR({c}{x}/OFFSET({c}{x},0,-4)-1,"-")')
    sm = "Sumário_PRO FORMA"
    A.secao("Indicadores")
    A.linha("roe", "ROE recorrente (divulgado)", F.tri(sm, "Retorno Recorrente Gerencial sobre o Pat"), fmt=E.PCT, nota="RI Itaú — Sumário 🟢")
    A.linha("ie", "Índice de eficiência", F.tri(sm, "Índice de Eficiência"), fmt=E.PCT)
    A.linha("npl", "NPL 90 dias — total", F.tri(sm, "Índice de Inadimplência (90 dias) - Tota"), fmt=E.PCT)
    A.linha("basileia", "Índice de Basileia", F.tri(sm, "Índice de Basileia"), fmt=E.PCT)
    nim = F.n.nim("Margem Financeira com Clientes", 2)
    A.linha("nim", "NIM clientes (taxa média a.a., RI)", [nim.get(p) for p in TRI], fmt=E.PCT, nota="RI Itaú — aba NIM 🟢")
    nim2 = F.n.nim("Margem Financeira com Clientes após Prov", 2)
    A.linha("nim_aj", "NIM clientes após custo do crédito", [nim2.get(p) for p in TRI], fmt=E.PCT)
    cn_ = "Carteira_Nova segm. e títul"
    A.linha("cart", "Carteira total", F.tri(cn_, "Total com Garantias Financeiras Prestada"), tipo=SOMA)
    x = A.R["cart"]
    A.linha("cart_yoy", "YoY", tipo=PCT_LINHA, fmt=E.PCT, recuo=2, primeira=4, formula=lambda c, a: f'=IFERROR({c}{x}/OFFSET({c}{x},0,-4)-1,"-")')
    A.linha("cc_pct", "Custo do crédito anualizado ÷ carteira média", tipo=PCT_LINHA, fmt=E.PCT, primeira=1,
            formula=lambda c, a: f'=IFERROR(-{c}{A.R["cc"]}*4/AVERAGE({a}{x},{c}{x}),"-")')


# =============================================================================== textos
def textos(como: Any, org: Any, info: Any, H: Aba, OP: Aba) -> None:
    E.preparar(como, E.CORES_ABA["texto"], {"A": 3, "B": 130})
    r = E.texto(como, 2, "Como ler este modelo — Itaú Unibanco (ITUB4)", True, sz=14) + 1
    for s in [
        "Fase 1: só histórico e dados operacionais. Projeção, valuation (lucro residual com Ke pelo CAPM) e aba Summary entram na fase 2.",
        "",
        "Como um banco grande ganha dinheiro (e onde olhar):",
        "• Margem com clientes (~2/3 do produto bancário): saldo médio emprestado × spread. Aba Dados operacionais → NIM clientes.",
        "• Custo do crédito: o que se perde com calote. Olhe NPL 90, NPL creation (novos atrasos) e custo ÷ carteira média.",
        "• Serviços e seguros (~30%): cartões, contas, gestão de recursos — receita que não consome capital.",
        "• Despesas: o Itaú corta agências e caixas há anos; o índice de eficiência caiu de ~46% (2019) para ~37%.",
        "• Resultado: ROE recorrente ~23-24%, bem acima do custo de capital — por isso o banco negocia acima do patrimônio (P/VP > 1).",
        "",
        "Quebra de série em 2024 (marcada '4.966 →' no cabeçalho): a Resolução CMN 4.966 trocou a PDD (perda incorrida, por atraso)",
        "pela perda esperada (estágios 1, 2 e 3), passou a contar títulos privados no NPL e mudou o PL de abertura em jan/25.",
        "O RI refez 2024 nesse critério ('pro forma'); 2018-2023 estão na regra antiga. Compare tendências, não o salto de 2023 para 2024.",
        "",
        "Colunas: anos fechados (dezembro) e UDM 3T26 = últimos 12 meses até setembro de 2026 (fluxos) / saldo de setembro (estoques).",
        "Aba Trimestral: 1T24 a 3T26 para ver a tendência recente.",
        "Cores: azul = número digitado da planilha do RI; preto = conta; verde = vem de outra aba; vermelho = check (deve dar Ok).",
    ]:
        r = E.texto(como, r, s)
    E.preparar(org, E.CORES_ABA["organizacao"], {"A": 3, "B": 30, "C": 12, "D": 60})
    org["B2"] = "Legenda de células"
    org["B2"].font = E.fonte(b=True, nome=E.TITULO, sz=13)
    for k, (nome, tipo, expl) in enumerate([
            ("Fórmula / padrão", FORMULA, "Conta feita a partir de outras células"), ("SOMA / total", SOMA, "Totais e subtotais (=)"),
            ("Input manual", INPUT, "Número histórico digitado da planilha do RI — fonte na coluna 'Fonte / nota'"),
            ("Check do modelo", CHECK, "Deve mostrar Ok"), ("Vem de outra aba", LINK, "Link (não editar aqui)")]):
        rr = 4 + k
        org.cell(rr, 2, nome).font = E.fonte({INPUT: E.AZUL, CHECK: E.VERMELHO, LINK: E.VERDE}.get(tipo, E.PRETO), b=tipo == SOMA)
        E.celula(org, f"C{rr}", 1000 if tipo != CHECK else "Ok", tipo, E.NUM if tipo != CHECK else None)
        E.nota(org, rr, 4, expl)
    E.preparar(info, E.CORES_ABA["organizacao"], {"A": 3, "B": 130})
    r = E.texto(info, 2, "Itaú Unibanco — informações e perguntas em aberto para a fase 2", True, sz=13) + 1
    for s in [
        "• Maior banco privado do Brasil: carteira de ~R$1,54 tri (set/26), 84% no Brasil; ROE recorrente 23,6% no 3T26; Basileia 15,4%.",
        "• Mix: PF R$500 bi (cartão R$153 bi, imobiliário R$159 bi, consignado R$84 bi), MPME R$320 bi, grandes empresas R$479 bi, AL R$244 bi.",
        "• Tendência 2025-26: carteira cresce ~10% a.a. puxada por imobiliário, consignado e MPME; NPL 90 estável perto de 1,9-2,0%,",
        "  mas o NPL 90 de MPME subiu de 1,8% (dez/25) para 2,1% (set/26) — ponto de atenção para o custo do crédito.",
        "• Rede física encolhendo rápido (agências -31% e caixas -32% desde 2024): base do ganho de eficiência.",
        "",
        "Para modelar (fase 2) — motores previstos, sem média histórica:",
        "• Carteira por produto = mercado do produto (BCB) × participação do Itaú; AL pelo câmbio e PIB dos países.",
        "• Margem = saldo médio × spread por produto; margem com mercado e capital de giro próprio pelo CDI.",
        "• Custo do crédito = NPL creation por segmento × severidade; cobertura alvo pela 4.966.",
        "• Despesas = colaboradores × custo por pessoa (inflação + produtividade) + tecnologia; serviços por linha (base de clientes × receita).",
        "• Dividendos = capital acima da meta de capital principal do banco (a confirmar no release do 3T26).",
        "",
        "Perguntas em aberto:",
        "• Spread e perda por produto: o RI não abre a margem por produto — calibrar pelas taxas do BCB (SGS) e pela teleconferência.",
        "• Teleconferência do 3T26 e guidance 2026/2027 (carteira, margem, custo do crédito, despesas) — trazer para a base de documentos.",
        "• Detalhe das despesas (pessoal × administrativas): nas notas do ITR (não está nas abas usadas aqui).",
    ]:
        r = E.texto(info, r, s)
    del H, OP


# ================================================================================== gerar
def gerar(antiga: Path, nova: Path, saida: Path) -> Path:
    E.usar_cores("EC7000", "F7A35C", "003A70")       # laranja Itaú; destaque azul-marinho
    F = Fontes(antiga, nova)
    wb = Workbook()
    como = wb.active
    como.title = "Como ler"
    org, info = wb.create_sheet("Organization"), wb.create_sheet("Information")
    hist, op, tri = wb.create_sheet("Histórico"), wb.create_sheet("Dados operacionais"), wb.create_sheet("Trimestral")
    H = historico(hist, F)
    OP = operacionais(op, F, H)
    trimestral(tri, F)
    textos(como, org, info, H, OP)
    saida.parent.mkdir(parents=True, exist_ok=True)
    wb.save(saida)
    return saida


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    hoje = dt.date.today()
    print(gerar(Path(sys.argv[1]), Path(sys.argv[2]), AQUI / f"ITUB4_modelo_{hoje:%Y-%m-%d}.xlsx"))
