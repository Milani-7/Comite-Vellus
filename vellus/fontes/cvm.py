"""FONTE: CVM — dados abertos (dados.cvm.gov.br) e consulta pública de documentos (RAD/ENET).

Point-in-time: ITR/DFP trazem DT_RECEB (data em que a CVM recebeu) e VERSAO (reapresentação > 1).
IPE (dados abertos) é atualizado 1x/dia → histórico. Para alerta rápido usa-se o RAD (minutos).
"""

from __future__ import annotations

import datetime as dt
import json
import re

import pandas as pd

from vellus.fontes.base import Verificacao, baixar, get, ler_csv_zip, medir, post

BASE = "https://dados.cvm.gov.br/dados/CIA_ABERTA"
URL_CAD = f"{BASE}/CAD/DADOS/cad_cia_aberta.csv"
URL_DOC = BASE + "/DOC/{tipo}/DADOS/{tipo_min}_cia_aberta_{ano}.zip"
URL_RAD = "https://www.rad.cvm.gov.br/ENET/frmConsultaExternaCVM.aspx/ListarDocumentos"
URL_RAD_DOWNLOAD = (
    "https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?Tela=ext&numSequencia={seq}"
    "&numVersao={versao}&numProtocolo={protocolo}&descTipo=IPE&CodigoInstituicao=1"
)
DEMONSTRATIVOS = ["BPA", "BPP", "DRE", "DFC_MI", "DFC_MD", "DVA"]


def so_digitos(x: object) -> str:
    return re.sub(r"\D", "", str(x or "")).zfill(14)


def url_doc(tipo: str, ano: int) -> str:
    return URL_DOC.format(tipo=tipo.upper(), tipo_min=tipo.lower(), ano=ano)


# =============================================================
# CADASTRO E VALORES MOBILIÁRIOS
# =============================================================
def cadastro() -> pd.DataFrame:
    """Cadastro de todas as companhias (diário). Uma linha por CNPJ (a mais recente/ativa)."""
    caminho, _ = baixar(URL_CAD, max_idade_h=12)
    df = pd.read_csv(caminho, sep=";", encoding="latin-1", dtype=str)
    out = pd.DataFrame(
        {
            "cnpj": df["CNPJ_CIA"].map(so_digitos),
            "codigo_cvm": df["CD_CVM"].str.lstrip("0"),
            "nome": df["DENOM_SOCIAL"],
            "nome_comercial": df["DENOM_COMERC"],
            "situacao": df["SIT"].fillna(""),
            "situacao_emissor": df["SIT_EMISSOR"].fillna(""),
            "data_situacao_emissor": pd.to_datetime(df["DT_INI_SIT_EMISSOR"], errors="coerce"),
            "setor_cvm": df["SETOR_ATIV"].fillna(""),
            "tipo_mercado": df["TP_MERC"].fillna(""),
            "categoria": df["CATEG_REG"].fillna(""),
            "controle": df["CONTROLE_ACIONARIO"].fillna(""),
            "auditor": df["AUDITOR"].fillna(""),
        }
    )
    out["_ativo"] = out["situacao"].str.upper().eq("ATIVO")
    return out.sort_values("_ativo").drop_duplicates("cnpj", keep="last").drop(columns="_ativo")


def valores_mobiliarios(ano: int | None = None) -> pd.DataFrame:
    """Ticker → CNPJ pelo FCA (formulário cadastral). Inclui códigos já encerrados, com a data de fim."""
    ano = ano or dt.date.today().year
    for a in (ano, ano - 1):
        try:
            caminho, _ = baixar(url_doc("FCA", a), max_idade_h=20)
        except Exception:
            continue
        df = ler_csv_zip(caminho, f"fca_cia_aberta_valor_mobiliario_{a}.csv")
        if df is None or not len(df):
            continue
        df = df[df["Codigo_Negociacao"].notna()]
        return pd.DataFrame(
            {
                "ticker": df["Codigo_Negociacao"].str.strip().str.upper(),
                "cnpj": df["CNPJ_Companhia"].map(so_digitos),
                "valor_mobiliario": df.get("Valor_Mobiliario", ""),
                "mercado": df.get("Mercado", ""),
                "inicio_negociacao": pd.to_datetime(df.get("Data_Inicio_Negociacao"), errors="coerce"),
                "fim_negociacao": pd.to_datetime(df.get("Data_Fim_Negociacao"), errors="coerce"),
            }
        ).drop_duplicates(["ticker", "cnpj"])
    return pd.DataFrame(columns=["ticker", "cnpj"])


