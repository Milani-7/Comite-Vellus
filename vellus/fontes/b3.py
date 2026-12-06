"""FONTE: B3 — COTAHIST (série histórica oficial), cadastro/classificação setorial e proventos.

COTAHIST: arquivo texto de largura fixa (245 colunas), layout publicado pela B3
("SeriesHistoricas_Layout.pdf"). Só registros tipo 01, mercado à vista (TPMERC 010).
"""

from __future__ import annotations

import base64
import datetime as dt
import io
import json
import zipfile
from typing import Any

import pandas as pd

from vellus.fontes.base import Verificacao, baixar, get, medir

URL_ANUAL = "https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_A{ano}.ZIP"
URL_DIARIO = "https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_D{data:%d%m%Y}.ZIP"
LISTADOS = "https://sistemaswebb3-listados.b3.com.br/listedCompaniesProxy/CompanyCall/{metodo}/{param}"
TABELAS = "https://arquivos.b3.com.br/tabelas/table/{nome}/{data:%Y-%m-%d}/{pagina}"

# (nome, início, fim) — posições 1-indexadas do layout oficial
LAYOUT = [
    ("tipreg", 1, 2),
    ("data", 3, 10),
    ("codbdi", 11, 12),
    ("ticker", 13, 24),
    ("tpmerc", 25, 27),
    ("nome", 28, 39),
    ("especificacao", 40, 49),
    ("abertura", 57, 69),
    ("maxima", 70, 82),
    ("minima", 83, 95),
    ("media", 96, 108),
    ("fechamento", 109, 121),
    ("negocios", 148, 152),
    ("quantidade", 153, 170),
    ("volume", 171, 188),
    ("fator", 211, 217),
    ("isin", 231, 242),
]
PRECOS = ["abertura", "maxima", "minima", "media", "fechamento", "volume"]


def ler_cotahist(conteudo: bytes, tickers: set[str] | None = None) -> pd.DataFrame:
    """Converte um COTAHIST (zip) em tabela. Preços em R$ (o arquivo traz 2 casas implícitas)."""
    with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
        texto = z.read(z.namelist()[0]).decode("latin-1")
    linhas = [li for li in texto.splitlines() if li[:2] == "01" and li[24:27] == "010"]
    if tickers:
        linhas = [li for li in linhas if li[12:24].strip() in tickers]
    reg = {nome: [li[i - 1 : f].strip() for li in linhas] for nome, i, f in LAYOUT}
    df = pd.DataFrame(reg)
    if not len(df):
        return df
    df["data"] = pd.to_datetime(df["data"], format="%Y%m%d")
    for c in PRECOS:
        df[c] = pd.to_numeric(df[c]) / 100
    for c in ("negocios", "quantidade", "fator"):
        df[c] = pd.to_numeric(df[c])
    df["data_divulgacao"] = df["data"]  # publicado no fim do próprio pregão
    return df.drop(columns=["tipreg", "tpmerc"])


def cotahist_ano(ano: int, tickers: set[str] | None = None) -> pd.DataFrame:
    caminho, _ = baixar(URL_ANUAL.format(ano=ano), max_idade_h=None if ano == dt.date.today().year else 24 * 365)
    return ler_cotahist(caminho.read_bytes(), tickers)


def cotahist_dia(data: dt.date, tickers: set[str] | None = None) -> pd.DataFrame:
    r = get(URL_DIARIO.format(data=data), timeout=120)
    if r.status_code != 200 or r.content[:2] != b"PK":
        return pd.DataFrame()
    return ler_cotahist(r.content, tickers)


# =============================================================
# CADASTRO / CLASSIFICAÇÃO / PROVENTOS (site de empresas listadas)
# =============================================================
def _b64(d: dict) -> str:
    return base64.b64encode(json.dumps(d, separators=(",", ":")).encode()).decode()


