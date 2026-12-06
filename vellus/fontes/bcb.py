"""FONTE: Banco Central — SGS (séries), Focus (expectativas) e IF.data (dados padronizados dos bancos).

IF.data:
  - cadastro por data-base: c0 = CNPJ raiz, c14 = conglomerado FINANCEIRO, c15 = conglomerado PRUDENCIAL;
  - capital (rel. 5), resumo (1), DRE (4) → conglomerado prudencial (TipoInstituicao=1);
  - crédito (rel. 8 por risco, até 2024; rel. 16 por carteira/estágio, Res. 4.966, desde 2025;
    11/13 por modalidade PF/PJ; 12 por CNAE) → conglomerado financeiro (TipoInstituicao=2) ou prudencial;
  - o IF.data não informa quando publicou: data_divulgacao = data-base + `ifdata_atraso_dias` (premissa P4).
"""

from __future__ import annotations

import datetime as dt
from urllib.parse import quote

import pandas as pd

from vellus.config import PASTA_CACHE, carregar
from vellus.fontes.base import Verificacao, get, medir

SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados"
FOCUS = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoAnuais"
ODATA = (
    "https://olinda.bcb.gov.br/olinda/servico/IFDATA/versao/v1/odata/"
    "IfDataValores(AnoMes=@AnoMes,TipoInstituicao=@TipoInstituicao,Relatorio=@Relatorio)"
)
CADASTRO = "https://olinda.bcb.gov.br/olinda/servico/IFDATA/versao/v1/odata/IfDataCadastro(AnoMes=@AnoMes)"

RELATORIOS = {
    "1": "Resumo",
    "4": "DRE",
    "5": "Capital",
    "8": "Crédito por risco (até 2024)",
    "11": "Crédito PF por modalidade",
    "13": "Crédito PJ por modalidade",
    "12": "Crédito PJ por CNAE",
    "16": "Crédito por carteira (Res. 4.966)",
}


# =============================================================
# SGS
# =============================================================
def sgs(serie: int, desde: dt.date, ate: dt.date | None = None) -> pd.Series:
    """Série do SGS entre duas datas (a API limita 10 anos por consulta)."""
    ate = ate or dt.date.today()
    partes, ini = [], desde
    while ini <= ate:
        fim = min(ate, ini.replace(year=ini.year + 9))
        r = get(
            SGS.format(serie=serie),
            params={"formato": "json", "dataInicial": f"{ini:%d/%m/%Y}", "dataFinal": f"{fim:%d/%m/%Y}"},
        )
        if r.status_code == 404:  # sem dado no intervalo
            ini = fim + dt.timedelta(days=1)
            continue
        r.raise_for_status()
        partes += r.json()
        ini = fim + dt.timedelta(days=1)
    s = pd.Series({pd.to_datetime(x["data"], dayfirst=True): float(x["valor"]) for x in partes}, dtype=float)
    return s.sort_index()


def sgs_tabela(series: dict[str, int], desde: dt.date) -> pd.DataFrame:
    """Formato longo: serie, data, valor, data_divulgacao.
    Séries diárias saem no mesmo dia; mensais (IPCA, crédito) com ~1 mês de atraso: usamos fim do mês + 40 dias."""
    linhas = []
    for nome, cod in series.items():
        s = sgs(cod, desde)
        diaria = len(s) > 1 and (s.index[1:] - s.index[:-1]).median() < pd.Timedelta(days=5)
        atraso = pd.Timedelta(days=1 if diaria else 40)
        for d, v in s.items():
            linhas.append(
                {
                    "serie": nome,
                    "codigo": cod,
                    "data": d,
                    "valor": v,
                    "data_divulgacao": d + atraso if not diaria else d + atraso,
                }
            )
    return pd.DataFrame(linhas)


# =============================================================
# FOCUS
# =============================================================
def focus(indicadores: tuple[str, ...] = ("Selic", "IPCA"), desde: dt.date | None = None) -> pd.DataFrame:
    desde = desde or dt.date.today() - dt.timedelta(days=60)
    filtro = " or ".join(f"Indicador eq '{i}'" for i in indicadores)
    url = (
        f"{FOCUS}?$format=json&$top=100000&$orderby=Data%20desc"
        f"&$filter={quote(f"({filtro}) and Data ge '{desde:%Y-%m-%d}'")}"
    )
    r = get(url, timeout=120)
    r.raise_for_status()
    df = pd.DataFrame(r.json()["value"])
    if not len(df):
        return df
    if "baseCalculo" in df:
        df = df[df["baseCalculo"] == 0]
    return pd.DataFrame(
        {
            "indicador": df["Indicador"],
            "ano_referencia": df["DataReferencia"].astype(int),
            "data_divulgacao": pd.to_datetime(df["Data"]),
            "mediana": df["Mediana"],
            "media": df["Media"],
            "respondentes": df.get("numeroRespondentes"),
        }
    )


