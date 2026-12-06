"""Classificação de eventos por regras (config/eventos.yaml): categoria, materialidade 1–5, direção e horizonte.

Sem LLM e sem números inventados: o resumo é o assunto escrito pela empresa (ou o título da notícia) com o link.
"""

from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass
from functools import cache
from typing import Any

import yaml

from vellus.config import RAIZ
from vellus.fontes.base import get

CAMINHO = RAIZ / "config" / "eventos.yaml"


@cache
def regras() -> dict[str, Any]:
    with open(CAMINHO, encoding="utf-8") as f:
        r = yaml.safe_load(f)
    r["_cat"] = [(c["nome"], re.compile(c["regex"]), c["ajuste"], c["horizonte"]) for c in r["categorias"]]
    r["_rotina"] = re.compile(r["rotina"])
    r["_neg"] = re.compile(r["negativas"])
    r["_pos"] = re.compile(r["positivas"])
    r["_fortes"] = [(re.compile(k), v) for k, v in r["fortes"].items()]
    return r


def normalizar(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


@dataclass
class Classificacao:
    categoria: str
    materialidade: int
    direcao: int  # −1, 0, +1
    horizonte: str
    rotina: bool
    motivo: str  # quais regras casaram (auditoria)


def _contar(rx: re.Pattern[str], texto: str, teto: int = 3) -> int:
    return min(len(rx.findall(texto)), teto)


def classificar(titulo: str, texto: str = "", categoria_cvm: str | None = None) -> Classificacao:
    """titulo = categoria/tipo/assunto da CVM ou título da notícia; texto = começo do PDF (opcional).
    categoria_cvm = None → notícia (materialidade inicial e teto de notícia)."""
    r = regras()
    t, x = normalizar(titulo), normalizar(texto)[:6000]
    tudo = f"{t} {x}"
    noticia = categoria_cvm is None
    if noticia:
        base = r["base_noticia"]
    else:
        cc = normalizar(categoria_cvm)
        base = next((v for k, v in r["base_cvm"].items() if cc.startswith(k)), r["base_cvm"]["outros"])

    motivo = []
    cat, ajuste, horiz = "outros", 0, "curto"
    for nome, rx, aj, hz in r["_cat"]:  # prioriza o título; o texto só decide se o título não casar nada
        if rx.search(t):
            cat, ajuste, horiz = nome, aj, hz
            motivo.append(f"categoria pelo título: {nome}")
            break
    else:
        for nome, rx, aj, hz in r["_cat"]:
            if rx.search(x):
                cat, ajuste, horiz = nome, min(aj, 1), hz
                motivo.append(f"categoria pelo texto: {nome}")
                break

    forte = 0
    for rx, v in r["_fortes"]:
        if rx.search(tudo):
            forte = max(forte, v)
    if forte:
        motivo.append(f"termo forte +{forte}")

    rotina = bool(r["_rotina"].search(t)) and not forte
    saldo = 2 * (_contar(r["_pos"], t) - _contar(r["_neg"], t)) + (_contar(r["_pos"], x) - _contar(r["_neg"], x))
    direcao = 1 if saldo >= 2 else -1 if saldo <= -2 else 0
    if rotina:
        mat, direcao = 1, 0
        motivo.append("rotina")
    else:
        mat = base + ajuste + forte
        if cat == "outros" and not forte:
            mat = min(mat, 2)
        if base <= 1 and forte < 2:
            mat = min(mat, r["teto_base_baixa"])
    teto = r["max_noticia"] if noticia else 5
    mat = int(max(1, min(teto, mat)))
    if direcao:
        motivo.append(f"direção {'+' if direcao > 0 else '−'} (saldo {saldo:+d})")
    return Classificacao(cat, mat, direcao, horiz, rotina, "; ".join(motivo))


# =============================================================
# Texto do PDF (só para documentos novos de empresas do universo)
# =============================================================
def texto_pdf(link: str, paginas: int = 2, timeout: float = 20) -> str:
    """Primeiras páginas do PDF do RAD. Falha → string vazia (a classificação usa só o assunto)."""
    if not link:
        return ""
    try:
        import pypdf

        r = get(link, timeout=timeout, tentativas=1)
        if not r.content.startswith(b"%PDF"):
            return ""
        pdf = pypdf.PdfReader(io.BytesIO(r.content))
        return "\n".join((p.extract_text() or "") for p in pdf.pages[:paginas])
    except Exception:  # noqa: BLE001 — PDF ruim não pode derrubar o vigia
        return ""


def titulo_do_pdf(texto: str) -> str:
    """Linha logo abaixo de 'FATO RELEVANTE' / 'COMUNICADO AO MERCADO' (o título que a empresa deu)."""
    linhas = [ln.strip() for ln in texto.splitlines() if ln.strip()]
    for i, ln in enumerate(linhas[:40]):
        if re.fullmatch(r"(?i)(fato relevante|comunicado ao mercado|aviso aos acionistas)\.?", ln):
            seg = linhas[i + 1] if i + 1 < len(linhas) else ""
            if 5 <= len(seg) <= 160 and not re.match(r"(?i)^(a |o |rio de janeiro|s[aã]o paulo|bras[ií]lia)", seg):
                return seg
    return ""
