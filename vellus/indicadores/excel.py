"""Excel do comitê: uma aba por assunto, números formatados, nomes em português.

Abas: Ranking · Decomposição · Macro · Bancos · Holdings · Transmissão · Mercado · Leituras · Dicionário · Saúde
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from vellus.config import RAIZ
from vellus.indicadores.calculo import IND_BANCOS, IND_CVM, IND_HOLDING, IND_MODALIDADES, Resultado
from vellus.indicadores.dicionario import FORMATO, NOME, D

if TYPE_CHECKING:
    from vellus.pontuacao.motor import Notas

FMT = {"num0": "0", "pct": "0.0%", "x": '0.00"x"', "brl": '#,##0.0,,," bi";-#,##0.0,,," bi"', "num": "0.00",
       "data": "dd/mm/yyyy"}
CABECALHO = PatternFill("solid", fgColor="1F3864")
MERCADO = ["preco", "valor_mercado", "liquidez_21d", "volatilidade_1a", "beta_1a", "retorno_1m", "retorno_3m",
           "retorno_12m", "momentum_12_1", "momentum_rel_setor", "drawdown_52s", "dy_12m", "dy_12m_liquido",
           "faca_caindo"]
VAL_BANCO = ["pvp", "pl_preco_lucro", "dy_12m", "pvp_justo", "gap_pvp", "retorno_implicito", "retorno_vs_cdi"]
VAL_TRANS = ["pvp", "pl_preco_lucro", "ev_ebitda", "ev_fco", "dy_12m", "spread_dy_ntnb"]
ID = ["ticker", "nome", "perfil", "data_ref"]
NOMES_ID = {"ticker": "Ticker", "nome": "Empresa", "perfil": "Perfil", "data_ref": "Data-base", "setor": "Setor",
            "aviso": "Aviso", "maior_modalidade": "Maior modalidade",
            "modalidade_mais_cresce": "Modalidade que mais cresce",
            "alerta_concentracao": "Alerta de concentração", "pct_transmissao": "% transmissão (estimado)",
            "participacoes": "Participações contadas", "fonte_fundamentos": "Fonte dos fundamentos"}
FORMATO_EXTRA = {"data_ref": "data", "preco": "num", "pct_transmissao": "pct", "valor_mercado": "brl",
                 "liquidez_21d": "brl", "pvp_justo": "x", "ke": "pct", "g": "pct", "roe_sustentavel": "pct"}


def _aba(w: pd.ExcelWriter, nome: str, df: pd.DataFrame, formatos: dict[str, str]) -> None:
    df = df.copy()
    for c in df.columns:  # Excel não guarda fuso nem objetos
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            df[c] = pd.to_datetime(df[c]).dt.tz_localize(None)
    df.to_excel(w, sheet_name=nome, index=False)
    ws = w.sheets[nome]
    for j, col in enumerate(df.columns, start=1):
        letra = get_column_letter(j)
        cel = ws.cell(row=1, column=j)
        cel.value = NOMES_ID.get(col) or NOME.get(col) or col
        cel.font, cel.fill = Font(bold=True, color="FFFFFF"), CABECALHO
        cel.alignment = Alignment(wrap_text=True, vertical="center")
        fmt = formatos.get(col) or FORMATO.get(col) or FORMATO_EXTRA.get(col)
        if fmt in FMT:
            for i in range(2, len(df) + 2):
                ws.cell(row=i, column=j).number_format = FMT[fmt]
        largura = max([len(str(cel.value)) * 0.6, *(len(str(v)) for v in df[col].head(50))], default=10)
        ws.column_dimensions[letra].width = min(max(10, largura + 2), 45)
    ws.row_dimensions[1].height = 45
    ws.freeze_panes = "B2"


def _colunas(emp: pd.DataFrame, cols: list[str]) -> list[str]:
    return [c for c in cols if c in emp.columns]


RANKING = ["rank_geral", "ticker", "nome", "setor", "perfil", "nota", "confianca", "quadrante", "bate_cdi",
           "no_top", "nota_valor", "nota_qualidade", "nota_momento", "nota_dividendo", "nota_risco", "nota_eventos",
           "retorno_implicito", "hurdle_calculo", "confianca_porque", "excluido", "motivo_exclusao", "porque_valor",
           "porque_qualidade", "porque_momento", "porque_dividendo", "porque_risco"]
NOMES_RANKING = {"rank_geral": "#", "nota": "Nota", "confianca": "Confiança", "quadrante": "Quadrante",
                 "bate_cdi": "Bate o CDI?", "no_top": "No top (histerese)", "nota_valor": "Valor",
                 "nota_qualidade": "Qualidade", "nota_momento": "Momento", "nota_dividendo": "Dividendo",
                 "nota_risco": "Risco", "nota_eventos": "Eventos", "hurdle_calculo": "Cálculo do hurdle",
                 "confianca_porque": "Por que essa confiança", "excluido": "Excluído?",
                 "motivo_exclusao": "Motivo da exclusão", "porque_valor": "Valor: o que pesou",
                 "porque_qualidade": "Qualidade: o que pesou", "porque_momento": "Momento: o que pesou",
                 "porque_dividendo": "Dividendo: o que pesou", "porque_risco": "Risco: o que pesou"}


def _ranking(w: pd.ExcelWriter, n: Notas) -> None:
    t = n.notas.sort_values(["excluido", "rank_geral", "nota"], ascending=[True, True, False])
    t = t[[c for c in RANKING if c in t.columns]]
    _aba(w, "Ranking", t, {c: "num0" for c in t.columns if c.startswith("nota")})
    ws = w.sheets["Ranking"]
    for j, c in enumerate(t.columns, start=1):
        ws.cell(row=1, column=j).value = NOMES_RANKING.get(c, ws.cell(row=1, column=j).value)
        if c.startswith("porque") or c in ("hurdle_calculo", "motivo_exclusao", "confianca_porque"):
            ws.column_dimensions[get_column_letter(j)].width = 60
    cores = {"OPORTUNIDADE": "C6EFCE", "ARMADILHA DE VALOR": "FFC7CE", "QUALIDADE": "DDEBF7", "EVITAR": "EDEDED"}
    jq = list(t.columns).index("quadrante") + 1
    for i, q in enumerate(t["quadrante"], start=2):
        if q in cores:
            ws.cell(row=i, column=jq).fill = PatternFill("solid", fgColor=cores[q])
    f = n.fatores.copy()
    f["nome_indicador"] = f["indicador"].map(NOME).fillna(f["indicador"])
    f = f[["ticker", "setor", "pilar", "nome_indicador", "leitura", "sentido", "peso", "valor", "nota_pares",
           "nota_hist", "nota", "n_pares"]].sort_values(["setor", "ticker", "pilar"])
    _aba(w, "Decomposição", f, {"nota_pares": "num0", "nota_hist": "num0", "nota": "num0", "valor": "num"})
    nomes = {"pilar": "Pilar", "nome_indicador": "Fator", "leitura": "Leitura", "sentido": "Sentido (+1 maior melhor)",
             "peso": "Peso no pilar", "valor": "Valor", "nota_pares": "Nota vs pares", "nota_hist": "Nota vs histórico",
             "nota": "Nota do fator", "n_pares": "Nº de pares"}
    ws = w.sheets["Decomposição"]
    for j, c in enumerate(f.columns, start=1):
        ws.cell(row=1, column=j).value = nomes.get(c, ws.cell(row=1, column=j).value)
    ws.auto_filter.ref = ws.dimensions


def exportar(res: Resultado, notas: Notas | None = None, pasta: Path | None = None,
             extras: dict[str, pd.DataFrame] | None = None, monitor: Any = None, nome: str | None = None) -> Path:
    """Excel do comitê. `extras`: abas adicionais (Eventos, Calendário, Resultados). `monitor`: abas da carteira —
    SÓ na cópia privada enviada pelo Telegram (o repositório é público)."""
    pasta = pasta or RAIZ / "saida"
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / (nome or f"comite_{res.data:%Y-%m-%d}.xlsx")
    emp = res.empresas
    with pd.ExcelWriter(arq, engine="openpyxl") as w:
        if monitor is not None and len(monitor.posicoes):
            _carteira(w, monitor)
        if notas is not None:
            _ranking(w, notas)
        for nome_aba, df in (extras or {}).items():
            if df is not None and len(df):
                _aba(w, nome_aba, df, {})
        # Macro: foto do dia + histórico de 36 meses
        m = res.macro
        foto = pd.DataFrame([{"Indicador": k, "Valor": v} for k, v in m.items() if k != "data"])
        _aba(w, "Macro", foto, {})
        ws = w.sheets["Macro"]
        for i, (k, v) in enumerate(m.items(), start=1):
            if isinstance(v, float) and k != "data":
                ws.cell(row=i, column=2).number_format = FMT["pct"]
        hist = res.macro_hist.copy()
        hist.to_excel(w, sheet_name="Macro", index=False, startcol=3)
        for j, c in enumerate(hist.columns, start=4):
            ws.cell(row=1, column=j).font = Font(bold=True)
            if pd.api.types.is_float_dtype(hist[c]):
                for i in range(2, len(hist) + 2):
                    ws.cell(row=i, column=j).number_format = FMT["pct"]
        ws.column_dimensions["A"].width = 28

        b = emp[emp["setor"] == "bancos"]
        _aba(w, "Bancos", b[_colunas(b, ID + VAL_BANCO + IND_BANCOS + IND_MODALIDADES + [
            "ke", "g", "roe_sustentavel", "maior_modalidade", "modalidade_mais_cresce", "alerta_concentracao",
            "aviso"])], {})
        h = emp[emp["setor"] == "holding_banco"]
        _aba(w, "Holdings", h[_colunas(h, ID + ["valor_mercado", "desconto_holding", "participacoes", "pvp",
                                                "pl_preco_lucro", "dy_12m"] + IND_HOLDING)], {})
        t = emp[emp["setor"] == "transmissao"]
        _aba(w, "Transmissão", t[_colunas(t, ID + ["pct_transmissao"] + VAL_TRANS + IND_CVM)], {})
        _aba(w, "Mercado", emp[_colunas(emp, ["ticker", "nome", "setor", "perfil"] + MERCADO)], {})

        lei = res.leituras.copy()
        lei["nome_indicador"] = lei["indicador"].map(NOME).fillna(lei["indicador"])
        cols = ["ticker", "setor", "perfil", "nome_indicador", "indicador", "frequencia", "data", "nivel",
                "delta_tri", "delta_ano", "seg_derivada", "z_hist", "n_hist", "pct_pares", "n_pares", "regime",
                "regime_misto"]
        lei = lei[_colunas(lei, cols)].sort_values(["setor", "ticker", "indicador"])
        _aba(w, "Leituras", lei, {"data": "data", "z_hist": "num", "pct_pares": "pct"})
        ws = w.sheets["Leituras"]
        nomes = {"nome_indicador": "Indicador", "indicador": "Código", "frequencia": "Frequência", "data": "Data",
                 "nivel": "Nível", "delta_tri": "Δ trimestre (3 meses)", "delta_ano": "Δ 12 meses",
                 "seg_derivada": "2ª derivada", "z_hist": "z-score (próprio histórico)",
                 "n_hist": "Pontos no histórico",
                 "pct_pares": "Percentil entre pares", "n_pares": "Nº de pares", "regime": "Regime contábil",
                 "regime_misto": "Histórico corta regime"}
        for j, c in enumerate(lei.columns, start=1):
            ws.cell(row=1, column=j).value = nomes.get(c, ws.cell(row=1, column=j).value)
        # nível e deltas no formato do próprio indicador
        pos = {c: j for j, c in enumerate(lei.columns, start=1)}
        for i, ind in enumerate(lei["indicador"], start=2):
            fmt = FMT.get(FORMATO.get(ind, "num"), FMT["num"])
            for c in ("nivel", "delta_tri", "delta_ano", "seg_derivada"):
                if c in pos:
                    ws.cell(row=i, column=pos[c]).number_format = fmt
        ws.auto_filter.ref = ws.dimensions

        dic = pd.DataFrame([{"Código": k, "Indicador": v[0], "Fórmula": v[1], "Fonte": v[2],
                             "Sentido (pontuação)": {1: "maior é melhor", -1: "menor é melhor", 0: "contexto"}[v[4]]}
                            for k, v in D.items()])
        _aba(w, "Dicionário", dic, {})
        w.sheets["Dicionário"].column_dimensions["C"].width = 80

        todos = res.alertas + (notas.alertas + notas.mudancas if notas is not None else [])
        saude = pd.DataFrame({"Alerta": todos or ["nenhum alerta"]})
        _aba(w, "Saúde", saude, {})
        ws = w.sheets["Saúde"]
        ws.column_dimensions["A"].width = 120
        res.saude.to_excel(w, sheet_name="Saúde", index=False, startcol=2)
        for j in range(3, 7):
            ws.column_dimensions[get_column_letter(j)].width = 16
    return arq


def _carteira(w: pd.ExcelWriter, m: Any) -> None:
    p = m.posicoes.rename(columns={"ticker": "Ticker", "setor": "Setor", "quantidade": "Quantidade (base de hoje)",
                                   "preco_medio": "Preço médio", "preco": "Preço", "valor": "Valor (R$)",
                                   "peso": "Peso", "resultado_pct": "Resultado (preço)", "resultado_rs":
                                   "Resultado (R$)", "proventos_recebidos": "Proventos recebidos (R$)",
                                   "nota": "Nota", "quadrante": "Quadrante", "status": "Status",
                                   "motivos": "Por quê", "tese": "Tese"})
    _aba(w, "Carteira", p, {"Peso": "pct", "Resultado (preço)": "pct", "Nota": "num0", "Preço": "num",
                            "Preço médio": "num", "Valor (R$)": "num", "Resultado (R$)": "num",
                            "Proventos recebidos (R$)": "num"})
    ws = w.sheets["Carteira"]
    lin = len(p) + 3
    for k, v in m.totais.items():
        ws.cell(row=lin, column=1).value, ws.cell(row=lin, column=2).value = k, v
        lin += 1
    d = m.desempenho.rename(columns={"periodo": "Período", "carteira": "Carteira", "cdi_liquido": "CDI líquido",
                                     "ibovespa": "Ibovespa", "setor": "Setor"})
    _aba(w, "Desempenho", d, {c: "pct" for c in ["Carteira", "CDI líquido", "Ibovespa", "Setor"]})
    ws = w.sheets["Desempenho"]
    a = m.atribuicao.rename(columns={"ticker": "Ticker", "preco_rs": "Preço (R$)", "proventos_rs": "Proventos (R$)",
                                     "total_rs": "Total (R$)"})
    a.to_excel(w, sheet_name="Desempenho", index=False, startrow=len(d) + 3)
    extra = [("Gatilhos", m.gatilhos), ("Política e trocas", pd.DataFrame(
        {"Item": [*m.politica, *m.trocas] or ["nada fora da política; nenhuma troca sugerida"]}))]
    for nome, df in extra:
        if len(df):
            _aba(w, nome, df, {})
            w.sheets[nome].column_dimensions["A"].width = 100 if nome != "Gatilhos" else 12


def resumo_texto(res: Resultado) -> str:
    m: dict[str, Any] = res.macro
    e = res.empresas
    return (f"Indicadores de {res.data:%d/%m/%Y}: {len(e)} empresas "
            f"({(e['setor'] == 'bancos').sum()} bancos, {(e['setor'] == 'holding_banco').sum()} holdings, "
            f"{(e['setor'] == 'transmissao').sum()} transmissoras); {len(res.leituras)} leituras; "
            f"juros {m['regime_juros']}, crédito {m['regime_credito']}; {len(res.alertas)} alertas")
