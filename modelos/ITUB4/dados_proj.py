# ruff: noqa: E501
"""Séries para a projeção do ITUB4: macro (BCB/SGS, Tesouro) e trimestrais do RI (aba NIM).

Uso: from dados_proj import carregar; d = carregar(ri_antiga, ri_nova, pasta_macro)
A pasta macro é preenchida por baixar_macro() (APIs públicas e gratuitas do BCB e do Tesouro).
"""
from __future__ import annotations

import json
from pathlib import Path

import openpyxl
import requests

SGS = {"selic": (432, "01/01/2017"), "cdi_mes": (4391, "01/01/2007"), "ipca_mes": (433, "01/01/2007"),
       "pib_nom12m": (4382, "01/01/2007"), "pib_real": (7326, "01/01/2000"), "desemprego": (24369, "01/01/2012"),
       "credito_sfn": (20539, "01/01/2007")}
TESOURO = ("https://www.tesourotransparente.gov.br/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/resource/"
           "796d2059-14e9-44e3-80c9-2d9e30b405c1/download/PrecoTaxaTesouroDireto.csv")


def baixar_macro(pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    for k, (c, ini) in SGS.items():
        url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{c}/dados?formato=json&dataInicial={ini}"
        (pasta / f"{k}.json").write_text(json.dumps(requests.get(url, timeout=60).json()))
    (pasta / "tesouro.csv").write_bytes(requests.get(TESOURO, timeout=120).content)


def _sgs(pasta: Path, k: str) -> list[tuple[int, int, float]]:
    out = []
    for x in json.loads((pasta / f"{k}.json").read_text()):
        d, m, a = x["data"].split("/")
        out.append((int(a), int(m), float(x["valor"])))
    return out


def macro_anual(pasta: Path) -> dict[str, dict[int, float]]:
    cdi: dict[int, float] = {}
    for a, _m, v in _sgs(pasta, "cdi_mes"):
        cdi[a] = cdi.get(a, 1.0) * (1 + v / 100)
    ipca: dict[int, float] = {}
    for a, _m, v in _sgs(pasta, "ipca_mes"):
        ipca[a] = ipca.get(a, 1.0) * (1 + v / 100)
    pib_nom = {a: v for a, m, v in _sgs(pasta, "pib_nom12m") if m == 12}
    cred = {a: v for a, m, v in _sgs(pasta, "credito_sfn") if m == 12}
    des: dict[int, list[float]] = {}
    for a, _m, v in _sgs(pasta, "desemprego"):
        des.setdefault(a, []).append(v)
    selic_fim = {}
    for a, _m, v in _sgs(pasta, "selic"):
        selic_fim[a] = v / 100
    return {"cdi": {a: v - 1 for a, v in cdi.items()}, "ipca": {a: v - 1 for a, v in ipca.items()},
            "pib_nom": pib_nom, "pib_real": {a: v / 100 for a, _m, v in _sgs(pasta, "pib_real")},
            "credito": cred, "desemprego": {a: sum(v) / len(v) / 100 for a, v in des.items()},
            "selic_fim": selic_fim}


def macro_trimestral(pasta: Path) -> dict[str, dict[str, float]]:
    """CDI anualizado do trimestre e desemprego médio do trimestre, chave '1T24'."""
    cdi: dict[str, float] = {}
    for a, m, v in _sgs(pasta, "cdi_mes"):
        t = f"{(m - 1) // 3 + 1}T{a % 100:02d}"
        cdi[t] = cdi.get(t, 1.0) * (1 + v / 100)
    des: dict[str, list[float]] = {}
    for a, m, v in _sgs(pasta, "desemprego"):
        des.setdefault(f"{(m - 1) // 3 + 1}T{a % 100:02d}", []).append(v / 100)
    return {"cdi": {t: v ** 4 - 1 for t, v in cdi.items()}, "desemprego": {t: sum(v) / len(v) for t, v in des.items()}}


def ntnb(pasta: Path, venc: str = "15/05/2035") -> tuple[float, str]:
    ult = None
    for ln in (pasta / "tesouro.csv").read_text(encoding="latin-1").splitlines():
        p = ln.split(";")
        if len(p) > 4 and p[0] == "Tesouro IPCA+" and p[1] == venc:
            d = p[2].split("/")
            chave = (d[2], d[1], d[0])
            if ult is None or chave > ult[0]:
                ult = (chave, float(p[3].replace(",", ".")) / 100, p[2])
    assert ult, "NTN-B não encontrada"
    return ult[1], ult[2]


def nim_trimestral(antiga: Path, nova: Path) -> dict[str, dict[str, float]]:
    """Aba NIM do RI: saldo, margem e taxa de 'Sensíveis à Spreads' e 'Capital de Giro Próprio', e custo do crédito.

    Usa a planilha nova (Res. 4.966) de 1T24 em diante e a antiga antes."""
    out: dict[str, dict[str, float]] = {}
    for arq in (antiga, nova):
        ws = openpyxl.load_workbook(arq, read_only=True, data_only=True)["NIM"]
        linhas = [list(r) for r in ws.iter_rows(max_row=20, values_only=True)]
        cab = next(r for r in linhas if any(isinstance(x, str) and x.strip()[:1] in "1234" and "T" in x for x in r if x))
        tris = [str(x).strip() for x in cab if isinstance(x, str) and "T" in x]

        def achar(prefixo: str, linhas: list = linhas) -> list:
            return next(r for r in linhas if r[0] is None and any(isinstance(x, str) and x.strip().startswith(prefixo) for x in r)
                        or (isinstance(r[0], str) and r[0].strip().startswith(prefixo)))

        def nums(r: list) -> list[float]:
            return [float(x) for x in r if isinstance(x, (int, float))]

        sens, cgp, cc = nums(achar("Sensíveis")), nums(achar("Capital de Giro")), nums(achar("Custo do Cr"))
        for i, t in enumerate(tris):
            if arq == antiga and t[-2:] >= "24":
                continue
            out[t] = {"saldo_sens": sens[3 * i], "marg_sens": sens[3 * i + 1], "tx_sens": sens[3 * i + 2],
                      "saldo_cgp": cgp[3 * i], "marg_cgp": cgp[3 * i + 1], "tx_cgp": cgp[3 * i + 2], "cc": cc[i]}
    return dict(sorted(out.items(), key=lambda kv: (kv[0][-2:], kv[0][0])))


def carregar(antiga: Path, nova: Path, pasta: Path) -> dict:
    if not (pasta / "cdi_mes.json").exists():
        baixar_macro(pasta)
    return {"anual": macro_anual(pasta), "tri": macro_trimestral(pasta), "nim": nim_trimestral(antiga, nova),
            "ntnb": ntnb(pasta)}
