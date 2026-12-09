"""Aviso de modelo desatualizado: saiu ITR/DFP ou release de uma empresa que tem modelo em `modelos/<TICKER>/`.

Regra: o modelo vale até a data do arquivo (`<TICKER>_modelo_AAAA-MM-DD.xlsx`). Qualquer documento de resultado
entregue à CVM depois dessa data pede revisão. São dois sinais:
- ITR/DFP (tabela `documentos_cvm`, dados abertos da CVM; chega com ~1 dia de atraso);
- release de resultados no RAD/IPE (tabela de eventos; chega em minutos pelo vigia).
Cada documento gera um aviso só (a chave não se repete).
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.eventos.alertas import Alerta
from vellus.eventos.classificador import normalizar
from vellus.indicadores.contabil import nome_trimestre

RAIZ = Path(__file__).resolve().parents[2] / "modelos"
ARQUIVO = re.compile(r"^(?P<t>[A-Z0-9]{4,6})_modelo_(?P<d>\d{4}-\d{2}-\d{2})\.xlsx$")
RELEASE = re.compile(r"release|resultado|demonstrac|desempenho|\b[1-4]t\d{2}\b")
NAO_RELEASE = re.compile(r"teleconferencia|webcast|convite|calendario|apresentacao institucional|\bapimec\b")
CAT_RESULTADO = ("dados economico-financeiros", "comunicado ao mercado", "fato relevante")


def modelos(raiz: Path = RAIZ) -> dict[str, pd.Timestamp]:
    """Ticker → data do modelo mais recente."""
    out: dict[str, pd.Timestamp] = {}
    if not raiz.exists():
        return out
    for arq in raiz.glob("*/*_modelo_*.xlsx"):
        m = ARQUIVO.match(arq.name)
        if m and m["t"] == arq.parent.name:
            d = pd.Timestamp(m["d"])
            out[m["t"]] = max(out.get(m["t"], d), d)
    return out


def _do_modelo(ticker: object, mods: dict[str, pd.Timestamp]) -> str | None:
    """O ticker do evento pertence a qual modelo? (compara a raiz de 4 letras: PINE4 ~ PINE3, BPAC11 ~ BPAC5)."""
    t = str(ticker or "")[:4]
    return next((m for m in mods if m[:4] == t), None) if t else None


def _como_revisar(t: str, rotulo: str) -> str:
    return f'peça no Claude Code: "revisa o modelo da {t} com o {rotulo}" (skill /modelar)'


def de_documentos(docs: pd.DataFrame, uni: pd.DataFrame, mods: dict[str, pd.Timestamp]) -> list[Alerta]:
    """ITR/DFP entregues depois da data do modelo."""
    if docs is None or not len(docs) or not mods:
        return []
    d = docs.merge(uni[["cnpj", "ticker"]], on="cnpj")
    out = []
    for r in d.sort_values("data_divulgacao").itertuples(index=False):
        t = _do_modelo(r.ticker, mods)
        if not t or pd.Timestamp(r.data_divulgacao).normalize() <= mods[t]:
            continue
        rotulo = nome_trimestre(r.dt_refer) if r.tipo == "ITR" else f"4T{r.dt_refer.year % 100:02d}"
        reap = f" (reapresentação v{r.versao})" if r.versao > 1 else ""
        out.append(Alerta(
            "🟡", t, f"saiu o {r.tipo} {rotulo}{reap}; o modelo de {mods[t]:%d/%m/%Y} ficou desatualizado",
            _como_revisar(t, rotulo), str(getattr(r, "link", "") or ""),
            f"modelo:{t}:{r.tipo}:{r.dt_refer:%Y-%m-%d}:v{r.versao}"))
    return out


def de_eventos(ev: pd.DataFrame, mods: dict[str, pd.Timestamp]) -> list[Alerta]:
    """Release de resultados (RAD/IPE) entregue depois da data do modelo."""
    if ev is None or not len(ev) or not mods:
        return []
    out = []
    for _, r in ev.iterrows():
        if not str(r.get("fonte", "")).startswith("CVM"):
            continue
        t = _do_modelo(r.get("ticker"), mods)
        if not t or pd.Timestamp(r["data_divulgacao"]).normalize() <= mods[t]:
            continue
        cat = normalizar(str(r.get("categoria_cvm", "")))
        texto = normalizar(f"{r.get('assunto', '')} {r.get('resumo', '')}")
        if not cat.startswith(CAT_RESULTADO) or not RELEASE.search(texto) or NAO_RELEASE.search(texto):
            continue
        if cat.startswith(("comunicado", "fato")) and r.get("categoria") != "resultado/guidance":
            continue  # comunicado/fato só conta se o classificador também viu resultado
        tri = re.search(r"\b([1-4]t\d{2})\b", texto)
        rotulo = tri.group(1).upper() if tri else "trimestre novo"
        out.append(Alerta(
            "🟡", t, f"release de resultados: {str(r.get('assunto', ''))[:120]}",
            f"o modelo de {mods[t]:%d/%m/%Y} é anterior · {_como_revisar(t, rotulo)}",
            str(r.get("link") or ""), f"modelo:{t}:{str(r['id']).rsplit('-', 1)[0]}"))
    return out


def alertas(arm: Armazem, raiz: Path = RAIZ) -> list[Alerta]:
    """Todos os avisos de modelo desatualizado (ITR/DFP + releases)."""
    from vellus.eventos.coleta import todos, universo_ativo

    mods = modelos(raiz)
    if not mods:
        return []
    out = []
    if arm.existe("documentos_cvm") and arm.existe("universo"):
        out += de_documentos(arm.ler("documentos_cvm"), universo_ativo(arm), mods)
    out += de_eventos(todos(arm), mods)
    return out