# =============================================================
# DFP / ITR — demonstrações com data de entrega e versão
# =============================================================
def indice_documentos(tipo: str, ano: int) -> pd.DataFrame:
    """Uma linha por documento entregue: CNPJ, data de referência, versão, data de recebimento."""
    caminho, _ = baixar(url_doc(tipo, ano), max_idade_h=20)
    df = ler_csv_zip(caminho, f"{tipo.lower()}_cia_aberta_{ano}.csv")
    if df is None:
        return pd.DataFrame()
    return pd.DataFrame(
        {
            "cnpj": df["CNPJ_CIA"].map(so_digitos),
            "tipo": tipo.upper(),
            "dt_refer": pd.to_datetime(df["DT_REFER"]),
            "versao": pd.to_numeric(df["VERSAO"]),
            "id_doc": df["ID_DOC"],
            "data_divulgacao": pd.to_datetime(df["DT_RECEB"]),
            "link": df["LINK_DOC"],
        }
    )


def demonstracoes(tipo: str, ano: int, cnpjs: set[str]) -> pd.DataFrame:
    """Linhas contábeis (formato longo) dos CNPJs pedidos, TODAS as versões, com data de divulgação.
    Consolidado tem prioridade; o individual só entra para quem não publica consolidado."""
    caminho, _ = baixar(url_doc(tipo, ano), max_idade_h=20)
    idx = indice_documentos(tipo, ano)
    partes = []
    for demo in DEMONSTRATIVOS:
        for formato in ("con", "ind"):
            df = ler_csv_zip(caminho, f"_{demo}_{formato}_{ano}.csv")
            if df is None:
                continue
            df["cnpj"] = df["CNPJ_CIA"].map(so_digitos)
            df = df[df["cnpj"].isin(cnpjs)]
            if not len(df):
                continue
            escala = df["ESCALA_MOEDA"].str.upper().map({"MIL": 1000.0}).fillna(1.0)
            partes.append(
                pd.DataFrame(
                    {
                        "cnpj": df["cnpj"],
                        "tipo": tipo.upper(),
                        "dt_refer": pd.to_datetime(df["DT_REFER"]),
                        "versao": pd.to_numeric(df["VERSAO"]),
                        "demonstrativo": demo,
                        "formato": formato,
                        "ordem": df["ORDEM_EXERC"]
                        .str.upper()
                        .str.startswith("ÚLTIMO")
                        .map({True: "atual", False: "anterior"}),
                        "dt_ini": pd.to_datetime(df.get("DT_INI_EXERC"), errors="coerce"),
                        "dt_fim": pd.to_datetime(df["DT_FIM_EXERC"]),
                        "conta": df["CD_CONTA"].astype(str),
                        "descricao": df["DS_CONTA"].fillna(""),
                        "fixa": df.get("ST_CONTA_FIXA", ""),
                        "valor": pd.to_numeric(df["VL_CONTA"], errors="coerce") * escala,
                    }
                )
            )
    if not partes:
        return pd.DataFrame()
    out = pd.concat(partes, ignore_index=True)
    tem_con = set(out.loc[out["formato"] == "con", "cnpj"])
    out = out[(out["formato"] == "con") | ~out["cnpj"].isin(tem_con)]
    return out.merge(
        idx[["cnpj", "dt_refer", "versao", "data_divulgacao"]], on=["cnpj", "dt_refer", "versao"], how="left"
    )


