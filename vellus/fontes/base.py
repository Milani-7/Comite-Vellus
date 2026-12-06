"""Infraestrutura comum das fontes: HTTP com retentativa, cache em disco e o resultado de verificação."""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import time
import zipfile
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from vellus.config import PASTA_CACHE

UA = {"User-Agent": "Mozilla/5.0 (Comite Vellus; uso pessoal, sem fins comerciais)"}
_sessao = requests.Session()
_sessao.headers.update(UA)


def get(url: str, *, tentativas: int = 3, timeout: float = 60, **kw: Any) -> requests.Response:
    """GET com retentativa exponencial. Erros 4xx (menos 429) não são repetidos."""
    ultimo: Exception | None = None
    for i in range(tentativas):
        try:
            r = _sessao.get(url, timeout=timeout, **kw)
            if r.status_code == 429 or r.status_code >= 500:
                r.raise_for_status()
            return r
        except requests.RequestException as e:
            ultimo = e
            resp = getattr(e, "response", None)
            if resp is not None and 400 <= resp.status_code < 500 and resp.status_code != 429:
                raise
            time.sleep(2**i)
    assert ultimo is not None
    raise ultimo


def post(url: str, *, timeout: float = 60, **kw: Any) -> requests.Response:
    r = _sessao.post(url, timeout=timeout, **kw)
    r.raise_for_status()
    return r


def baixar(url: str, nome: str | None = None, *, max_idade_h: float | None = None) -> tuple[Path, bool]:
    """Baixa para o cache só se o servidor tiver versão nova (If-Modified-Since).
    `max_idade_h`: se a cópia local for mais nova que isso, nem consulta o servidor.
    Devolve (caminho, mudou). Se o servidor falhar e houver cópia, usa a cópia."""
    PASTA_CACHE.mkdir(parents=True, exist_ok=True)
    destino = PASTA_CACHE / (nome or url.rsplit("/", 1)[-1].split("?")[0])
    meta_arq = PASTA_CACHE / "controle.json"
    meta: dict[str, str] = json.loads(meta_arq.read_text()) if meta_arq.exists() else {}
    if destino.exists() and max_idade_h is not None:
        idade = (time.time() - destino.stat().st_mtime) / 3600
        if idade < max_idade_h:
            return destino, False
    cab = {}
    if destino.exists() and url in meta:
        cab["If-Modified-Since"] = meta[url]
    try:
        for tentativa in range(4):  # downloads grandes às vezes caem no meio: tenta de novo
            r = get(url, headers=cab, timeout=600, stream=True)
            if r.status_code == 304:
                destino.touch()
                return destino, False
            r.raise_for_status()
            tmp = destino.with_suffix(destino.suffix + ".tmp")
            try:
                with open(tmp, "wb") as f:
                    for bloco in r.iter_content(1 << 20):
                        f.write(bloco)
                esperado = int(r.headers.get("Content-Length") or 0)
                if esperado and tmp.stat().st_size != esperado:
                    raise OSError(f"download incompleto ({tmp.stat().st_size} de {esperado} bytes)")
                break
            except (requests.RequestException, OSError):
                tmp.unlink(missing_ok=True)
                if tentativa == 3:
                    raise
                time.sleep(5 * (tentativa + 1))
        tmp.replace(destino)
        meta[url] = r.headers.get("Last-Modified", "")
        meta_arq.write_text(json.dumps(meta, indent=1))
        return destino, True
    except Exception:
        if destino.exists():
            return destino, False
        raise


def ler_csv_zip(caminho: Path, padrao_nome: str, **kw: Any) -> pd.DataFrame | None:
    """Lê um CSV de dentro de um zip pelo final do nome (ex.: '_BPA_con_2025.csv')."""
    with zipfile.ZipFile(caminho) as z:
        alvo = [n for n in z.namelist() if n.lower().endswith(padrao_nome.lower())]
        if not alvo:
            return None
        with z.open(alvo[0]) as f:
            codificacao = str(kw.pop("encoding", "latin-1"))
            opcoes: dict[str, Any] = {"sep": ";", "dtype": str, "on_bad_lines": "skip"} | kw
            return pd.read_csv(io.TextIOWrapper(f, encoding=codificacao), **opcoes)


def resumir_erro(e: BaseException) -> str:
    resp = getattr(e, "response", None)
    if resp is not None and getattr(resp, "status_code", None):
        return f"HTTP {resp.status_code}"
    return f"{e.__class__.__name__}: {str(e)[:120]}"


@dataclass
class Verificacao:
    """Resultado de `verificar()` de uma fonte: vira linha do relatório de fontes."""

    fonte: str
    uso: str
    url: str
    ok: bool = False
    detalhe: str = ""
    colunas: list[str] = field(default_factory=list)
    linhas: int | None = None
    historico_desde: str | None = None
    ultimo_dado: str | None = None
    atraso_dias: float | None = None  # hoje − último dado
    latencia: str = ""  # quanto tempo entre o fato e a fonte publicar
    tempo_resposta_s: float | None = None
    verificado_em: str = field(default_factory=lambda: dt.datetime.now(dt.UTC).isoformat(timespec="seconds"))

    def como_dict(self) -> dict[str, Any]:
        return asdict(self)


def medir(fonte: str, uso: str, url: str, latencia: str, func: Callable[[Verificacao], None]) -> Verificacao:
    """Roda a checagem `func`, mede o tempo e captura qualquer erro (falhar alto, sem derrubar o robô)."""
    v = Verificacao(fonte=fonte, uso=uso, url=url, latencia=latencia)
    t0 = time.time()
    try:
        func(v)
        if not v.detalhe:
            v.ok = True
    except Exception as e:  # noqa: BLE001 — o objetivo é registrar qualquer falha
        v.ok, v.detalhe = False, resumir_erro(e)
    v.tempo_resposta_s = round(time.time() - t0, 2)
    if v.ultimo_dado:
        with contextlib.suppress(ValueError):
            v.atraso_dias = (dt.date.today() - pd.Timestamp(v.ultimo_dado).date()).days
    return v