# =============================================================
# IF.DATA
# =============================================================
def trimestres(n: int, ate: dt.date | None = None) -> list[int]:
    """Datas-base trimestrais (AAAAMM) da mais recente para trás."""
    ate = ate or dt.date.today()
    a, m = ate.year, (ate.month - 1) // 3 * 3
    if m == 0:
        a, m = a - 1, 12
    out = []
    for _ in range(n):
        out.append(a * 100 + m)
        m -= 3
        if m == 0:
            a, m = a - 1, 12
    return out


def cadastro_ifdata(periodo: int, cnpjs_raiz: list[str] | None = None) -> pd.DataFrame:
    """CNPJ raiz → conglomerado financeiro e prudencial, segmento (S1..S5), tipo de controle (Tc).
    Fonte: função IfDataCadastro do Olinda (funciona para qualquer data-base)."""
    PASTA_CACHE.mkdir(parents=True, exist_ok=True)
    arq = PASTA_CACHE / f"ifdata_cadastro_{periodo}.parquet"
    if arq.exists():
        df = pd.read_parquet(arq)
    else:
        url = f"{CADASTRO}?@AnoMes={periodo}&$format=json&$top=100000"
        r = get(url, timeout=180)
        if r.status_code != 200:
            return pd.DataFrame()
        bruto = pd.DataFrame(r.json().get("value", []))
        if not len(bruto):
            return pd.DataFrame()
        df = pd.DataFrame(
            {
                "cnpj_raiz": bruto["CodInst"].astype(str).str.zfill(8),
                "nome": bruto["NomeInstituicao"],
                "segmento": bruto["Sr"],
                "segmento_tb": bruto["SegmentoTb"],
                "controle_tc": bruto["Tc"],
                "cod_financeiro": bruto["CodConglomeradoFinanceiro"].fillna(""),
                "cod_prudencial": bruto["CodConglomeradoPrudencial"].fillna(""),
                "situacao": bruto["Situacao"],
                "periodo": periodo,
            }
        )
        if periodo not in trimestres(2):
            df.to_parquet(arq, index=False)
    return df[df["cnpj_raiz"].isin(cnpjs_raiz)] if cnpjs_raiz else df


def valores(periodo: int, tipo: int, relatorio: str, codigos: list[str]) -> pd.DataFrame:
    """Valores de um relatório do IF.data para as instituições pedidas (filtro no servidor: rápido)."""
    if not codigos:
        return pd.DataFrame()
    partes = []
    for i in range(0, len(codigos), 15):  # URL não pode ficar enorme
        filtro = " or ".join(f"CodInst eq '{c}'" for c in codigos[i : i + 15])
        url = (
            f"{ODATA}?@AnoMes={periodo}&@TipoInstituicao={tipo}&@Relatorio='{relatorio}'"
            f"&$format=json&$top=100000&$filter={quote(filtro)}"
        )
        r = get(url, timeout=120)
        r.raise_for_status()
        partes += r.json()["value"]
    if not partes:
        return pd.DataFrame()
    df = pd.DataFrame(partes)
    return pd.DataFrame(
        {
            "cod_inst": df["CodInst"],
            "periodo": periodo,
            "tipo_instituicao": tipo,
            "relatorio": relatorio,
            "grupo": df["Grupo"].fillna(""),
            "conta": df["Conta"].astype(str),
            "coluna": df["NomeColuna"].str.replace(r"\s+", " ", regex=True).str.strip(),
            "valor": pd.to_numeric(df["Saldo"], errors="coerce"),
        }
    )


def coletar_bancos(
    cnpjs: list[str], periodos: list[int], relatorios: tuple[str, ...] = ("1", "4", "5", "16", "8", "11", "13")
) -> pd.DataFrame:
    """Para cada banco (CNPJ 14 dígitos) e data-base, busca os relatórios no conglomerado certo.
    Ordem de procura: prudencial → financeiro → instituição individual."""
    atraso = pd.Timedelta(days=carregar()["dados"]["ifdata_atraso_dias"])
    saida = []
    for p in periodos:
        cad = cadastro_ifdata(p)
        if not len(cad):
            continue
        cad = cad.set_index("cnpj_raiz")
        alvo = []
        for cnpj in cnpjs:
            raiz = cnpj[:8]
            if raiz in cad.index:
                lin = cad.loc[raiz]
                lin = lin.iloc[0] if isinstance(lin, pd.DataFrame) else lin
                alvo.append((cnpj, lin.get("cod_prudencial") or "", lin.get("cod_financeiro") or "", raiz))
            else:
                alvo.append((cnpj, "", "", raiz))
        for rel in relatorios:
            for tipo, pos in ((1, 1), (2, 2), (3, 3)):
                cods = [a[pos] for a in alvo if a[pos]]
                df = valores(p, tipo, rel, sorted(set(cods)))
                if not len(df):
                    continue
                for cnpj, prud, fin, raiz in alvo:
                    cod = {1: prud, 2: fin, 3: raiz}[tipo]
                    linhas = df[df["cod_inst"] == cod]
                    if len(linhas):
                        saida.append(linhas.assign(cnpj=cnpj))
    if not saida:
        return pd.DataFrame()
    out = pd.concat(saida, ignore_index=True)
    # Mesmo banco/relatório pode vir de mais de um nível: fica o mais consolidado (menor tipo)
    out = out.sort_values("tipo_instituicao").drop_duplicates(["cnpj", "periodo", "relatorio", "grupo", "coluna"])
    out["data_base"] = pd.to_datetime(out["periodo"].astype(str) + "01") + pd.offsets.MonthEnd(0)
    out["data_divulgacao"] = out["data_base"] + atraso
    out["regime_contabil"] = out["data_base"].map(
        lambda d: "res4966" if d >= pd.Timestamp(carregar()["dados"]["quebra_4966"]) else "cosif_antigo"
    )
    return out


