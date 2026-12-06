"""Cofre da carteira: tudo que revela a carteira fica CIFRADO (o repositório é público).

Chave: o segredo CARTEIRA_CHAVE, se existir; senão, derivada do TELEGRAM_TOKEN (HKDF-SHA256), que já é segredo.
→ Não é preciso configurar nada novo. Se trocar o token do bot, use /exportar antes (a chave muda junto).
Cifra: Fernet (AES-128-CBC + HMAC-SHA256), biblioteca `cryptography`.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from typing import Any

import pandas as pd
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from vellus.armazenamento.armazem import Armazem


class SemChave(RuntimeError):
    pass


def _segredo() -> bytes:
    s = os.environ.get("CARTEIRA_CHAVE") or os.environ.get("TELEGRAM_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")
    if not s:
        raise SemChave("sem CARTEIRA_CHAVE nem TELEGRAM_TOKEN: a carteira não pode ser lida nem gravada")
    return s.encode()


def chave() -> bytes:
    k = HKDF(algorithm=hashes.SHA256(), length=32, salt=b"comite-vellus/carteira/v1", info=b"fernet").derive(
        _segredo())
    return base64.urlsafe_b64encode(k)


def cifrar(obj: Any) -> bytes:
    return Fernet(chave()).encrypt(json.dumps(obj, ensure_ascii=False, default=str).encode())


def decifrar(blob: bytes) -> Any:
    try:
        return json.loads(Fernet(chave()).decrypt(blob))
    except InvalidToken as e:
        raise SemChave("a chave não abre a carteira salva (o token do bot mudou?)") from e


def apelido(texto: str) -> str:
    """Hash com chave (HMAC): permite saber se um alerta já foi enviado sem revelar o ticker."""
    try:
        k = chave()
    except SemChave:  # rodando sem segredo (local): nada é enviado mesmo; hash simples
        k = b"local"
    return hmac.new(k, texto.encode(), hashlib.sha256).hexdigest()[:24]


def ler(arm: Armazem, tabela: str, padrao: Any) -> Any:
    if not arm.existe(tabela):
        return padrao
    df = arm.ler(tabela)
    return decifrar(bytes(df["blob"].iloc[-1])) if len(df) else padrao


def gravar(arm: Armazem, tabela: str, obj: Any) -> None:
    agora = pd.Timestamp.now(tz="America/Sao_Paulo").tz_localize(None)
    arm.substituir(tabela, pd.DataFrame({"blob": [cifrar(obj)], "data_divulgacao": [agora]}))
