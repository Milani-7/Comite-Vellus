"""Estilo dos modelos (docs/modelagem/PADRAO_MODELO.md) para openpyxl.

Legenda: fórmula preta · soma negrito · input manual azul · premissa azul com fundo amarelo e borda ·
check vermelho · vindo de outra aba verde. Cabeçalho verde-escuro (histórico) / verde-claro (projeção).
"""

from __future__ import annotations

from typing import Any

from openpyxl.comments import Comment
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.workbook.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet

FONTE = "Aptos Display"
TITULO = "Aptos Display"
AZUL, VERDE, VERMELHO, PRETO, BRANCO = "0000FF", "008000", "FF0000", "000000", "FFFFFF"
AMARELO = "FFFFCC"
# Cores da EMPRESA modelada (cabeçalhos, seções, abas). Cada modelo chama usar_cores() com a identidade visual
# da companhia; o padrão abaixo é neutro.
COR = {"escuro": "1F2937", "claro": "6B7280", "secao": "1F2937"}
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
FIO = Side(style="hair")
CAIXA = Border(left=FIO, right=FIO, top=FIO, bottom=FIO)
GROSSA = Side(style="medium")
CORES_ABA = {"organizacao": "1F2937", "build": "6B7280", "valuation": "1F2937", "demonstracoes": "6B7280",
             "texto": "1F2937"}


def usar_cores(escuro: str, claro: str, destaque: str | None = None) -> None:
    """Aplica a identidade visual da empresa: escuro = histórico/seções, claro = anos projetados."""
    COR.update(escuro=escuro, claro=claro, secao=escuro)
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
        c.border = CAIXA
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
    """Faixa de seção na cor principal da empresa (mesmo tom dos cabeçalhos), texto branco, com 'x' na coluna A
    (as linhas de baixo podem ser agrupadas com agrupar())."""
    ws.cell(linha, 1, "x").font = fonte()
    for col in range(2, ate_col + 1):
        ws.cell(linha, col).fill = PatternFill("solid", fgColor=COR["secao"])
        ws.cell(linha, col).font = fonte(BRANCO, b=True)
    ws.row_dimensions[linha].height = 18
    ws.cell(linha, 2, titulo)


def agrupar(ws: Worksheet, ini: int, fim: int, recolher: bool = False) -> None:
    """Agrupa as linhas ini..fim (botão +/− do Excel), como as seções do modelo-exemplo."""
    ws.sheet_properties.outlinePr.summaryBelow = False
    for r in range(ini, fim + 1):
        ws.row_dimensions[r].outline_level = 1
        ws.row_dimensions[r].hidden = recolher


def fecha_bloco(ws: Worksheet, linha: int, c0: int = 2, c1: int = 17) -> None:
    """Linha grossa embaixo de um bloco (separa os blocos da DRE como no modelo-exemplo)."""
    for col in range(c0, c1 + 1):
        c = ws.cell(linha, col)
        b = c.border
        c.border = Border(left=b.left, right=b.right, top=b.top, bottom=GROSSA)


def caixa(ws: Worksheet, r0: int, c0: int, titulo: str, linhas: list[tuple], larg: int = 2) -> dict[str, int]:
    """Tabela em caixa com título na faixa escura (Valuation/Summary).

    linhas: (chave, rótulo, valor, tipo, fmt, destaque). destaque=True põe a linha em negrito entre fios.
    Valor fica na última coluna da caixa (c0 + larg − 1). Devolve {chave: linha}.
    """
    c1 = c0 + larg - 1
    for col in range(c0, c1 + 1):
        c = ws.cell(r0, col)
        c.fill = PatternFill("solid", fgColor=COR["escuro"])
        c.font = fonte(BRANCO, b=True)
        c.border = Border(top=FINA, left=FINA if col == c0 else None, right=FINA if col == c1 else None)
    ws.cell(r0, c0, titulo).alignment = Alignment(horizontal="center")
    if larg > 1:
        ws.merge_cells(start_row=r0, start_column=c0, end_row=r0, end_column=c1)
    out: dict[str, int] = {}
    for i, (k, rot, val, tipo, fmt, dest) in enumerate(linhas):
        r = r0 + 1 + i
        out[k] = r
        ultima = i == len(linhas) - 1
        cr = ws.cell(r, c0, rot)
        cr.font = fonte(b=dest)
        if val is not None:
            celula(ws, f"{ws.cell(r, c1).column_letter}{r}", val, tipo, fmt, dest)
        for col in range(c0, c1 + 1):
            c = ws.cell(r, col)
            b = c.border
            topo = FINA if dest else b.top
            baixo = FINA if (dest or ultima) else b.bottom
            if tipo == PREMISSA and col == c1:
                topo, baixo = FIO if not dest else FINA, FIO if not (dest or ultima) else FINA
            c.border = Border(left=FINA if col == c0 else b.left, right=FINA if col == c1 else b.right, top=topo,
                              bottom=baixo)
    return out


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
        c = ws.cell(linha, col_nota, "Fonte / lógica da premissa")
        c.font = fonte(COR["escuro"], b=True)


