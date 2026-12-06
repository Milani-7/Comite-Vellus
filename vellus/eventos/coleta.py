"""Coleta de eventos → tabela `eventos` (uma linha por documento ou notícia, classificada).

Fontes e atraso real (medido em 06/12/2026):
- CVM RAD (consulta pública de documentos): minutos — traz a hora de entrega. É o que o vigia usa.
- CVM IPE (dados abertos): ~1 dia (arquivo atualizado 1x/dia, só a data). Usado para o histórico e para conferir.
- Google News RSS: minutos; secundária (contexto), nunca passa de materialidade 3.

Colunas: id, fonte, cnpj, ticker, empresa, data_divulgacao, categoria_cvm, assunto, categoria, materialidade,
direcao, horizonte, rotina, resumo, link, motivo, coletado_em.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.config import carregar
from vellus.eventos.classificador import classificar, normalizar, texto_pdf, titulo_do_pdf
from vellus.fontes import cvm, noticias

CHAVE = ["id"]
COM_PDF = ("fato relevante", "comunicado ao mercado", "aviso aos acionistas")
STOP = {"a", "o", "e", "de", "da", "do", "das", "dos", "em", "no", "na", "nos", "nas", "para", "por", "com", "sem",
        "que", "um", "uma", "os", "as", "ao", "aos", "sobre", "apos", "mais"}


def agora_brt() -> pd.Timestamp:
    return pd.Timestamp.now(tz="America/Sao_Paulo").tz_localize(None)


def id_cvm(link: str) -> str:
    p = re.search(r"numProtocolo=(\d+)", link or "")
    v = re.search(r"numVersao=(\d+)", link or "")
    return f"cvm:{p.group(1)}-{v.group(1) if v else 1}" if p else ""


def todos(arm: Armazem) -> pd.DataFrame:
    """Eventos do vigia (branch `vigia`: RAD com PDF lido e notícias) + histórico do IPE classificado pelo comitê
    diário (branch `data`). O mesmo documento nas duas fontes conta uma vez (fica a versão do vigia)."""
    partes = [arm.ler(t) for t in ("eventos", "eventos_hist") if arm.existe(t)]
    if not partes:
        return pd.DataFrame(columns=["id", "fonte", "cnpj", "ticker", "data_divulgacao", "direcao", "materialidade",
                                     "categoria", "assunto", "resumo", "link"])
    return pd.concat(partes, ignore_index=True).drop_duplicates("id", keep="first").reset_index(drop=True)


def ids_vistos(arm: Armazem) -> set[str]:
    return set(todos(arm)["id"])


def universo_ativo(arm: Armazem) -> pd.DataFrame:
    """Empresas do universo (com ticker) na foto mais recente."""
    u = arm.ler("universo")
    u = u[u["data_universo"] == u["data_universo"].max()]
    u = u[(u["motivo_fora"] == "") & u["ticker"].notna()]
    return u[["cnpj", "codigo_cvm", "ticker", "nome", "setor"]].drop_duplicates("cnpj").reset_index(drop=True)


def _classificar_cvm(df: pd.DataFrame, fonte: str, com_pdf: bool) -> pd.DataFrame:
    linhas = []
    for r in df.itertuples(index=False):
        cat = str(r.categoria)
        titulo = " ".join(str(x) for x in (r.tipo, getattr(r, "especie", ""), r.assunto) if x and str(x) != "nan")
        texto = ""
        if com_pdf and normalizar(cat).startswith(COM_PDF):
            texto = texto_pdf(r.link)
        c = classificar(titulo, texto, cat)
        assunto = str(r.assunto or "").strip() or titulo_do_pdf(texto) or str(r.tipo or "")
        linhas.append(
            {
                "id": id_cvm(r.link),
                "fonte": fonte,
                "cnpj": r.cnpj,
                "ticker": r.ticker,
                "empresa": r.empresa,
                "data_divulgacao": r.data_divulgacao,
                "categoria_cvm": cat,
                "assunto": assunto[:300],
                "categoria": c.categoria,
                "materialidade": c.materialidade,
                "direcao": c.direcao,
                "horizonte": c.horizonte,
                "rotina": c.rotina,
                "resumo": f"{cat}: {assunto}"[:240],
                "link": r.link,
                "motivo": c.motivo + (" · PDF lido" if texto else ""),
            }
        )
    out = pd.DataFrame(linhas)
    return out[out["id"] != ""] if len(out) else out


def historico_ipe(arm: Armazem) -> int:
    """Classifica (só pelo assunto) os documentos IPE do universo ainda não classificados → `eventos_hist`."""
    ipe = arm.ler("eventos_ipe")
    uni = universo_ativo(arm)
    ipe = ipe.merge(uni[["cnpj", "ticker"]], on="cnpj")
    ipe["id"] = ipe["link"].map(id_cvm)
    if arm.existe("eventos_hist"):
        ipe = ipe[~ipe["id"].isin(arm.ler("eventos_hist")["id"])]
    if not len(ipe):
        return 0
    ev = _classificar_cvm(ipe.sort_values("data_divulgacao"), "CVM IPE", com_pdf=False)
    return arm.gravar("eventos_hist", ev, CHAVE)


def novos_rad(arm: Armazem, agora: pd.Timestamp | None = None) -> pd.DataFrame:
    """Documentos entregues hoje (e ontem, antes das 10h) por empresas do universo e ainda não vistos."""
    agora = agora or agora_brt()
    dias = [agora.date()] + ([agora.date() - dt.timedelta(days=1)] if agora.hour < 10 else [])
    rad = pd.concat([cvm.rad_documentos(d) for d in dias], ignore_index=True)
    if not len(rad):
        return pd.DataFrame()
    uni = universo_ativo(arm)
    rad = rad.merge(uni[["codigo_cvm", "cnpj", "ticker"]], on="codigo_cvm")
    rad["id"] = rad["link"].map(id_cvm)
    vistos = ids_vistos(arm)
    rad = rad[~rad["id"].isin(vistos) & (rad["id"] != "")].drop_duplicates("id")
    if not len(rad):
        return pd.DataFrame()
    ev = _classificar_cvm(rad, "CVM RAD", com_pdf=True)
    arm.gravar("eventos", ev, CHAVE)
    return ev


# =============================================================
# Notícias (Google News RSS), com deduplicação "semântica" simples
# =============================================================
def nome_curto(nome: str) -> str:
    n = re.sub(r"(?i)\s*-\s*em recupera[cç][aã]o judicial", "", nome)
    n = re.sub(r"(?i)\b(s\.?/?a\.?|holding|participa[cç][oõ]es|cia\.?|companhia)\b", " ", n)
    return re.sub(r"\s+", " ", re.sub(r"[().]", " ", n)).strip(" -/").title()


def _tokens(titulo: str) -> set[str]:
    t = re.sub(r"['’`]", "", str(titulo))
    return {w for w in re.findall(r"[a-z0-9]{3,}", normalizar(t)) if w not in STOP}


def _parecida(a: set[str], b: set[str], limite: float) -> bool:
    """Mesma notícia: Jaccard ≥ limite, ou (títulos com ≥ 5 palavras) sobreposição ≥ limite + 0,15 do menor."""
    if not (a and b):
        return False
    inter = len(a & b)
    if inter / len(a | b) >= limite:
        return True
    return min(len(a), len(b)) >= 5 and inter / min(len(a), len(b)) >= limite + 0.15


def consulta_noticias(r: pd.Series, cfg: dict[str, Any]) -> tuple[str, list[str]]:
    apelido = (cfg.get("noticias", {}).get("apelidos") or {}).get(r["ticker"]) or nome_curto(r["nome"])
    termos = [normalizar(apelido), r["ticker"][:4].lower(), r["ticker"].lower()]
    return f'"{r["ticker"]}" OR "{apelido}"', termos


def novas_noticias(arm: Armazem, alvos: pd.DataFrame, dias: int = 2) -> pd.DataFrame:
    """Notícias novas das empresas em `alvos` (cnpj, ticker, nome). Mesma notícia em vários veículos conta 1 vez."""
    cfg = carregar()
    limite = cfg.get("noticias", {}).get("similaridade_duplicada", 0.6)
    ant = todos(arm)
    vistos = set(ant["id"])
    recentes = ant[(ant["fonte"] == "Google News") & (ant["data_divulgacao"] >= agora_brt() - pd.Timedelta(days=5))]
    linhas = []
    for _, r in alvos.iterrows():
        consulta, termos = consulta_noticias(r, cfg)
        try:
            df = noticias.buscar(consulta, dias=dias)
        except Exception:  # noqa: BLE001 — notícia é secundária; a falha aparece na saúde do vigia
            continue
        if not len(df):
            continue
        ja = [_tokens(t) for t in recentes.loc[recentes["cnpj"] == r["cnpj"], "assunto"]]
        for n in df.sort_values("data_divulgacao").itertuples(index=False):
            nid = f"news:{n.id}"
            tn = normalizar(n.titulo)
            if nid in vistos or not any(t and t in tn for t in termos):
                continue
            tok = _tokens(n.titulo)
            if any(_parecida(tok, t, limite) for t in ja):
                continue
            ja.append(tok)
            vistos.add(nid)
            c = classificar(n.titulo)
            linhas.append(
                {
                    "id": nid, "fonte": "Google News", "cnpj": r["cnpj"], "ticker": r["ticker"],
                    "empresa": r["nome"], "data_divulgacao": n.data_divulgacao, "categoria_cvm": "",
                    "assunto": n.titulo[:300], "categoria": c.categoria, "materialidade": c.materialidade,
                    "direcao": c.direcao, "horizonte": c.horizonte, "rotina": c.rotina,
                    "resumo": f"{n.titulo} ({n.fonte})"[:240], "link": n.link, "motivo": c.motivo,
                }
            )
    out = pd.DataFrame(linhas)
    if len(out):
        arm.gravar("eventos", out, CHAVE)
    return out
