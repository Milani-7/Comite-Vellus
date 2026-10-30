"""
FONTE: CVM — dados abertos (dados.cvm.gov.br)

O que vem daqui, tudo automático:
  - cadastro das companhias: setor, situação (inclui recuperação judicial)
  - códigos de negociação (tickers) de cada CNPJ, pelo formulário FCA
  - demonstrações trimestrais (ITR) e anuais (DFP) dos últimos 6 anos
  - fatos relevantes (IPE) e aviso de resultado novo divulgado

Os arquivos grandes ficam em cache/ e só são baixados de novo quando a CVM atualiza.
"""

import datetime as dt
import warnings
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

import pandas as pd
import requests

from saude import resumir_erro

BASE = "https://dados.cvm.gov.br/dados/CIA_ABERTA"
URL_CAD = f"{BASE}/CAD/DADOS/cad_cia_aberta.csv"
URL_ITR = BASE + "/DOC/ITR/DADOS/itr_cia_aberta_{ano}.zip"
URL_DFP = BASE + "/DOC/DFP/DADOS/dfp_cia_aberta_{ano}.zip"
URL_FCA = BASE + "/DOC/FCA/DADOS/fca_cia_aberta_{ano}.zip"
URL_IPE = BASE + "/DOC/IPE/DADOS/ipe_cia_aberta_{ano}.zip"

PASTA = Path(__file__).resolve().parent
CACHE = PASTA / "cache"
CONTROLE = CACHE / "controle.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (Comite Vellus; uso pessoal)"}
warnings.filterwarnings("ignore", message="This pattern is interpreted")
DOCS = ["DRE", "BPA", "BPP", "DFC_MI"]


# =============================================================
# DOWNLOAD COM CACHE
# =============================================================
def _controle():
    try:
        return json.loads(CONTROLE.read_text())
    except Exception:
        return {}


def _salvar_controle(c):
    CACHE.mkdir(exist_ok=True)
    CONTROLE.write_text(json.dumps(c, indent=1))


def baixar(url, forcar_checagem=True):
    """Baixa um arquivo só se a CVM tiver uma versão nova. Devolve (caminho, mudou).
    Se a CVM estiver fora do ar e houver cópia em cache, usa a cópia."""
    CACHE.mkdir(exist_ok=True)
    destino = CACHE / url.rsplit("/", 1)[-1]
    c = _controle()
    cab = dict(HEADERS)
    if destino.exists() and url in c:
        if not forcar_checagem:
            return destino, False
        cab["If-Modified-Since"] = c[url]
    try:
        r = requests.get(url, headers=cab, timeout=300, stream=True)
        if r.status_code == 304:
            return destino, False
        r.raise_for_status()
        tmp = destino.with_suffix(destino.suffix + ".tmp")
        with open(tmp, "wb") as f:
            for bloco in r.iter_content(1 << 20):
                f.write(bloco)
        tmp.replace(destino)
        c[url] = r.headers.get("Last-Modified", dt.datetime.utcnow().strftime("%a, %d %b %Y %H:%M:%S GMT"))
        _salvar_controle(c)
        return destino, True
    except Exception:
        if destino.exists():
            return destino, False
        raise


def _ler_csv(fonte, nome=None):
    """Lê um CSV da CVM (separador ';', latin-1), de um arquivo ou de dentro de um zip."""
    if nome is None:
        return pd.read_csv(fonte, sep=";", encoding="latin-1", dtype=str, on_bad_lines="skip")
    with zipfile.ZipFile(fonte) as z:
        alvo = [n for n in z.namelist() if re.fullmatch(nome, n.rsplit("/", 1)[-1], re.I)]
        if not alvo:
            return None
        with z.open(alvo[0]) as f:
            return pd.read_csv(io.TextIOWrapper(f, encoding="latin-1"), sep=";", dtype=str, on_bad_lines="skip")


def _col(df, *candidatos):
    """Acha uma coluna pelo nome, ignorando maiúsculas (a CVM varia o padrão entre arquivos)."""
    mapa = {c.lower(): c for c in df.columns}
    for cand in candidatos:
        if cand.lower() in mapa:
            return mapa[cand.lower()]
    raise KeyError(f"coluna não encontrada: {candidatos} em {list(df.columns)[:12]}")


