"""
FONTE: Banco Central do Brasil

  - CDI anualizado (SGS 4389) e CDI diário (SGS 12) para comparar a carteira
  - IF.data: Índice de Basileia e Índice de Capital Principal de cada banco, por trimestre

O IF.data publica os dados por conglomerado prudencial. O robô descobre sozinho a qual
conglomerado cada banco listado pertence, pelo cadastro do próprio IF.data.
"""

import datetime as dt
import io
import re
from pathlib import Path

import pandas as pd
import requests

PASTA = Path(__file__).resolve().parent
CACHE = PASTA / "cache"
SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados"
ODATA = ("https://olinda.bcb.gov.br/olinda/servico/IFDATA/versao/v1/odata/"
         "IfDataValores(AnoMes=@AnoMes,TipoInstituicao=@TipoInstituicao,Relatorio=@Relatorio)")
REST = "https://www3.bcb.gov.br/ifdata/rest"
HEADERS = {"User-Agent": "Mozilla/5.0 (Comite Vellus; uso pessoal)", "Referer": "https://www3.bcb.gov.br/ifdata/"}


# =============================================================
# CDI
# =============================================================
def cdi_anual():
    """CDI anualizado (base 252) mais recente."""
    r = requests.get(SGS.format(serie=4389) + "/ultimos/1?formato=json", timeout=30)
    r.raise_for_status()
    v = float(r.json()[0]["valor"]) / 100
    if not 0.01 < v < 0.5:
        raise ValueError(f"CDI fora do esperado: {v}")
    return v


def cdi_diario(desde, ate=None):
    """Taxa diária do CDI (fração) por dia útil, entre duas datas. A API limita 10 anos por consulta."""
    ate = ate or dt.date.today()
    partes, ini = [], desde
    while ini <= ate:
        fim = min(ate, ini.replace(year=ini.year + 9))
        url = (SGS.format(serie=12) + f"?formato=json&dataInicial={ini:%d/%m/%Y}&dataFinal={fim:%d/%m/%Y}")
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        partes += r.json()
        ini = fim + dt.timedelta(days=1)
    s = pd.Series({pd.to_datetime(x["data"], dayfirst=True): float(x["valor"]) / 100 for x in partes})
    return s.sort_index()


# =============================================================
# IF.DATA
# =============================================================
def _trimestres_recentes(n):
    hoje = dt.date.today()
    a, m = hoje.year, (hoje.month - 1) // 3 * 3
    if m == 0:
        a, m = a - 1, 12
    out = []
    for _ in range(n):
        out.append(a * 100 + m)
        m -= 3
        if m == 0:
            a, m = a - 1, 12
    return out


def periodos_disponiveis():
    """Datas-base publicadas no IF.data (AAAAMM), da mais recente para a mais antiga."""
    try:
        r = requests.get(f"{REST}/relatorios", headers=HEADERS, timeout=30)
        r.raise_for_status()
        ps = sorted({int(x["dt"]) for x in r.json() if str(x.get("dt", "")).isdigit()}, reverse=True)
        if ps:
            return ps
    except Exception:
        pass
    return _trimestres_recentes(12)  # plano B: tenta os últimos trimestres


def _cadastro_individual(periodo):
    """CNPJ raiz (8 dígitos) -> código do conglomerado prudencial."""
    pref = f"ifdata_2025_2030/{periodo}" if periodo >= 202500 else str(periodo)
    url = f"{REST}/arquivos?nomeArquivo={pref}/cadastro{periodo}_1006.json"
    r = requests.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()
    df = pd.DataFrame(r.json())
    if not len(df) or "c0" not in df.columns:
        return {}
    return {str(a).zfill(8): str(b) for a, b in zip(df["c0"], df.get("c12", pd.Series(dtype=str)))
            if b and str(b) not in ("nan", "None", "")}


def _valores_capital(periodo):
    """Relatório 5 (Informações de Capital) dos conglomerados prudenciais, com cache por trimestre."""
    CACHE.mkdir(exist_ok=True)
    arq = CACHE / f"ifdata_capital_{periodo}.csv"
    if arq.exists():
        return pd.read_csv(arq, dtype={"CodInst": str})
    partes, skip, top = [], 0, 20000
    while True:
        params = {"@AnoMes": str(periodo), "@TipoInstituicao": "1", "@Relatorio": "'5'",
                  "$format": "text/csv", "$top": str(top), "$skip": str(skip)}
        r = requests.get(ODATA, params=params, headers=HEADERS, timeout=180)
        r.raise_for_status()
        txt = r.text.strip()
        if not txt or "<!DOCTYPE" in txt[:100]:
            break
        df = pd.read_csv(io.StringIO(txt), dtype=str)
        if not len(df):
            break
        partes.append(df)
        if len(df) < top:
            break
        skip += top
    if not partes:
        return pd.DataFrame()
    df = pd.concat(partes)
    nome = df["NomeColuna"].fillna("").str.replace(r"\s+", " ", regex=True).str.lower()
    df["indicador"] = None
    df.loc[nome.str.contains(r"[ií]ndice de basileia"), "indicador"] = "basileia"
    df.loc[nome.str.contains(r"[ií]ndice de capital principal"), "indicador"] = "capital_principal"
    df = df.dropna(subset=["indicador"])
    df["valor"] = pd.to_numeric(df["Saldo"].str.replace(",", ".", regex=False), errors="coerce")
    df = df[["CodInst", "indicador", "valor"]]
    if periodo not in _trimestres_recentes(2):  # trimestres antigos não mudam mais: guarda
        df.to_csv(arq, index=False)
    return df


def capital_bancos(cnpjs, n_trimestres=1, saude=None):
    """Basileia e Capital Principal por banco (CNPJ de 14 dígitos), nos trimestres mais recentes.
    Devolve DataFrame: cnpj, periodo, basileia, capital_principal."""
    linhas = []
    periodos = periodos_disponiveis()
    achados = 0
    for p in periodos:
        if achados >= n_trimestres:
            break
        try:
            vals = _valores_capital(p)
        except Exception:
            continue
        if not len(vals):
            continue
        try:
            conglo = _cadastro_individual(p)
        except Exception:
            conglo = {}
        achados += 1
        piv = vals.pivot_table(index="CodInst", columns="indicador", values="valor", aggfunc="first")
        for cnpj in cnpjs:
            raiz = str(cnpj)[:8]
            for cod in (conglo.get(raiz), raiz):  # 1º o conglomerado; 2º a própria instituição
                if cod and cod in piv.index:
                    linhas.append({"cnpj": cnpj, "periodo": p, **piv.loc[cod].to_dict()})
                    break
    df = pd.DataFrame(linhas)
    if saude is not None:
        saude.fonte("Banco Central · IF.data", len(df) > 0,
                    f"{df['cnpj'].nunique() if len(df) else 0}/{len(cnpjs)} bancos com Basileia"
                    + (f" (data-base {df['periodo'].max()})" if len(df) else ""))
    return df