def _listados(metodo: str, params: dict) -> Any:
    r = get(LISTADOS.format(metodo=metodo, param=_b64(params)), timeout=60)
    r.raise_for_status()
    return r.json()


def empresas_listadas() -> pd.DataFrame:
    """Todos os emissores do site da B3 (ações, BDRs, fundos...), com código CVM e CNPJ."""
    linhas, pagina = [], 1
    while True:
        d = _listados("GetInitialCompanies", {"language": "pt-br", "pageNumber": pagina, "pageSize": 120})
        linhas += d["results"]
        if pagina >= d["page"]["totalPages"]:
            break
        pagina += 1
    df = pd.DataFrame(linhas)
    return pd.DataFrame(
        {
            "codigo_cvm": df["codeCVM"].astype(str),
            "emissor": df["issuingCompany"],
            "cnpj": df["cnpj"].astype(str).str.zfill(14),
            "nome": df["companyName"],
            "nome_pregao": df["tradingName"],
            "segmento": df["segment"],
            "tipo_bdr": df["typeBDR"],
            "situacao": df["status"],
        }
    )


def detalhe(codigo_cvm: str) -> dict:
    """Classificação setorial B3, classes de ação (otherCodes) e situação."""
    d = _listados("GetDetail", {"codeCVM": str(codigo_cvm), "language": "pt-br"})
    assert isinstance(d, dict)
    return {
        "codigo_cvm": str(codigo_cvm),
        "classificacao_b3": d.get("industryClassification") or "",
        "codigos": [o["code"] for o in d.get("otherCodes") or []],
        "tem_cotacao": d.get("hasQuotation"),
        "bdr": bool(d.get("hasBDR")),
        "atividade": d.get("activity") or "",
        "site_ri": d.get("website") or "",
        "segmento_listagem": d.get("market") or "",
    }


def proventos(nome_pregao: str) -> pd.DataFrame:
    """Histórico de proventos em dinheiro (dividendos, JCP, rendimentos) no site oficial da B3.
    data_divulgacao = data de aprovação; data_com = último dia com direito."""
    linhas: list[dict] = []
    pagina = 1
    while True:
        d = _listados(
            "GetListedCashDividends",
            {"language": "pt-br", "pageNumber": pagina, "pageSize": 120, "tradingName": nome_pregao},
        )
        assert isinstance(d, dict)
        linhas += d.get("results") or []
        if pagina >= (d.get("page") or {}).get("totalPages", 1):
            break
        pagina += 1
    if not linhas:
        return pd.DataFrame()
    df = pd.DataFrame(linhas)

    def num(s: pd.Series) -> pd.Series:
        return pd.to_numeric(s.str.replace(".", "", regex=False).str.replace(",", ".", regex=False), errors="coerce")

    def data(s: pd.Series) -> pd.Series:
        return pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")

    return pd.DataFrame(
        {
            "nome_pregao": nome_pregao,
            "classe": df["typeStock"],
            "tipo": df["corporateAction"].str.upper(),
            "valor_por_acao": num(df["valueCash"]),
            "data_com": data(df["lastDatePriorEx"]),
            "data_divulgacao": data(df["dateApproval"]),
            "preco_antes_ex": num(df["closingPricePriorExDate"]),
        }
    ).drop_duplicates()


def eventos_acoes(emissor: str) -> pd.DataFrame:
    """Desdobramentos, grupamentos e bonificações (site oficial da B3), por ISIN.
    `fator` como publicado: % de ações novas (desdobramento/bonificação) ou razão (grupamento)."""
    d = _listados("GetListedSupplementCompany", {"issuingCompany": emissor, "language": "pt-br"})
    linhas = (d[0].get("stockDividends") or []) if d else []
    if not linhas:
        return pd.DataFrame()
    df = pd.DataFrame(linhas)
    return pd.DataFrame({
        "emissor": emissor, "isin": df["isinCode"], "tipo": df["label"].str.upper(),
        "fator": pd.to_numeric(df["factor"].str.replace(".", "", regex=False).str.replace(",", ".", regex=False),
                               errors="coerce"),
        "data_com": pd.to_datetime(df["lastDatePrior"], format="%d/%m/%Y", errors="coerce"),
        "data_divulgacao": pd.to_datetime(df["approvedOn"], format="%d/%m/%Y", errors="coerce"),
    })