def so_digitos(cnpj):
    return re.sub(r"\D", "", str(cnpj or "")).zfill(14)


# =============================================================
# CADASTRO E TICKERS
# =============================================================
def cadastro():
    """Cadastro de todas as companhias abertas (atualizado diariamente pela CVM)."""
    caminho, _ = baixar(URL_CAD)
    df = _ler_csv(caminho)
    out = pd.DataFrame({
        "cnpj": df[_col(df, "CNPJ_CIA")].map(so_digitos),
        "nome": df[_col(df, "DENOM_SOCIAL")],
        "situacao": df[_col(df, "SIT")].fillna(""),
        "situacao_emissor": df[_col(df, "SIT_EMISSOR")].fillna("") if "SIT_EMISSOR" in df.columns else "",
        "setor_cvm": df[_col(df, "SETOR_ATIV")].fillna(""),
    })
    # Uma companhia pode ter várias linhas (histórico): fica a mais recente/ativa
    out["_ativo"] = out["situacao"].str.upper().eq("ATIVO")
    return out.sort_values("_ativo").drop_duplicates("cnpj", keep="last").drop(columns="_ativo")


def tickers():
    """Mapa ticker -> CNPJ, a partir do FCA (formulário cadastral) mais recente disponível."""
    ano = dt.date.today().year
    for a in (ano, ano - 1):
        try:
            caminho, _ = baixar(URL_FCA.format(ano=a))
            df = _ler_csv(caminho, rf"fca_cia_aberta_valor_mobiliario_{a}\.csv")
            if df is None or not len(df):
                continue
            c_tk, c_cnpj = _col(df, "Codigo_Negociacao"), _col(df, "CNPJ_Companhia")
            df = df[df[c_tk].notna()]
            try:  # descarta códigos que deixaram de negociar
                c_fim = _col(df, "Data_Fim_Negociacao")
                df = df[df[c_fim].isna() | (df[c_fim] == "")]
            except KeyError:
                pass
            return pd.DataFrame({"ticker": df[c_tk].str.strip().str.upper(),
                                 "cnpj": df[c_cnpj].map(so_digitos)}).drop_duplicates("ticker")
        except Exception:
            if a == ano - 1:
                raise
    return pd.DataFrame(columns=["ticker", "cnpj"])


# =============================================================
# DEMONSTRAÇÕES FINANCEIRAS (ITR + DFP)
# =============================================================
def _filtrar_doc(caminho_zip, tipo, ano, doc, cnpjs):
    """Lê um demonstrativo (consolidado; se a empresa não tiver, usa o individual)."""
    partes = []
    for formato in ("con", "ind"):
        df = _ler_csv(caminho_zip, rf"{tipo.lower()}_cia_aberta_{doc}_{formato}_{ano}\.csv")
        if df is None:
            continue
        df["cnpj"] = df[_col(df, "CNPJ_CIA")].map(so_digitos)
        df = df[df["cnpj"].isin(cnpjs)]
        df = df[df[_col(df, "ORDEM_EXERC")].str.upper().str.startswith("ÚLTIMO")]
        df["formato"] = formato
        partes.append(df)
    if not partes:
        return pd.DataFrame()
    df = pd.concat(partes)
    # Consolidado tem prioridade: individual só para quem não tem consolidado
    tem_con = set(df.loc[df["formato"] == "con", "cnpj"])
    df = df[(df["formato"] == "con") | (~df["cnpj"].isin(tem_con))]
    escala = df[_col(df, "ESCALA_MOEDA")].str.upper().map({"MIL": 1000.0}).fillna(1.0)
    valor = pd.to_numeric(df[_col(df, "VL_CONTA")].str.replace(",", ".", regex=False), errors="coerce")
    ini = df[_col(df, "DT_INI_EXERC")] if "DT_INI_EXERC" in df.columns else ""
    return pd.DataFrame({
        "cnpj": df["cnpj"], "dt_refer": df[_col(df, "DT_REFER")], "versao": pd.to_numeric(df[_col(df, "VERSAO")]),
        "dt_ini": ini, "dt_fim": df[_col(df, "DT_FIM_EXERC")], "conta": df[_col(df, "CD_CONTA")],
        "descricao": df[_col(df, "DS_CONTA")].fillna("").str.lower(), "valor": valor * escala,
        "doc": doc, "fonte": tipo,
    })


