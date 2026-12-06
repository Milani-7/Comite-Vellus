"""Armazém point-in-time: tabelas Parquet no branch `data`, consultadas com DuckDB.

Regras:
  - toda linha tem `data_divulgacao` (quando a informação ficou pública) e `coletado_em` (quando o robô viu);
  - gravar nunca apaga: linhas novas entram, linhas idênticas pela chave são ignoradas
    (uma reapresentação entra como linha nova, com outra versão);
  - `ate(tabela, data)` devolve só o que já era público naquela data → sem look-ahead no backtest.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb
import pandas as pd

from vellus.config import PASTA_DADOS, PASTA_VIGIA

# tabelas que só o vigia escreve (branch `vigia`); o resto é do comitê diário (branch `data`)
TABELAS_VIGIA = {"eventos", "alertas_enviados", "alertas_pendentes", "vigia_execucoes", "carteira", "telegram"}


def _so_novas(df: pd.DataFrame, arq: Path, chave: list[str]) -> pd.DataFrame:
    """Linhas de `df` cuja chave ainda não existe no Parquet (anti-join no DuckDB; vazios contam como iguais)."""
    con = duckdb.connect()
    con.register("novo", df)
    cond = " and ".join(f'n."{c}" is not distinct from a."{c}"' for c in chave)
    return con.execute(
        f"select n.* from novo n where not exists "
        f"(select 1 from read_parquet('{arq.as_posix()}') a where {cond})"
    ).df()


class Armazem:
    def __init__(self, pasta: Path | None = None, pasta_vigia: Path | None = None) -> None:
        self.pasta = Path(pasta or PASTA_DADOS) / "tratado"
        self.pasta_vigia = Path(pasta_vigia or (Path(pasta) / "vigia" if pasta else PASTA_VIGIA)) / "tratado"
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.pasta_vigia.mkdir(parents=True, exist_ok=True)

    def caminho(self, tabela: str) -> Path:
        return (self.pasta_vigia if tabela in TABELAS_VIGIA else self.pasta) / f"{tabela}.parquet"

    def existe(self, tabela: str) -> bool:
        return self.caminho(tabela).exists()

    def gravar(self, tabela: str, df: pd.DataFrame, chave: list[str]) -> int:
        """Acrescenta linhas novas (pela `chave`). Devolve quantas entraram."""
        if df is None or not len(df):
            return 0
        if "data_divulgacao" not in df.columns:
            raise ValueError(f"{tabela}: falta a coluna data_divulgacao (regra point-in-time)")
        df = df.copy()
        df["coletado_em"] = pd.Timestamp(dt.datetime.now(dt.UTC).replace(tzinfo=None))
        df = df.drop_duplicates(subset=chave, keep="last")
        arq = self.caminho(tabela)
        if arq.exists():
            novas = _so_novas(df, arq, chave)
            if not len(novas):
                return 0
            tudo = pd.concat([pd.read_parquet(arq), novas], ignore_index=True)
        else:
            novas = tudo = df
        tmp = arq.with_suffix(".tmp")
        tudo.to_parquet(tmp, index=False)
        tmp.replace(arq)
        return len(novas)

    def substituir(self, tabela: str, df: pd.DataFrame) -> None:
        """Para fotografias que não precisam de histórico (ex.: mapa de tickers do dia)."""
        tmp = self.caminho(tabela).with_suffix(".tmp")
        df.to_parquet(tmp, index=False)
        tmp.replace(self.caminho(tabela))

    def ler(self, tabela: str) -> pd.DataFrame:
        arq = self.caminho(tabela)
        return pd.read_parquet(arq) if arq.exists() else pd.DataFrame()

    def ate(self, tabela: str, data: str | dt.date | pd.Timestamp) -> pd.DataFrame:
        """Tudo que já era público até `data` (inclusive)."""
        return self.sql(f"select * from {tabela} where data_divulgacao <= ?", [pd.Timestamp(data)])

    def sql(self, consulta: str, parametros: list | None = None) -> pd.DataFrame:
        con = duckdb.connect()
        for arq in [*self.pasta.glob("*.parquet"), *self.pasta_vigia.glob("*.parquet")]:
            con.execute(f"create view {arq.stem} as select * from read_parquet('{arq.as_posix()}')")
        return con.execute(consulta, parametros or []).df()