def acoes_b3(emissor: str) -> dict:
    """Quantidade atual de ações (ON, PN, total) segundo a B3 — calibra a escala do dado da CVM."""
    d = _listados("GetListedSupplementCompany", {"issuingCompany": emissor, "language": "pt-br"})
    if not d:
        return {}

    def n(x: str | None) -> float:
        return float(str(x or "0").replace(".", "")) if x else 0.0

    return {"emissor": emissor, "on": n(d[0].get("numberCommonShares")), "pn": n(d[0].get("numberPreferredShares")),
            "total": n(d[0].get("totalNumberShares"))}


def tabela_b3(nome: str, data: dt.date, pagina: int = 1) -> pd.DataFrame:
    """Tabelas públicas do arquivos.b3.com.br (ex.: InstrumentsConsolidated)."""
    r = get(TABELAS.format(nome=nome, data=data, pagina=pagina), headers={"Accept": "application/json"})
    d = r.json()
    if not d.get("columns"):
        return pd.DataFrame()
    return pd.DataFrame(d["values"], columns=[c["name"] for c in d["columns"]])


# =============================================================
# VERIFICAÇÃO
# =============================================================
def verificar() -> list[Verificacao]:
    hoje = dt.date.today()
    out = []

    def diario(v: Verificacao) -> None:
        for i in range(1, 8):
            d = hoje - dt.timedelta(days=i)
            df = cotahist_dia(d)
            if len(df):
                break
        v.colunas, v.linhas = list(df.columns), len(df)
        v.ultimo_dado = str(df["data"].max().date())
        itub = df[df["ticker"] == "ITUB4"]
        v.uso += f" · conferência ITUB4 {d:%d/%m}: fech. R$ {itub['fechamento'].iloc[0]:.2f}" if len(itub) else ""
        v.historico_desde = "1986 (arquivos anuais)"

    out.append(
        medir(
            "B3 · COTAHIST",
            "preço/volume oficiais (diário incremental + anual)",
            URL_DIARIO.format(data=hoje),
            "D+0 (noite do pregão)",
            diario,
        )
    )

    def listados(v: Verificacao) -> None:
        d = detalhe("19348")
        prov = proventos("ITAUUNIBANCO")
        v.colunas = list(d) + list(prov.columns)
        v.linhas = len(prov)
        v.ultimo_dado = str(prov["data_divulgacao"].max().date())
        v.historico_desde = str(prov["data_com"].min().date())
        v.uso += f" · Itaú: '{d['classificacao_b3']}', classes {d['codigos']}"
        if "Bancos" not in d["classificacao_b3"]:
            v.detalhe = "classificação setorial não veio"

    out.append(
        medir(
            "B3 · empresas listadas",
            "classificação setorial, classes de ação, proventos oficiais",
            LISTADOS.format(metodo="GetDetail", param="…"),
            "D+0 (proventos na aprovação)",
            listados,
        )
    )

    def aluguel(v: Verificacao) -> None:
        v.detalhe = (
            "tabela de posições em aberto de aluguel não encontrada na API pública de arquivos da B3 "
            "(a API responde para outras tabelas, ex.: InstrumentsConsolidated). Short interest fica fora."
        )
        ok = tabela_b3("InstrumentsConsolidated", hoje - dt.timedelta(days=(hoje.weekday() - 4) % 7 or 7))
        v.linhas = len(ok)

    out.append(medir("B3 · aluguel de ações", "short interest", TABELAS, "—", aluguel))
    return out