def demonstracoes(cnpjs, anos=6, saude=None):
    """Linhas de DRE, balanço e fluxo de caixa dos CNPJs pedidos, dos últimos `anos` anos.
    O resultado filtrado de cada ano fica em cache e só é refeito se a CVM atualizar o arquivo
    ou se entrar uma empresa nova no universo."""
    cnpjs = set(cnpjs)
    assinatura = hashlib.md5(",".join(sorted(cnpjs)).encode()).hexdigest()
    c = _controle()
    hoje = dt.date.today()
    partes = []
    for ano in range(hoje.year - anos, hoje.year + 1):
        for tipo, url in (("ITR", URL_ITR), ("DFP", URL_DFP)):
            u = url.format(ano=ano)
            proc = CACHE / f"proc_{tipo}_{ano}.csv.gz"
            try:
                recente = ano >= hoje.year - 1
                caminho, mudou = baixar(u, forcar_checagem=recente or hoje.weekday() == 0)
                if mudou or not proc.exists() or c.get(f"assin_{tipo}_{ano}") != assinatura:
                    df = pd.concat([_filtrar_doc(caminho, tipo, ano, d, cnpjs) for d in DOCS])
                    df.to_csv(proc, index=False)
                    c = _controle()
                    c[f"assin_{tipo}_{ano}"] = assinatura
                    _salvar_controle(c)
                partes.append(pd.read_csv(proc, dtype={"cnpj": str, "conta": str}))
            except requests.HTTPError as e:
                if e.response is not None and e.response.status_code == 404:
                    continue  # ano sem arquivo ainda (ex.: DFP do ano corrente)
                if saude:
                    saude.aviso(f"CVM {tipo} {ano}: {resumir_erro(e)}")
            except Exception as e:
                if saude:
                    saude.aviso(f"CVM {tipo} {ano}: {resumir_erro(e)}")
    if not partes:
        return pd.DataFrame()
    df = pd.concat(partes, ignore_index=True)
    df["cnpj"] = df["cnpj"].map(so_digitos)
    return df


# --- extração das contas -------------------------------------------------
def _nivel(conta):
    return str(conta).count(".")


def _so_ancestrais(contas):
    """Remove contas que são filhas de outra conta da lista (evita somar duas vezes)."""
    contas = sorted(set(contas), key=lambda x: (len(x), x))
    fica = []
    for c in contas:
        if not any(c.startswith(f + ".") for f in fica):
            fica.append(c)
    return fica


def pegar(g, codigos=(), regex=None, nivel=None, dentro=None, soma=False, ultimo=False):
    """Pega o valor de uma conta: primeiro pelo código padrão da CVM, depois pela descrição."""
    for cod in codigos:
        v = g.loc[g["conta"] == cod, "valor"]
        if len(v) and pd.notna(v.iloc[0]):
            return float(v.iloc[0])
    if not regex:
        return None
    m = g[g["descricao"].str.contains(regex, regex=True, na=False)]
    if nivel is not None:
        m = m[m["conta"].map(_nivel) == nivel]
    if dentro:
        m = m[m["conta"].astype(str).str.startswith(dentro)]
    if not len(m):
        return None
    if soma:
        fica = _so_ancestrais(m["conta"].astype(str))
        return float(m[m["conta"].isin(fica)]["valor"].sum())
    m = m.sort_values("conta", key=lambda s: s.map(lambda c: [int(x) if x.isdigit() else 0 for x in str(c).split(".")]))
    return float(m["valor"].iloc[-1 if ultimo else 0])