def acoes_emitidas(tipo: str, ano: int, cnpjs: set[str] | None = None) -> pd.DataFrame:
    """Quantidade de ações (ON, PN, total e em tesouraria) por documento ITR/DFP — base do valor de mercado
    point-in-time. A CVM publica em unidades (algumas empresas em milhares: ver `escala_provavel`)."""
    caminho, _ = baixar(url_doc(tipo, ano), max_idade_h=20)
    df = ler_csv_zip(caminho, f"{tipo.lower()}_cia_aberta_composicao_capital_{ano}.csv")
    if df is None:
        return pd.DataFrame()
    df["cnpj"] = df["CNPJ_CIA"].map(so_digitos)
    if cnpjs:
        df = df[df["cnpj"].isin(cnpjs)]

    def n(c: str) -> pd.Series:
        return pd.to_numeric(df[c], errors="coerce").fillna(0)

    out = pd.DataFrame({
        "cnpj": df["cnpj"], "tipo": tipo.upper(), "dt_refer": pd.to_datetime(df["DT_REFER"]),
        "versao": pd.to_numeric(df["VERSAO"]), "on": n("QT_ACAO_ORDIN_CAP_INTEGR"), "pn": n("QT_ACAO_PREF_CAP_INTEGR"),
        "on_tesouraria": n("QT_ACAO_ORDIN_TESOURO"), "pn_tesouraria": n("QT_ACAO_PREF_TESOURO"),
    })
    idx = indice_documentos(tipo, ano)
    return out.merge(idx[["cnpj", "dt_refer", "versao", "data_divulgacao"]], on=["cnpj", "dt_refer", "versao"],
                     how="left")


def posicao_acionaria(ano: int, cnpjs: set[str] | None = None) -> pd.DataFrame:
    """Acionistas (FRE) com % das ações, inclusive a cadeia (sócios dos sócios: `id_relacionado` aponta para o
    acionista de quem a linha é sócia). Base do desconto de holding e da participação econômica indireta."""
    caminho, _ = baixar(url_doc("FRE", ano), max_idade_h=20)
    df = ler_csv_zip(caminho, f"fre_cia_aberta_posicao_acionaria_{ano}.csv")
    if df is None:
        return pd.DataFrame()
    df["cnpj"] = df["CNPJ_Companhia"].map(so_digitos)
    if cnpjs:
        df = df[df["cnpj"].isin(cnpjs)]

    def pct(c: str) -> pd.Series:
        return pd.to_numeric(df[c], errors="coerce") / 100

    idx = ler_csv_zip(caminho, f"fre_cia_aberta_{ano}.csv")
    receb = {}
    if idx is not None:
        col = next(c for c in idx.columns if "receb" in c.lower())
        receb = dict(zip(idx["ID_DOC"].astype(str), pd.to_datetime(idx[col], errors="coerce"), strict=False))
    return pd.DataFrame({
        "cnpj": df["cnpj"], "dt_refer": pd.to_datetime(df["Data_Referencia"]), "versao": pd.to_numeric(df["Versao"]),
        "id_acionista": df["ID_Acionista"].astype(str),
        "id_relacionado": df["ID_Acionista_Relacionado"].fillna("").astype(str).str.replace(r"\.0$", "", regex=True),
        "acionista": df["Acionista"], "cnpj_acionista": df["CPF_CNPJ_Acionista"].map(
            lambda x: so_digitos(x) if isinstance(x, str) and len(re.sub(r"\D", "", x)) == 14 else ""),
        "pct_on": pct("Percentual_Acao_Ordinaria_Circulacao"), "pct_pn": pct("Percentual_Acao_Preferencial_Circulacao"),
        "pct_total": pct("Percentual_Total_Acoes_Circulacao"), "controlador": df["Acionista_Controlador"].eq("S"),
        "data_divulgacao": df["ID_Documento"].astype(str).map(receb).fillna(pd.to_datetime(df["Data_Ultima_Alteracao"],
                                                                                            errors="coerce")),
    })


def pareceres(ano: int, cnpjs: set[str] | None = None) -> pd.DataFrame:
    """Parecer do auditor (DFP), com o texto. Usado no filtro de ressalva/abstenção/ênfase."""
    caminho, _ = baixar(url_doc("DFP", ano), max_idade_h=20)
    df = ler_csv_zip(caminho, f"dfp_cia_aberta_parecer_{ano}.csv")
    if df is None:
        return pd.DataFrame()
    df["cnpj"] = df["CNPJ_CIA"].map(so_digitos)
    if cnpjs:
        df = df[df["cnpj"].isin(cnpjs)]
    idx = indice_documentos("DFP", ano)
    out = pd.DataFrame(
        {
            "cnpj": df["cnpj"],
            "dt_refer": pd.to_datetime(df["DT_REFER"]),
            "versao": pd.to_numeric(df["VERSAO"]),
            "tipo_parecer": df.get("TP_PARECER_DECL", ""),
            "tipo_relatorio": df.get("TP_RELAT_AUD", ""),
            "texto": df.get("TXT_PARECER_DECL", ""),
        }
    )
    return out.merge(
        idx[["cnpj", "dt_refer", "versao", "data_divulgacao"]], on=["cnpj", "dt_refer", "versao"], how="left"
    )


