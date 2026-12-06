"""Regras de alerta imediato, anti-spam e horário de silêncio.

- Carteira: materialidade ≥ 3, anúncio/corte de provento, reapresentação, gatilho de tese, queda intradiária.
- Fora da carteira: materialidade ≥ 4 e só se estiver no top N do ranking ou na watchlist.
- Sistema: falha de fonte ou robô parado.
- Vários alertas na mesma rodada viram UMA mensagem. Entre 23h e 7h só 🔴 sai na hora; o resto espera as 7h.
- Cada alerta tem uma chave; a mesma chave nunca é enviada duas vezes (tabela `alertas_enviados`).
Formato: emoji de nível, ticker, o que aconteceu em 1 frase, por que importa e link.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.carteira import cofre
from vellus.saidas import telegram
from vellus.saidas.telegram import esc

ORDEM = {"🔴": 0, "⚠️": 1, "🟡": 2, "🟢": 3}
DIRECAO = {-1: "negativo", 0: "neutro", 1: "positivo"}


@dataclass
class Alerta:
    nivel: str
    ticker: str
    texto: str
    porque: str
    link: str
    chave: str
    criado_em: pd.Timestamp | None = None

    def html(self) -> str:
        link = f'\n<a href="{esc(self.link)}">fonte</a>' if self.link else ""
        return (f"{self.nivel} <b>{esc(self.ticker)}</b> — {esc(self.texto)}\n"
                f"<i>Por que importa:</i> {esc(self.porque)}{link}")


def chave_evento(r: Any) -> str:
    """Versões novas do mesmo documento da CVM não geram alerta de novo."""
    i = str(r["id"])
    return i.rsplit("-", 1)[0] if i.startswith("cvm:") else i


def de_eventos(ev: pd.DataFrame, carteira: dict[str, str], top: dict[str, int], watch: set[str],
               cfg: dict[str, Any]) -> list[Alerta]:
    """carteira: ticker → tese; top: ticker → posição no ranking (só o top N); watch: tickers observados."""
    if ev is None or not len(ev):
        return []
    ce = cfg["eventos"]
    out = []
    for _, r in ev.iterrows():
        t, m, d = r["ticker"], int(r["materialidade"]), int(r["direcao"])
        provento = (r["categoria"] == "dividendos/JCP" and not bool(r.get("rotina", False))
                    and str(r.get("fonte", "")).startswith("CVM"))
        detalhe = f"{r['categoria']}, materialidade {m}/5, {DIRECAO[d]}, {r['horizonte']}"
        if t in carteira:
            if not (m >= ce["materialidade_alerta_carteira"] or provento):
                continue
            if str(r.get("fonte")) == "Google News" and d == 0:
                continue  # notícia neutra da carteira vai para o resumo diário, não para alerta
            tese = carteira[t]
            porque = f"está na carteira{' (tese: ' + tese[:140] + ')' if tese else ''} · {detalhe}"
        elif m >= ce["materialidade_alerta_fora"] and (t in top or t in watch):
            porque = (f"{'#' + str(top[t]) + ' do ranking' if t in top else 'na watchlist'} · {detalhe}")
        else:
            continue
        nivel = "🔴" if d < 0 and m >= 3 else "🟢" if d > 0 else "🟡"
        if str(r.get("fonte")) == "Google News":
            porque += " · notícia (fonte secundária)"
        out.append(Alerta(nivel, t, str(r["resumo"]), porque, str(r.get("link") or ""), chave_evento(r)))
    return out


def silencio(agora: pd.Timestamp, cfg: dict[str, Any]) -> bool:
    s = cfg["horarios"]["silencio"]
    ini, fim = pd.Timestamp(s["inicio"]).time(), pd.Timestamp(s["fim"]).time()
    h = agora.time()
    return h >= ini or h < fim if ini > fim else ini <= h < fim


def despachar(arm: Armazem, novos: list[Alerta], agora: pd.Timestamp, cfg: dict[str, Any],
              enviar: bool = True) -> dict[str, int]:
    """Filtra os já enviados, aplica o silêncio noturno, junta tudo numa mensagem e registra.
    O registro não revela a carteira: chaves com HMAC e fila de pendentes cifrada."""
    enviados = set(arm.ler("alertas_enviados")["chave"]) if arm.existe("alertas_enviados") else set()
    fila = [Alerta(**{k: v for k, v in r.items() if k in Alerta.__dataclass_fields__})
            for r in cofre.ler(arm, "alertas_pendentes", [])]
    vistos: set[str] = set()
    todos = []
    for a in fila + novos:
        h = cofre.apelido(a.chave)
        if h in enviados or h in vistos:
            continue
        vistos.add(h)
        a.criado_em = pd.Timestamp(a.criado_em) if a.criado_em is not None and not pd.isna(a.criado_em) else agora
        todos.append(a)
    quieto = silencio(agora, cfg)
    agora_vai = [a for a in todos if not quieto or a.nivel == "🔴"]
    espera = [a for a in todos if a not in agora_vai]
    ok = True
    if agora_vai:
        agora_vai.sort(key=lambda a: (ORDEM.get(a.nivel, 9), a.ticker))
        cab = f"⚡ <b>Comitê Vellus — alerta {agora:%d/%m %H:%M}</b>"
        corpo = "\n\n".join(a.html() for a in agora_vai)
        ok = telegram.enviar(f"{cab}\n\n{corpo}") if enviar else True
    if ok and agora_vai:
        arm.gravar("alertas_enviados", pd.DataFrame(
            [{"chave": cofre.apelido(a.chave), "nivel": a.nivel, "data_divulgacao": a.criado_em, "enviado_em": agora}
             for a in agora_vai]), ["chave"])
    restantes = espera if ok else espera + agora_vai
    if restantes or arm.existe("alertas_pendentes"):
        cofre.gravar(arm, "alertas_pendentes", [{**asdict(a), "criado_em": str(a.criado_em)} for a in restantes])
    return {"enviados": len(agora_vai) if ok else 0, "pendentes": len(restantes)}
