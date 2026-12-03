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
        ps = {int(x["dt"]) for x in r.json() if str(x.get("dt", "")).isdigit()}
    except Exception:
        ps = set()
    # A lista do BC não mostra as datas-base de 2025 em diante (ficam em outra pasta): soma os trimestres recentes
    return sorted(ps | set(_trimestres_recentes(8)), reverse=True)


def _cadastro_individual(periodo):
    """CNPJ raiz (8 dígitos) -> código do conglomerado prudencial."""
    pref = f"ifdata_2025_2030/{periodo}" if periodo >= 202500 else str(periodo)
    url = f"{REST}/arquivos?nomeArquivo={pref}/cadastro{periodo}_1006.json"
    r = requests.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()
    df = pd.DataFrame(r.json())
    if not len(df) or "c0" not in df.columns:
        return {}
    # c15 = código do conglomerado prudencial (ex.: C0080099); c12 é o segmento (S1..S5), não serve
    return {str(a).zfill(8): str(b) for a, b in zip(df["c0"], df.get("c15", pd.Series(dtype=str)))
            if b and str(b) not in ("nan", "None", "")}


def _baixar_odata(periodo, tipo, relatorio="5"):
    """Baixa um relatório do IF.data. Tenta CSV e, se não vier, JSON. Devolve DataFrame (pode ser vazio)."""
    partes, skip, top = [], 0, 20000
    while True:
        base = {"@AnoMes": str(periodo), "@TipoInstituicao": str(tipo), "@Relatorio": f"'{relatorio}'",
                "$top": str(top), "$skip": str(skip)}
        r = requests.get(ODATA, params={**base, "$format": "text/csv"},
                         headers={**HEADERS, "Accept": "text/csv, application/json, */*"}, timeout=180)
        r.raise_for_status()
        txt = r.text.strip()
        df = None
        if txt and "<" not in txt[:20]:
            try:
                df = pd.read_csv(io.StringIO(txt), dtype=str)
            except Exception:
                df = None
        if df is None or "Saldo" not in df.columns:  # plano B: JSON
            rj = requests.get(ODATA, params={**base, "$format": "json"}, headers=HEADERS, timeout=180)
            rj.raise_for_status()
            df = pd.DataFrame(rj.json().get("value", [])).astype(str)
        if not len(df):
            break
        partes.append(df)
        if len(df) < top:
            break
        skip += top
    return pd.concat(partes) if partes else pd.DataFrame()


def _valores_capital(periodo, tipo):
    """Relatório 5 (Informações de Capital), com cache para trimestres antigos."""
    CACHE.mkdir(exist_ok=True)
    arq = CACHE / f"ifdata_capital_{periodo}_{tipo}.csv"
    if arq.exists():
        return pd.read_csv(arq, dtype={"CodInst": str})
    df = _baixar_odata(periodo, tipo)
    if not len(df):
        return pd.DataFrame(columns=["CodInst", "indicador", "valor"])
    faltando = {"CodInst", "NomeColuna", "Saldo"} - set(df.columns)
    if faltando:
        raise KeyError(f"colunas {faltando} (vieram {list(df.columns)[:10]})")
    nome = df["NomeColuna"].fillna("").str.replace(r"\s+", " ", regex=True).str.lower()
    df["indicador"] = None
    df.loc[nome.str.contains(r"[ií]ndice de basileia"), "indicador"] = "basileia"
    df.loc[nome.str.contains(r"[ií]ndice de capital principal"), "indicador"] = "capital_principal"
    df = df.dropna(subset=["indicador"])
    df["valor"] = pd.to_numeric(df["Saldo"].str.replace(",", ".", regex=False), errors="coerce")
    df["CodInst"] = df["CodInst"].astype(str).str.strip()
    df = df[["CodInst", "indicador", "valor"]]
    if periodo not in _trimestres_recentes(2):
        df.to_csv(arq, index=False)
    return df


def capital_bancos(cnpjs, n_trimestres=1, saude=None):
    """Basileia e Capital Principal por banco (CNPJ de 14 dígitos), nos trimestres mais recentes.
    Procura 1º no conglomerado prudencial do banco; se não achar, na instituição individual (CNPJ raiz).
    Devolve DataFrame: cnpj, periodo, basileia, capital_principal."""
    linhas, erros, achados = [], [], 0
    for p in periodos_disponiveis():
        if achados >= n_trimestres:
            break
        tabelas = {}
        for tipo in (1, 3):
            try:
                v = _valores_capital(p, tipo)
                if len(v):
                    tabelas[tipo] = v.pivot_table(index="CodInst", columns="indicador", values="valor", aggfunc="first")
            except Exception as e:
                erros.append(f"{p} tipo {tipo}: {resumir(e)}")
        if not tabelas:
            continue  # data-base ainda não publicada
        try:
            conglo = _cadastro_individual(p)
        except Exception as e:
            conglo = {}
            erros.append(f"{p} cadastro: {resumir(e)}")
        achados += 1
        for cnpj in cnpjs:
            raiz = str(cnpj)[:8]
            for tipo, cod in ((1, conglo.get(raiz)), (3, raiz), (1, raiz)):
                piv = tabelas.get(tipo)
                if cod and piv is not None and cod in piv.index:
                    linhas.append({"cnpj": cnpj, "periodo": p, **piv.loc[cod].to_dict()})
                    break
    df = pd.DataFrame(linhas)
    if saude is not None:
        n = df["cnpj"].nunique() if len(df) else 0
        det = f"{n}/{len(cnpjs)} bancos com Basileia" + (f" (data-base {df['periodo'].max()})" if len(df) else "")
        if erros:
            det += " · erros: " + " | ".join(erros[:4])
        saude.fonte("Banco Central · IF.data", n > 0, det)
    return df


def resumir(e):
    resp = getattr(e, "response", None)
    if resp is not None and getattr(resp, "status_code", None):
        return f"HTTP {resp.status_code}"
    return f"{e.__class__.__name__}: {str(e)[:90]}"