RE_LUCRO = r"(lucro|preju[ií]zo).{0,40}(per[ií]odo|exerc[ií]cio|consolidado|l[ií]quido)"
FLUXOS = {  # DRE e DFC: valores acumulados no ano, viram trimestrais depois
    "receita": dict(doc="DRE", codigos=["3.01"]),
    "ebit": dict(doc="DRE", codigos=["3.05"]),
    "desp_fin": dict(doc="DRE", codigos=["3.06.02"], regex=r"despesas? financeiras?", dentro="3.06"),
    "lucro": dict(doc="DRE", regex=RE_LUCRO, nivel=1, ultimo=True),
    "res_bruto_interm": dict(doc="DRE", regex=r"resultado bruto (da |de )?intermedia", nivel=1),
    "receita_interm": dict(doc="DRE", regex=r"receitas? (da |de )?intermedia[cç][aã]o financeira", nivel=1),
    "pdd": dict(doc="DRE", regex=r"provis[aã]o para cr[eé]ditos de liquida[cç][aã]o duvidosa|perdas? esperadas?|"
                                 r"perdas? (associadas|com|de|por) .{0,25}cr[eé]dito|provis[aã]o para perdas"),
    "desp_pessoal": dict(doc="DRE", regex=r"despesas? (de|com) pessoal"),
    "desp_adm": dict(doc="DRE", regex=r"(outras )?despesas administrativas"),
    "rec_servicos": dict(doc="DRE", regex=r"receitas? de presta[cç][aã]o de servi[cç]os|rendas? de (presta[cç][aã]o de )?"
                                          r"servi[cç]os|rendas? de tarifas|tarifas banc", soma=True),
    "da": dict(doc="DFC_MI", regex=r"deprecia|amortiza|exaust", dentro="6.01", soma=True),
    "cfo": dict(doc="DFC_MI", codigos=["6.01"]),
    "capex": dict(doc="DFC_MI", regex=r"(aquisi|compra|adi[cç]|investimento).{0,40}(imobilizado|intang)",
                  dentro="6.02", soma=True),
}
ESTOQUES = {  # balanço: posição na data
    "ativo_total": dict(doc="BPA", codigos=["1"]),
    "caixa": dict(doc="BPA", codigos=["1.01.01"]),
    "aplic_cp": dict(doc="BPA", codigos=["1.01.02"]),
    "pl": dict(doc="BPP", regex=r"patrim[oô]nio l[ií]quido", nivel=1),
    "divida_cp": dict(doc="BPP", codigos=["2.01.04"]),
    "divida_lp": dict(doc="BPP", codigos=["2.02.01"]),
}


def _extrair(grupo, specs):
    out = {}
    for nome, s in specs.items():
        g = grupo[grupo["doc"] == s["doc"]]
        if len(g):
            kw = {k: v for k, v in s.items() if k != "doc"}
            out[nome] = pegar(g, **kw)
    return out


def series_trimestrais(linhas):
    """Transforma as linhas da CVM numa tabela por empresa e trimestre:
    fluxos do trimestre (receita, EBIT, lucro...) e posições de balanço (PL, dívida, caixa)."""
    if linhas is None or not len(linhas):
        return pd.DataFrame()
    df = linhas.copy()
    df["conta"] = df["conta"].astype(str)
    # Reapresentações: fica a versão mais nova de cada documento
    df["_max"] = df.groupby(["cnpj", "dt_refer", "fonte", "doc"])["versao"].transform("max")
    df = df[df["versao"] == df["_max"]]
    df["dt_fim"] = pd.to_datetime(df["dt_fim"], errors="coerce")
    df["dt_ini"] = pd.to_datetime(df["dt_ini"], errors="coerce")
    df = df.dropna(subset=["dt_fim"])

    reg = {}
    # Balanço: posição na data de referência (DFP tem prioridade no fim do ano)
    bal = df[df["doc"].isin(["BPA", "BPP"])].sort_values("fonte")  # 'DFP' < 'ITR'
    for (cnpj, data), g in bal.groupby(["cnpj", "dt_fim"]):
        g = g[g["fonte"] == g["fonte"].iloc[0]]
        reg.setdefault((cnpj, data), {}).update(_extrair(g, ESTOQUES))

    # Fluxos: só as linhas acumuladas desde 1º de janeiro (YTD), depois diferença entre trimestres
    flx = df[df["doc"].isin(["DRE", "DFC_MI"])]
    flx = flx[(flx["dt_ini"].dt.month == 1) & (flx["dt_ini"].dt.day == 1) & (flx["dt_ini"].dt.year == flx["dt_fim"].dt.year)]
    ytd = {}
    for (cnpj, data), g in flx.sort_values("fonte").groupby(["cnpj", "dt_fim"]):
        g = g[g["fonte"] == g["fonte"].iloc[0]]
        ytd[(cnpj, data)] = _extrair(g, FLUXOS)
    for (cnpj, data), vals in ytd.items():
        ant = None
        if data.month > 3:
            fim_ant = (pd.Timestamp(data.year, data.month - 2, 1) - pd.Timedelta(days=1))
            ant = ytd.get((cnpj, fim_ant))
        trimestral = {}
        for k, v in vals.items():
            if v is None:
                continue
            if data.month <= 3:
                trimestral[f"{k}_q"] = v
            elif ant is not None and ant.get(k) is not None:
                trimestral[f"{k}_q"] = v - ant[k]
        reg.setdefault((cnpj, data), {}).update(trimestral)

    linhas_out = [{"cnpj": k[0], "data": k[1], **v} for k, v in reg.items()]
    out = pd.DataFrame(linhas_out)
    if not len(out):
        return out
    for col in ("receita_q", "receita_interm_q"):  # receita trimestral nunca é negativa: é erro de dado
        if col in out.columns:
            out.loc[out[col] < 0, col] = float("nan")
    out = out[out["data"].dt.month.isin([3, 6, 9, 12])]
    return out.sort_values(["cnpj", "data"]).reset_index(drop=True)


