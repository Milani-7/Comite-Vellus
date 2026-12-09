"""Telegram: envio de mensagens/arquivos e leitura de comandos (mesmo bot do v1).

Segredos (GitHub → Settings → Secrets): TELEGRAM_TOKEN (ou TELEGRAM_BOT_TOKEN) e TELEGRAM_CHAT_ID.
Sem segredo configurado, nada é enviado e a função devolve False (o resto da rodada continua).
Comandos só são aceitos do TELEGRAM_CHAT_ID configurado.
"""

from __future__ import annotations

import html
import os
import time
from pathlib import Path
from typing import Any

import requests

LIMITE = 4000
ESPERAS = (10, 30, 60, 120)  # segundos entre tentativas quando a rede do runner falha (~3,5 min no total)
API = "https://api.telegram.org/bot{token}/{metodo}"


def _cred() -> tuple[str | None, str | None]:
    return os.environ.get("TELEGRAM_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")


def configurado() -> bool:
    t, c = _cred()
    return bool(t and c)


def esc(s: object) -> str:
    return html.escape(str(s), quote=False)


def _partes(texto: str) -> list[str]:
    blocos, atual = [], ""
    for linha in texto.split("\n"):
        if len(atual) + len(linha) + 1 > LIMITE:
            blocos.append(atual)
            atual = ""
        atual += linha + "\n"
    return [*blocos, atual] if atual.strip() else blocos


def _chamar(metodo: str, timeout: float = 30, esperas: tuple[float, ...] = ESPERAS, **kw: Any) -> requests.Response:
    """POST na API do Telegram. Falha de rede (sem conexão, tempo esgotado) é tentada de novo; só a última
    tentativa propaga o erro. Resposta HTTP (mesmo 4xx/5xx) volta para quem chamou decidir."""
    token, _ = _cred()
    for i in range(len(esperas) + 1):
        for f in (kw.get("files") or {}).values():  # arquivo: volta ao início antes de reenviar
            arq = f[1] if isinstance(f, tuple) else f
            if hasattr(arq, "seek"):
                arq.seek(0)
        try:
            return requests.post(API.format(token=token, metodo=metodo), timeout=timeout, **kw)
        except (requests.ConnectionError, requests.Timeout) as e:
            if i == len(esperas):
                raise
            print(f"Telegram: falha de rede ({type(e).__name__}); nova tentativa em {esperas[i]:.0f}s")
            time.sleep(esperas[i])
    raise AssertionError("inalcançável")


def enviar(texto: str, html_: bool = True, chat_id: str | None = None) -> bool:
    token, chat = _cred()
    chat = chat_id or chat
    if not token or not chat:
        # no GitHub os logs são públicos: o texto (que pode citar a carteira) só aparece em execução local
        print("(Telegram não configurado: mensagem não enviada)" + ("" if os.environ.get("CI") else "\n" + texto))
        return False
    ok = True
    for bloco in _partes(texto):
        dados = {"chat_id": chat, "text": bloco, "disable_web_page_preview": "true"}
        if html_:
            dados["parse_mode"] = "HTML"
        r = _chamar("sendMessage", data=dados)
        if r.status_code != 200 and html_:  # HTML inválido → manda como texto puro
            dados.pop("parse_mode")
            r = _chamar("sendMessage", data=dados)
        if r.status_code != 200:
            print(f"Telegram respondeu {r.status_code}: {r.text[:200]}")
        ok &= r.status_code == 200
    return ok


def enviar_arquivo(caminho: str | Path, legenda: str = "") -> bool:
    token, chat = _cred()
    if not token or not chat:
        print(f"(Telegram não configurado: arquivo {caminho} não enviado)")
        return False
    with open(caminho, "rb") as f:
        r = _chamar("sendDocument", timeout=120, data={"chat_id": chat, "caption": legenda[:1000]},
                    files={"document": (Path(caminho).name, f)})
    if r.status_code != 200:
        print(f"Telegram respondeu {r.status_code}: {r.text[:200]}")
    return r.status_code == 200


def atualizacoes(offset: int | None) -> list[dict]:
    """Mensagens novas enviadas ao bot (getUpdates). Só as do chat configurado."""
    token, chat = _cred()
    if not token or not chat:
        return []
    r = _chamar("getUpdates", data={"offset": offset or 0, "timeout": 0, "allowed_updates": '["message"]'})
    r.raise_for_status()
    out = []
    for u in r.json().get("result", []):
        m = u.get("message") or {}
        out.append({"update_id": u["update_id"], "texto": m.get("text", ""),
                    "do_dono": str(m.get("chat", {}).get("id")) == str(chat), "data": m.get("date")})
    return out
