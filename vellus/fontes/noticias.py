"""FONTE: Google News RSS (notícias por empresa). Secundária: o IPE/RAD da CVM é a fonte primária."""

from __future__ import annotations

import email.utils
import hashlib
import re
import xml.etree.ElementTree as ET

import pandas as pd

from vellus.fontes.base import Verificacao, get, medir

URL = "https://news.google.com/rss/search"


def buscar(consulta: str, dias: int = 7) -> pd.DataFrame:
    r = get(URL, params={"q": f"{consulta} when:{dias}d", "hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"})
    r.raise_for_status()
    itens = []
    for it in ET.fromstring(r.content).iter("item"):
        titulo = it.findtext("title") or ""
        fonte = it.findtext("source") or ""
        data = email.utils.parsedate_to_datetime(it.findtext("pubDate") or "")
        titulo_limpo = re.sub(rf"\s+-\s+{re.escape(fonte)}$", "", titulo)
        itens.append(
            {
                "consulta": consulta,
                "titulo": titulo_limpo,
                "fonte": fonte,
                "link": it.findtext("link"),
                "data_divulgacao": pd.Timestamp(data).tz_convert("America/Sao_Paulo").tz_localize(None),
                "id": hashlib.sha1(titulo_limpo.lower().encode()).hexdigest()[:16],
            }
        )
    return pd.DataFrame(itens)


def verificar() -> list[Verificacao]:
    def v(x: Verificacao) -> None:
        df = buscar('"Taesa" OR "TAEE11"')
        x.colunas, x.linhas = list(df.columns), len(df)
        x.ultimo_dado = str(df["data_divulgacao"].max()) if len(df) else None
        x.historico_desde = "só ~30 dias (o RSS não guarda histórico; o robô passa a acumular)"

    return [medir("Google News RSS", "notícias por empresa (contexto)", URL, "minutos", v)]