# =============================================================
# EVENTOS: FATOS RELEVANTES E RESULTADOS NOVOS
# =============================================================
def fatos_relevantes(cnpjs, desde):
    """Fatos relevantes entregues à CVM depois de `desde` (date), pelas empresas do universo."""
    ano = dt.date.today().year
    caminho, _ = baixar(URL_IPE.format(ano=ano))
    df = _ler_csv(caminho, rf"ipe_cia_aberta_{ano}\.csv")
    if df is None:
        return pd.DataFrame()
    c_cnpj, c_cat = _col(df, "CNPJ_Companhia"), _col(df, "Categoria")
    c_data, c_ass = _col(df, "Data_Entrega"), _col(df, "Assunto")
    c_link = _col(df, "Link_Download")
    df["cnpj"] = df[c_cnpj].map(so_digitos)
    df["data"] = pd.to_datetime(df[c_data], errors="coerce")
    df = df[df["cnpj"].isin(set(cnpjs)) & df[c_cat].str.contains("Fato Relevante", case=False, na=False)]
    df = df[df["data"].dt.date > desde]
    return pd.DataFrame({"cnpj": df["cnpj"], "data": df["data"], "assunto": df[c_ass].fillna(""),
                         "link": df[c_link].fillna("")}).drop_duplicates()


def resultados_novos(cnpjs, desde):
    """ITR/DFP recebidos pela CVM depois de `desde`: avisa que saiu resultado novo."""
    ano = dt.date.today().year
    achados = []
    for tipo, url in (("ITR", URL_ITR), ("DFP", URL_DFP)):
        for a in (ano, ano - 1):
            try:
                caminho, _ = baixar(url.format(ano=a), forcar_checagem=False)
            except Exception:
                continue
            df = _ler_csv(caminho, rf"{tipo.lower()}_cia_aberta_{a}\.csv")
            if df is None:
                continue
            df["cnpj"] = df[_col(df, "CNPJ_CIA")].map(so_digitos)
            df["receb"] = pd.to_datetime(df[_col(df, "DT_RECEB")], errors="coerce")
            df = df[df["cnpj"].isin(set(cnpjs)) & (df["receb"].dt.date > desde)]
            for _, r in df.iterrows():
                achados.append({"cnpj": r["cnpj"], "tipo": tipo, "referencia": r[_col(df, "DT_REFER")],
                                "recebido": r["receb"], "link": r.get(_col(df, "LINK_DOC"), "")})
    return pd.DataFrame(achados).drop_duplicates(subset=["cnpj", "tipo", "referencia"]) if achados else pd.DataFrame()
