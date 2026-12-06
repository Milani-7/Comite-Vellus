"""Base de documentos de uma empresa para modelagem (releases, apresentações, fatos relevantes).

Baixa do RAD/CVM os PDFs listados no índice IPE (`eventos_hist`) e grava texto pesquisável com marcas de página em
`modelos/<TICKER>/docs/`, mais um `indice.csv`. Só baixa o que ainda não existe. A pasta `docs/` não vai para o git
(é regenerável); o modelo cita documento + página.

Uso: `uv run python -m vellus.modelagem.documentos BPAC11 [anos]`
"""

from __future__ import annotations

import io
import re
import sys
import unicodedata

import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.config import RAIZ
from vellus.fontes.base import get

# assuntos/categorias que interessam para modelar (ordem = prioridade)
FILTROS = [
    ("release", r"(?i)^(?!.*cronograma).*(release|an.lise gerencial|resultado.*trimestr|demonstra..o de resultado)"),
    ("apresentacao", r"(?i)apresenta..es? a analistas|apresenta..o.*resultado|apresenta..o institucional"
     r"|apresenta..o da teleconfer"),
    ("fato_relevante", r"(?i)^fato relevante$"),
    ("guidance", r"(?i)proje..es|guidance"),
]


def _slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:50]


def listar(arm: Armazem, cnpj: str, anos: int = 5) -> pd.DataFrame:
    desde = (pd.Timestamp.today() - pd.DateOffset(years=anos)).strftime("%Y-%m-%d")
    ev = arm.sql(f"select data_divulgacao, categoria_cvm, assunto, link, id from eventos_hist "
                 f"where cnpj='{cnpj}' and data_divulgacao >= '{desde}' order by data_divulgacao desc")
    linhas = []
    for _, e in ev.iterrows():
        texto = f"{e['assunto']} {e['categoria_cvm']}"
        for tipo, rx in FILTROS:
            alvo = e["categoria_cvm"] if tipo == "fato_relevante" else texto
            if re.search(rx, str(alvo)) and not re.search(r"(?i)ingl[eê]s|english", texto):
                linhas.append({**e.to_dict(), "tipo": tipo})
                break
    return pd.DataFrame(linhas)


def baixar(ticker: str, anos: int = 5) -> pd.DataFrame:
    arm = Armazem()
    u = arm.sql(f"select cnpj from universo where ticker='{ticker}' order by data_universo desc limit 1")
    if not len(u):
        raise SystemExit(f"{ticker} não está no universo")
    cnpj = u["cnpj"].iloc[0]
    pasta = RAIZ / "modelos" / ticker / "docs"
    pasta.mkdir(parents=True, exist_ok=True)
    docs = listar(arm, cnpj, anos)
    import pypdf

    saida = []
    for _, d in docs.iterrows():
        nome = f"{pd.Timestamp(d['data_divulgacao']):%Y-%m-%d}_{d['tipo']}_{_slug(str(d['assunto']))}.txt"
        arq = pasta / nome
        if not arq.exists():
            try:
                r = get(d["link"], timeout=60, tentativas=2)
                if not r.content.startswith(b"%PDF"):
                    continue
                pdf = pypdf.PdfReader(io.BytesIO(r.content))
                partes = [f"### {d['assunto']} — divulgado em {pd.Timestamp(d['data_divulgacao']):%d/%m/%Y}\n"
                          f"### fonte: {d['link']}\n"]
                for i, p in enumerate(pdf.pages, 1):
                    partes.append(f"\n=== página {i} ===\n{p.extract_text() or ''}")
                arq.write_text("".join(partes), encoding="utf-8")
            except Exception as ex:  # noqa: BLE001
                print(f"falhou {nome}: {ex}")
                continue
        saida.append({"arquivo": nome, "tipo": d["tipo"], "data": d["data_divulgacao"], "assunto": d["assunto"],
                      "link": d["link"]})
    idx = pd.DataFrame(saida)
    idx.to_csv(pasta / "indice.csv", index=False)
    print(f"{ticker}: {len(idx)} documentos em {pasta} ({idx['tipo'].value_counts().to_dict() if len(idx) else {}})")
    return idx


if __name__ == "__main__":
    baixar(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 5)