# =============================================================
# VERIFICAÇÃO
# =============================================================
def verificar() -> list[Verificacao]:
    cfg = carregar()
    out = []

    def v_sgs(v: Verificacao) -> None:
        faixas = {
            "cdi_anual": (1, 50),
            "selic_meta": (1, 50),
            "ipca_mensal": (-3, 5),
            "igpm_mensal": (-5, 8),
            "inadimplencia_total": (0.5, 15),
            "inadimplencia_pf": (0.5, 15),
            "inadimplencia_pj": (0.1, 15),
            "credito_saldo_total": (1e5, 1e8),
            "cdi_diario": (0.001, 0.2),
        }
        problemas, ultimos, desde = [], [], []
        for nome, cod in cfg["dados"]["sgs"].items():
            s = sgs(cod, dt.date.today() - dt.timedelta(days=400))
            lo, hi = faixas.get(nome, (-1e12, 1e12))
            if not len(s) or not lo <= s.iloc[-1] <= hi:
                problemas.append(f"{nome}({cod})={s.iloc[-1] if len(s) else 'vazio'}")
            if len(s):
                ultimos.append(f"{nome}: {s.index[-1]:%d/%m/%Y}")
                desde.append(s.index[-1])
        v.linhas = len(cfg["dados"]["sgs"])
        v.colunas = list(cfg["dados"]["sgs"])
        v.ultimo_dado = str(max(desde).date()) if desde else None
        v.uso += " · último dado: " + "; ".join(ultimos)
        v.historico_desde = "CDI 1986, Selic 1999, inadimplência/crédito 2011"
        if problemas:
            v.detalhe = "valor fora da faixa esperada: " + ", ".join(problemas)

    out.append(
        medir(
            "BCB · SGS",
            "CDI, Selic, IPCA, IGP-M, inadimplência e crédito do sistema",
            SGS.format(serie="{codigo}"),
            "diária (CDI/Selic) · mensal (IPCA, crédito)",
            v_sgs,
        )
    )

    def v_focus(v: Verificacao) -> None:
        df = focus(("Selic", "IPCA"))
        v.colunas, v.linhas = list(df.columns), len(df)
        v.ultimo_dado = str(df["data_divulgacao"].max().date())
        v.historico_desde = "2000"

    out.append(medir("BCB · Focus", "expectativas de Selic e IPCA", FOCUS, "semanal (segunda-feira)", v_focus))

    def v_ifdata(v: Verificacao) -> None:
        ultimo = None
        for p in trimestres(4):
            if len(valores(p, 1, "5", ["C0080099"])):
                ultimo = p
                break
        assert ultimo, "nenhuma data-base recente publicada"
        cad = cadastro_ifdata(ultimo)
        itau = cad[cad["cnpj_raiz"] == "60872504"]
        cod = itau["cod_prudencial"].iloc[0]
        rel = {r: len(valores(ultimo, 1, r, [cod])) for r in ("1", "4", "5", "16")}
        antigo = len(valores(201606, 1, "5", [cod]))
        v.linhas = sum(rel.values())
        v.colunas = [f"rel {r} ({RELATORIOS[r]}): {n} linhas" for r, n in rel.items()]
        v.ultimo_dado = str(pd.Timestamp(str(ultimo) + "01") + pd.offsets.MonthEnd(0))[:10]
        v.historico_desde = "2000 (capital testado em 2016: ok)" if antigo else "?"
        if min(rel.values()) == 0:
            v.detalhe = f"relatório vazio para o Itaú em {ultimo}: {rel}"

    out.append(
        medir(
            "BCB · IF.data",
            "Basileia, capital, DRE, crédito por estágio/modalidade",
            ODATA,
            "trimestral, ~60–90 dias após a data-base",
            v_ifdata,
        )
    )
    return out
