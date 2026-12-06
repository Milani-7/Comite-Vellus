"""Estilo dos modelos (docs/modelagem/PADRAO_MODELO.md) para openpyxl.

Legenda: fórmula preta · soma negrito · input manual azul · premissa azul com fundo amarelo e borda ·
check vermelho · vindo de outra aba verde. Cabeçalho verde-escuro (histórico) / verde-claro (projeção).
"""

from __future__ import annotations

from typing import Any

from openpyxl.comments import Comment
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.worksheet import Worksheet

FONTE = "Aptos Narrow"
TITULO = "Aptos Display"
AZUL, VERDE, VERMELHO, PRETO, BRANCO = "0000FF", "008000", "FF0000", "000000", "FFFFFF"
AMARELO = "FFFFCC"
# Cores da EMPRESA modelada (cabeçalhos, seções, abas). Cada modelo chama usar_cores() com a identidade visual
# da companhia; o padrão abaixo é neutro.
COR = {"escuro": "1F2937", "claro": "6B7280"}
NUM = "#,##0_);\\(#,##0\\);\\–_);\\–_)"
NUM1 = "#,##0.0_);\\(#,##0.0\\);\\–_);\\–_)"
NUM2 = "#,##0.00_);\\(#,##0.00\\);\\–_);\\–_)"
PCT = "0.0%"
MULT = '0.0"x"'
ANO_E = 'General"e"'
FINA = Side(style="thin")
TB = Border(top=FINA, bottom=FINA)
CIMA = Border(top=FINA)
BAIXO = Border(bottom=FINA)
CORES_ABA = {"organizacao": "1F2937", "build": "6B7280", "valuation": "1F2937", "demonstracoes": "6B7280",
             "texto": "1F2937"}


def usar_cores(escuro: str, claro: str, destaque: str | None = None) -> None:
    """Aplica a identidade visual da empresa: escuro = histórico/seções, claro = anos projetados."""
    COR.update(escuro=escuro, claro=claro)
    CORES_ABA.update(organizacao=escuro, texto=escuro, demonstracoes=escuro, valuation=destaque or claro,
                     build=claro)

# tipos de célula
FORMULA, SOMA, INPUT, PREMISSA, CHECK, LINK, PCT_LINHA = "f", "s", "i", "p", "c", "l", "pct"


def fonte(cor: str = PRETO, b: bool = False, i: bool = False, nome: str = FONTE, sz: float = 11) -> Font:
    return Font(name=nome, size=sz, bold=b, italic=i, color=cor)


def celula(ws: Worksheet, ref: str, valor: Any, tipo: str = FORMULA, fmt: str | None = NUM,
           negrito: bool = False, nota: str | None = None) -> None:
    c = ws[ref]
    c.value = valor
    cor = {INPUT: AZUL, PREMISSA: AZUL, CHECK: VERMELHO, LINK: VERDE}.get(tipo, PRETO)
    c.font = fonte(cor, b=negrito or tipo == SOMA, i=tipo == PCT_LINHA)
    if tipo == PREMISSA:
        c.fill = PatternFill("solid", fgColor=AMARELO)
        c.border = TB
    if fmt:
        c.number_format = fmt
    if nota:
        c.comment = Comment(nota, "Comitê Vellus", width=320, height=140)


def rotulo(ws: Worksheet, linha: int, texto: str, negrito: bool = False, italico: bool = False,
           recuo: int = 0, borda: Border | None = None) -> None:
    c = ws.cell(linha, 2, texto)
    c.font = fonte(PRETO, b=negrito, i=italico, nome=TITULO if negrito else FONTE)
    if recuo:
        c.alignment = Alignment(indent=recuo)
    if borda:
        c.border = borda


def secao(ws: Worksheet, linha: int, titulo: str, ate_col: int = 17) -> None:
    ws.cell(linha, 1, "*").font = fonte()
    for col in range(2, ate_col + 1):
        ws.cell(linha, col).fill = PatternFill("solid", fgColor=COR["escuro"])
    c = ws.cell(linha, 2, titulo)
    c.font = fonte(BRANCO, b=True, nome=TITULO)


def cabecalho(ws: Worksheet, linha: int, titulo: str, anos: list[int | str], n_hist: int, col0: int = 3,
              col_nota: int | None = None) -> None:
    c = ws.cell(linha, 2, titulo)
    c.font = fonte(BRANCO, b=True)
    c.fill = PatternFill("solid", fgColor=COR["escuro"])
    for k, ano in enumerate(anos):
        c = ws.cell(linha, col0 + k, ano)
        c.font = fonte(BRANCO, b=True)
        proj = k >= n_hist
        c.fill = PatternFill("solid", fgColor=COR["claro"] if proj else COR["escuro"])
        c.alignment = Alignment(horizontal="right")
        if proj and isinstance(ano, int):
            c.number_format = ANO_E
    if col_nota:
        c = ws.cell(linha, col_nota, "Fonte / nota")
        c.font = fonte(BRANCO, b=True)
        c.fill = PatternFill("solid", fgColor=COR["escuro"])


def nota(ws: Worksheet, linha: int, col: int, texto: str) -> None:
    c = ws.cell(linha, col, texto)
    c.font = fonte("595959", i=True, sz=10)
    c.alignment = Alignment(wrap_text=False)


def preparar(ws: Worksheet, cor: str, larguras: dict[str, float], congelar: str | None = None,
             zoom: int = 85) -> None:
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = zoom
    ws.sheet_properties.tabColor = cor
    for col, w in larguras.items():
        ws.column_dimensions[col].width = w
    if congelar:
        ws.freeze_panes = congelar


def checks_condicionais(ws: Worksheet, faixa: str) -> None:
    primeira = faixa.split(":")[0]
    ws.conditional_formatting.add(faixa, FormulaRule(
        formula=[f'NOT(ISERROR(SEARCH("Error",{primeira})))'], font=Font(color=BRANCO, bold=True),
        fill=PatternFill("solid", fgColor="C00000")))
    ws.conditional_formatting.add(faixa, FormulaRule(
        formula=[f'OR(NOT(ISERROR(SEARCH("Ok",{primeira}))),NOT(ISERROR(SEARCH("In Balance",{primeira}))))'],
        font=Font(color="006100", bold=True), fill=PatternFill("solid", fgColor="C6EFCE")))


def texto(ws: Worksheet, linha: int, s: str, negrito: bool = False, cor: str = PRETO, col: int = 2,
          sz: float = 11) -> int:
    c = ws.cell(linha, col, s)
    c.font = fonte(cor, b=negrito, sz=sz, nome=TITULO if negrito else FONTE)
    c.alignment = Alignment(wrap_text=True, vertical="top")
    return linha + 1
