"""Recalcula planilhas com o LibreOffice (headless) para conferir fórmulas e medir sensibilidades."""

from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

import openpyxl


def recalcular(caminho: Path) -> openpyxl.Workbook:
    """Abre no LibreOffice, recalcula e devolve os valores (data_only)."""
    out = Path(tempfile.mkdtemp())
    subprocess.run(["soffice", "--headless", "--calc", "--convert-to", "xlsx", "--outdir", str(out), str(caminho)],
                   check=True, capture_output=True, timeout=180)
    return openpyxl.load_workbook(out / Path(caminho).name, data_only=True)


def erros(wb: openpyxl.Workbook) -> list[str]:
    achados = []
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                if isinstance(v, str) and (v.startswith("#") or v.startswith("Err:") or v in ("Error", "ERRO")):
                    achados.append(f"{ws.title}!{c.coordinate}={v}")
    return achados


def somar(valor: object, delta: float) -> object:
    if isinstance(valor, (int, float)):
        return valor + delta
    if isinstance(valor, str) and valor.startswith("="):
        return f"=({valor[1:]})+({delta})"
    return valor


def perturbar(caminho: Path, celulas: list[tuple[str, str]], delta: float,
              medir: Callable[[openpyxl.Workbook], float]) -> float:
    """Soma `delta` às células (aba, ref), recalcula e devolve a medida."""
    wb = openpyxl.load_workbook(caminho)
    for aba, ref in celulas:
        wb[aba][ref].value = somar(wb[aba][ref].value, delta)
    tmp = Path(tempfile.mkdtemp()) / Path(caminho).name
    wb.save(tmp)
    return medir(recalcular(tmp))


def definir(caminho: Path, aba: str, ref: str, valor: object, medir: Callable[[openpyxl.Workbook], float]) -> float:
    wb = openpyxl.load_workbook(caminho)
    wb[aba][ref].value = valor
    tmp = Path(tempfile.mkdtemp()) / Path(caminho).name
    wb.save(tmp)
    return medir(recalcular(tmp))
