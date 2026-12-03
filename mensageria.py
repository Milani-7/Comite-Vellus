"""
TELEGRAM — envia o relatório e lê seus comandos.
Usa as variáveis TELEGRAM_TOKEN e TELEGRAM_CHAT_ID (segredos do GitHub).
"""

import os
from pathlib import Path

import requests

LIMITE = 4000


def _cred():
    return os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")


def configurado():
    t, c = _cred()
    return bool(t and c)


def _partes(texto):
    """Divide mensagens longas em blocos que o Telegram aceita, quebrando em linhas."""
    blocos, atual = [], ""
    for linha in texto.split("\n"):
        if len(atual) + len(linha) + 1 > LIMITE:
            blocos.append(atual)
            atual = ""
        atual += linha + "\n"
    return blocos + [atual] if atual.strip() else blocos


def enviar(texto, html=True):
    token, chat = _cred()
    if not token or not chat:
        print("(Telegram não configurado: mensagem não enviada)")
        return False
    ok = True
    for bloco in _partes(texto):
        dados = {"chat_id": chat, "text": bloco, "disable_web_page_preview": "true"}
        if html:
            dados["parse_mode"] = "HTML"
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", data=dados, timeout=30)
        if r.status_code != 200 and html:  # se o HTML der problema, manda como texto puro
            dados.pop("parse_mode")
            r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", data=dados, timeout=30)
        if r.status_code != 200:
            print(f"Telegram respondeu {r.status_code}: {r.text[:200]}")
        ok &= r.status_code == 200
    return ok


def enviar_arquivo(caminho, legenda=""):
    token, chat = _cred()
    if not token or not chat:
        return False
    with open(caminho, "rb") as f:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendDocument", timeout=120,
                          data={"chat_id": chat, "caption": legenda[:1000]},
                          files={"document": (Path(caminho).name, f)})
    return r.status_code == 200


def ler_comandos(offset):
    """Mensagens novas enviadas ao robô. Só aceita mensagens do SEU chat."""
    token, chat = _cred()
    r = requests.get(f"https://api.telegram.org/bot{token}/getUpdates",
                     params={"offset": offset, "timeout": 0}, timeout=30)
    r.raise_for_status()
    msgs, novo_offset = [], offset
    for u in r.json().get("result", []):
        novo_offset = max(novo_offset, u["update_id"] + 1)
        m = u.get("message") or u.get("edited_message") or {}
        if str(m.get("chat", {}).get("id")) == str(chat) and m.get("text", "").startswith("/"):
            msgs.append(m["text"])
    return msgs, novo_offset