def nota(ws: Worksheet, linha: int, col: int, texto: str) -> None:
    c = ws.cell(linha, col, texto if texto[:1] == "→" else "→ " + texto)
    c.font = fonte("404040", sz=10)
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
        font=Font(color="008000", bold=True)))


def texto(ws: Worksheet, linha: int, s: str, negrito: bool = False, cor: str = PRETO, col: int = 2,
          sz: float = 11) -> int:
    c = ws.cell(linha, col, s)
    c.font = fonte(cor, b=negrito, sz=sz, nome=TITULO if negrito else FONTE)
    c.alignment = Alignment(wrap_text=True, vertical="top")
    return linha + 1


def pele(wb: Any, pular: tuple[str, ...] = ()) -> None:
    """Uniformiza a pasta inteira no padrão do modelo-exemplo: fonte Aptos Display, seções na cor
    principal com 'x', sem linhas de grade. Usado também nas abas que o usuário editou (só formato; valores e
    fórmulas intactos)."""
    escuro = COR["escuro"].upper()
    for ws in wb.worksheets:
        if ws.title in pular:
            continue
        ws.sheet_view.showGridLines = False
        for row in ws.iter_rows():
            a = row[0]
            secao_ = a.value == "*" and len(row) > 1 and row[1].fill is not None and \
                row[1].fill.fill_type == "solid" and str(row[1].fill.fgColor.rgb).upper().endswith(escuro)
            if secao_:
                a.value = "x"
            for c in row:
                if c.font is not None and c.font.name != FONTE:
                    f = c.font
                    c.font = Font(name=FONTE, size=f.sz, bold=f.b, italic=f.i, underline=f.u, color=f.color)
                if secao_ and c.fill is not None and c.fill.fill_type == "solid":
                    c.fill = PatternFill("solid", fgColor=COR["secao"])
                    c.font = fonte(BRANCO, b=True)


def copiar_aba(origem: Worksheet, wb: Workbook, posicao: int | None = None) -> Worksheet:
    """Copia uma aba de outro arquivo para wb, exatamente como está (valores, fórmulas, estilos, mesclagens,
    larguras, alturas, formatação condicional e vista). Substitui a aba de mesmo nome, se existir.

    Uso: preservar uma aba que o usuário editou à mão quando o modelo é gerado de novo.
    """
    from copy import copy

    nome = origem.title
    if nome in wb.sheetnames:
        idx = wb.sheetnames.index(nome)
        del wb[nome]
        posicao = idx if posicao is None else posicao
    ws = wb.create_sheet(nome, posicao)
    for linha in origem.iter_rows():
        for c in linha:
            if c.__class__.__name__ == "MergedCell":
                continue
            n = ws.cell(c.row, c.column)
            n.value = c.value
            if c.data_type == "e":
                n.data_type = "e"
            if c.has_style:
                n.font, n.fill, n.border = copy(c.font), copy(c.fill), copy(c.border)
                n.alignment, n.protection = copy(c.alignment), copy(c.protection)
                n.number_format = c.number_format
            if c.hyperlink:
                n.hyperlink = copy(c.hyperlink)
            if c.comment:
                n.comment = copy(c.comment)
    for m in origem.merged_cells.ranges:
        ws.merge_cells(str(m))
    for k, d in origem.column_dimensions.items():
        nd = ws.column_dimensions[k]
        nd.width, nd.hidden, nd.outlineLevel = d.width, d.hidden, d.outlineLevel
        nd.min, nd.max = d.min, d.max
    for k, d in origem.row_dimensions.items():
        nd = ws.row_dimensions[k]
        nd.height, nd.hidden, nd.outlineLevel = d.height, d.hidden, d.outlineLevel
    for faixa in origem.conditional_formatting:
        for regra in faixa.rules:
            ws.conditional_formatting.add(str(faixa.sqref), copy(regra))
    for dv in origem.data_validations.dataValidation:
        ws.add_data_validation(copy(dv))
    ws.sheet_properties.tabColor = copy(origem.sheet_properties.tabColor)
    ws.sheet_view.showGridLines = origem.sheet_view.showGridLines
    ws.sheet_view.zoomScale = origem.sheet_view.zoomScale
    ws.freeze_panes = origem.freeze_panes
    return ws


def sem_emoji(wb: Workbook) -> None:
    """Tira emojis (🟢 🟡 🔴 ⚠️ …) de todas as células: no Excel eles viram bolinhas coloridas sem sentido.
    Confiança de premissa se escreve por extenso ("Confiança alta: …")."""
    import re

    emo = re.compile("[\U0001F000-\U0001FFFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]\\s?")
    for ws in wb.worksheets:
        for linha in ws.iter_rows():
            for c in linha:
                if isinstance(c.value, str) and emo.search(c.value):
                    c.value = emo.sub("", c.value).rstrip()