# =============================================================
# IPE (histórico, diário) e RAD (tempo quase real)
# =============================================================
def ipe(ano: int) -> pd.DataFrame:
    caminho, _ = baixar(url_doc("IPE", ano), max_idade_h=6)
    df = ler_csv_zip(caminho, f"ipe_cia_aberta_{ano}.csv")
    if df is None:
        return pd.DataFrame()
    return pd.DataFrame(
        {
            "cnpj": df["CNPJ_Companhia"].map(so_digitos),
            "codigo_cvm": df["Codigo_CVM"].str.lstrip("0"),
            "empresa": df["Nome_Companhia"],
            "categoria": df["Categoria"].fillna(""),
            "tipo": df["Tipo"].fillna(""),
            "especie": df["Especie"].fillna(""),
            "assunto": df["Assunto"].fillna(""),
            "data_referencia": pd.to_datetime(df["Data_Referencia"], errors="coerce"),
            "data_divulgacao": pd.to_datetime(df["Data_Entrega"], errors="coerce"),
            "protocolo": df["Protocolo_Entrega"],
            "versao": pd.to_numeric(df["Versao"], errors="coerce"),
            "link": df["Link_Download"],
        }
    )


def _limpar_html(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s or "").strip(" -")


def rad_documentos(de: dt.date, ate: dt.date | None = None, categoria: str = "IPE_-1_-1_-1") -> pd.DataFrame:
    """Documentos IPE entregues à CVM entre duas datas, com HORA de entrega (consulta pública do RAD).
    Atenção: é o mesmo serviço que o site da CVM usa, não uma API documentada."""
    ate = ate or de
    corpo = {
        "dataDe": f"{de:%d/%m/%Y}",
        "dataAte": f"{ate:%d/%m/%Y}",
        "empresa": "",
        "setorAtividade": "-1",
        "categoriaEmissor": "-1",
        "situacaoEmissor": "-1",
        "tipoParticipante": "1",
        "dataReferencia": "",
        "categoria": categoria,
        "periodo": "2",
        "horaIni": "",
        "horaFim": "",
        "palavraChave": "",
        "ultimaDtRef": "false",
        "tipoEmpresa": "0",
        "token": "",
        "versaoCaptcha": "",
    }
    r = post(URL_RAD, data=json.dumps(corpo), headers={"Content-Type": "application/json; charset=utf-8"})
    d = r.json()["d"]
    if d.get("temErro"):
        raise RuntimeError(f"RAD: {d.get('msgErro')}")
    linhas = []
    for reg in (d.get("dados") or "").split("$&&*"):
        c = reg.split("$&")
        if len(c) < 11:
            continue
        m = re.search(r"OpenDownloadDocumentos\('(\d+)','(\d+)','(\d+)'", c[10])
        seq, versao, protocolo = m.groups() if m else ("", c[8], "")
        entrega = re.search(r"(\d{2}/\d{2}/\d{4} \d{2}:\d{2})", c[6])
        linhas.append(
            {
                "codigo_cvm": c[0].split("-")[0].lstrip("0"),
                "empresa": c[1],
                "categoria": c[2],
                "tipo": _limpar_html(c[3]),
                "assunto": _limpar_html(c[4]) or (c[11] if len(c) > 11 else ""),
                "data_referencia": pd.to_datetime(_limpar_html(c[5]).split()[-1], dayfirst=True, errors="coerce"),
                "data_divulgacao": pd.to_datetime(entrega.group(1), dayfirst=True) if entrega else pd.NaT,
                "situacao": c[7],
                "versao": pd.to_numeric(versao, errors="coerce"),
                "protocolo": protocolo,
                "id": f"{seq}-{versao}",
                "link": URL_RAD_DOWNLOAD.format(seq=seq, versao=versao, protocolo=protocolo) if seq else "",
            }
        )
    return pd.DataFrame(linhas)


