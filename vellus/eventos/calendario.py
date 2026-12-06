"""Calendário de eventos: Copom, resultados (ITR/DFP), data-com e reajuste da RAP.

Tudo sai de dados (nada digitado à mão):
- Copom: datas das últimas reuniões pela API de comunicados do BCB; a próxima é ESTIMADA pelo intervalo mediano
  (o BCB não oferece o calendário futuro em formato aberto e estável).
- Resultados: data em que a empresa entregou o mesmo trimestre no ano anterior + 1 ano (ESTIMADA); sem histórico,
  o prazo legal (ITR: 45 dias após o trimestre; DFP: 3 meses após o ano).
- Data-com: proventos já anunciados na B3 com data-com futura (OFICIAL).
- RAP: o ciclo da ANEEL começa em 1º de julho (resolução homologatória sai no fim de junho).
- Leilões de transmissão e mudanças tributárias: sem fonte gratuita estruturada; chegam pelas notícias de macro.
"""

from __future__ import annotations

import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.eventos.coleta import universo_ativo
from vellus.fontes.base import get
from vellus.indicadores.contabil import nome_trimestre

URL_COPOM = "https://www.bcb.gov.br/api/servico/sitebcb/copom/comunicados"
COLUNAS = ["data", "evento", "ticker", "descricao", "estimada", "fonte"]


def reunioes_copom(n: int = 10) -> pd.DataFrame:
    r = get(URL_COPOM, params={"quantidade": n}, timeout=20)
    r.raise_for_status()
    df = pd.DataFrame(r.json()["conteudo"])
    df["data"] = pd.to_datetime(df["dataReferencia"])
    return df.sort_values("data")


def proximo_copom(hoje: pd.Timestamp) -> list[dict]:
    """Próxima reunião ESTIMADA pelo calendário do ano anterior: o Copom repete o padrão de 8 reuniões por ano
    (fim de jan, meados de mar, início de mai, meados de jun, fim de jul, meados de set, início de nov,
    meados de dez)."""
    try:
        df = reunioes_copom(14)
    except Exception as e:  # noqa: BLE001
        return [{"data": pd.NaT, "evento": "Copom", "ticker": "", "descricao": f"calendário indisponível ({e})",
                 "estimada": True, "fonte": "BCB"}]
    ult = df.iloc[-1]
    linhas = [{"data": ult["data"], "evento": "Copom (última)", "ticker": "", "descricao": ult["titulo"],
               "estimada": False, "fonte": "BCB"}]
    ref = ult["data"]
    for i in range(2):  # as duas próximas
        um_ano = ref - pd.DateOffset(years=1) + pd.Timedelta(days=3)
        depois = df[df["data"] > um_ano]
        if len(depois):
            prox = depois["data"].iloc[0] + pd.DateOffset(years=1)
            base = f"mesma reunião de {depois['data'].iloc[0]:%d/%m/%Y} + 1 ano"
        else:
            prox = ref + pd.Timedelta(days=int(df["data"].diff().dt.days.median()))
            base = "intervalo mediano"
        prox = prox + pd.Timedelta(days=(2 - prox.weekday() + 3) % 7 - 3)  # quarta-feira mais próxima (decisão)
        linhas.append({"data": prox, "evento": "Copom", "ticker": "",
                       "descricao": f"{int(ult['nro_reuniao']) + 1 + i}ª reunião (estimada: {base})",
                       "estimada": True, "fonte": "BCB (estimativa)"})
        ref = prox
    return linhas


def proximos_resultados(arm: Armazem, hoje: pd.Timestamp) -> list[dict]:
    docs = arm.ler("documentos_cvm")
    uni = universo_ativo(arm)
    docs = docs[docs["cnpj"].isin(uni["cnpj"])]
    out = []
    for _, u in uni.iterrows():
        d = docs[docs["cnpj"] == u["cnpj"]]
        if not len(d):
            continue
        ultimo = d["dt_refer"].max()
        prox = ultimo + pd.offsets.QuarterEnd(1)
        tipo = "DFP" if prox.month == 12 else "ITR"
        ano_ant = d[(d["dt_refer"] == prox - pd.DateOffset(years=1) + pd.offsets.MonthEnd(0)) & (d["versao"] == 1)]
        if len(ano_ant):
            data = ano_ant["data_divulgacao"].min() + pd.DateOffset(years=1)
            base = "mesma época do ano passado"
        else:
            data = prox + (pd.DateOffset(months=3) if tipo == "DFP" else pd.Timedelta(days=45))
            base = "prazo legal"
        rotulo = "4T" + f"{prox.year % 100:02d} / ano" if tipo == "DFP" else nome_trimestre(prox)
        data = pd.Timestamp(data).normalize()
        if data < hoje:  # já devia ter saído: avisa no calendário (não é alerta: pode ser só calendário diferente)
            out.append({"data": hoje, "evento": f"Resultado {tipo} atrasado?", "ticker": u["ticker"],
                        "descricao": f"{rotulo}: esperado por volta de {data:%d/%m} ({base})", "estimada": True,
                        "fonte": "CVM"})
            continue
        out.append({"data": data, "evento": f"Resultado {tipo}", "ticker": u["ticker"],
                    "descricao": f"{rotulo} (estimada: {base})", "estimada": True, "fonte": "CVM"})
    return out


def datas_com(arm: Armazem, hoje: pd.Timestamp) -> list[dict]:
    if not arm.existe("proventos"):
        return []
    p = arm.ler("proventos")
    p = p[p["data_com"] >= hoje]
    uni = arm.ler("universo")
    uni = uni[(uni["data_universo"] == uni["data_universo"].max()) & (uni["motivo_fora"] == "")]
    mapa = uni.dropna(subset=["ticker"]).set_index("nome_pregao")["ticker"]
    p = p[p["nome_pregao"].isin(mapa.index)]
    return [{"data": r.data_com, "evento": "Data-com", "ticker": mapa[r.nome_pregao],
             "descricao": f"{r.tipo} {r.classe}: R$ {r.valor_por_acao:.4f}".replace(".", ","),
             "estimada": False, "fonte": "B3"} for r in p.itertuples()]


def rap(hoje: pd.Timestamp) -> list[dict]:
    ano = hoje.year if hoje < pd.Timestamp(hoje.year, 7, 1) else hoje.year + 1
    return [{"data": pd.Timestamp(ano, 7, 1), "evento": "Reajuste da RAP",
             "ticker": "transmissão", "descricao": "início do ciclo ANEEL jul–jun (resolução sai no fim de junho)",
             "estimada": False, "fonte": "ANEEL (regra do ciclo)"}]


def calendario(arm: Armazem, hoje: pd.Timestamp, dias: int = 45) -> pd.DataFrame:
    """Eventos de hoje até hoje + `dias` (e a última reunião do Copom, para contexto)."""
    hoje = pd.Timestamp(hoje).normalize()
    linhas = proximo_copom(hoje) + proximos_resultados(arm, hoje) + datas_com(arm, hoje) + rap(hoje)
    df = pd.DataFrame(linhas, columns=COLUNAS)
    fim = hoje + pd.Timedelta(days=dias)
    manter = df["data"].isna() | ((df["data"] >= hoje) & (df["data"] <= fim)) | (df["evento"] == "Copom (última)")
    return df[manter].sort_values("data", na_position="first").reset_index(drop=True)