# =============================================================
# VERIFICAÇÃO
# =============================================================
def verificar() -> list[Verificacao]:
    hoje = dt.date.today()
    out = []

    def cad(v: Verificacao) -> None:
        df = cadastro()
        v.colunas, v.linhas = list(df.columns), len(df)
        v.historico_desde = "fotografia diária (sem histórico; o robô guarda as mudanças)"
        v.ultimo_dado = str(df["data_situacao_emissor"].max().date())
        if len(df) < 1000:
            v.detalhe = f"só {len(df)} companhias: arquivo incompleto?"

    out.append(medir("CVM · cadastro", "universo, situação (RJ), controle, setor", URL_CAD, "diária", cad))

    def fca(v: Verificacao) -> None:
        df = valores_mobiliarios()
        v.colunas, v.linhas = list(df.columns), len(df)
        v.ultimo_dado = str(df["inicio_negociacao"].max().date())

    out.append(medir("CVM · FCA (tickers)", "ticker ↔ CNPJ", url_doc("FCA", hoje.year), "anual + alterações", fca))

    for tipo in ("ITR", "DFP"):

        def doc(v: Verificacao, tipo: str = tipo) -> None:
            anos = []
            for a in range(2009, hoje.year + 1):
                r = get(url_doc(tipo, a), stream=True)
                if r.status_code == 200:
                    anos.append(a)
                r.close()
            ano = max(anos)
            idx = indice_documentos(tipo, ano if tipo == "ITR" else ano - 1)
            v.colunas, v.linhas = list(idx.columns), len(idx)
            v.historico_desde = str(min(anos))
            v.ultimo_dado = str(idx["data_divulgacao"].max().date())
            v.detalhe = "" if "data_divulgacao" in idx else "sem DT_RECEB"
            reap = int((idx["versao"] > 1).sum())
            v.uso += f" · {reap} reapresentações em {ano}"

        out.append(
            medir(
                f"CVM · {tipo}",
                "balanço, DRE, DFC; DT_RECEB e VERSAO",
                url_doc(tipo, hoje.year),
                "D+1 após a entrega",
                doc,
            )
        )

    def par(v: Verificacao) -> None:
        df = pareceres(hoje.year - 1)
        v.colunas, v.linhas = list(df.columns), len(df)
        v.ultimo_dado = str(df["data_divulgacao"].max().date())
        v.uso += " · tipos: " + ", ".join(df["tipo_relatorio"].dropna().unique()[:6])

    out.append(
        medir(
            "CVM · DFP parecer",
            "texto do auditor (ressalva/abstenção/ênfase)",
            url_doc("DFP", hoje.year - 1),
            "anual",
            par,
        )
    )

    def ipe_v(v: Verificacao) -> None:
        df = ipe(hoje.year)
        v.colunas, v.linhas = list(df.columns), len(df)
        v.ultimo_dado = str(df["data_divulgacao"].max().date())
        v.historico_desde = "2003"

    out.append(
        medir(
            "CVM · IPE (dados abertos)",
            "histórico de fatos relevantes/comunicados",
            url_doc("IPE", hoje.year),
            "≈1 dia (arquivo atualizado 1x/dia)",
            ipe_v,
        )
    )

    def rad(v: Verificacao) -> None:
        df = pd.DataFrame()
        for i in range(7):  # último dia útil com documentos
            df = rad_documentos(hoje - dt.timedelta(days=i))
            if len(df):
                break
        v.colunas, v.linhas = list(df.columns), len(df)
        v.ultimo_dado = str(df["data_divulgacao"].max())
        v.uso += " · categorias: " + ", ".join(df["categoria"].value_counts().index[:5])

    out.append(
        medir(
            "CVM · RAD (consulta externa)",
            "fatos relevantes em tempo quase real (vigia)",
            URL_RAD,
            "minutos (traz a hora de entrega)",
            rad,
        )
    )

    for tipo, uso in (("FRE", "governança, controle, remuneração"), ("VLMO", "negociações de insiders")):

        def form(v: Verificacao, tipo: str = tipo) -> None:
            caminho, _ = baixar(url_doc(tipo, hoje.year), max_idade_h=20)
            df = ler_csv_zip(caminho, f"{tipo.lower()}_cia_aberta_{hoje.year}.csv")
            assert df is not None, "arquivo índice não encontrado no zip"
            v.colunas, v.linhas = list(df.columns), len(df)
            col = next(c for c in df.columns if "receb" in c.lower() or "entrega" in c.lower())
            v.ultimo_dado = str(pd.to_datetime(df[col], errors="coerce").max().date())

        out.append(medir(f"CVM · {tipo}", uso, url_doc(tipo, hoje.year), "mensal (VLMO) / anual (FRE)", form))
    return out
