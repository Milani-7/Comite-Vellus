"""Testes da Fase 1 (dados). Os que acessam a internet só rodam com `pytest --rede`."""

from __future__ import annotations

import datetime as dt
import io
import zipfile

import pandas as pd
import pytest

from vellus.armazenamento.armazem import Armazem
from vellus.fontes import b3, bcb
from vellus.universo import descoberta


def _linha_cotahist(ticker: str, data: str, fech_centavos: int, volume_centavos: int) -> str:
    """Monta um registro tipo 01 no layout oficial (245 posições)."""
    li = [" "] * 245

    def put(ini: int, fim: int, valor: str, zeros: bool = False) -> None:
        tam = fim - ini + 1
        v = valor.rjust(tam, "0") if zeros else valor.ljust(tam)
        li[ini - 1:fim] = list(v[:tam])

    put(1, 2, "01")
    put(3, 10, data)
    put(11, 12, "02")
    put(13, 24, ticker)
    put(25, 27, "010")
    put(28, 39, "ITAUUNIBANCO")
    put(40, 49, "PN  N1")
    for ini, fim in ((57, 69), (70, 82), (83, 95), (96, 108), (109, 121)):
        put(ini, fim, str(fech_centavos), zeros=True)
    put(148, 152, "12345", zeros=True)
    put(153, 170, "1000", zeros=True)
    put(171, 188, str(volume_centavos), zeros=True)
    put(211, 217, "1", zeros=True)
    put(231, 242, "BRITUBACNPR1")
    return "".join(li)


def _zip(texto: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("COTAHIST_D04122026.TXT", texto)
    return buf.getvalue()


def test_cotahist_layout_oficial():
    # Caso real conferido: ITUB4 fechou a R$ 40,81 em 04/12/2026 (COTAHIST e Yahoo concordam)
    texto = "\n".join(["00COTAHIST.2026BOVESPA 20261204", _linha_cotahist("ITUB4", "20261204", 4081, 123456789),
                       "99COTAHIST.2026BOVESPA 20261204"])
    df = b3.ler_cotahist(_zip(texto))
    assert len(df) == 1
    r = df.iloc[0]
    assert r["ticker"] == "ITUB4" and r["fechamento"] == pytest.approx(40.81)
    assert r["volume"] == pytest.approx(1234567.89) and r["data"] == pd.Timestamp("2026-12-04")
    assert r["data_divulgacao"] == r["data"]


def test_armazem_point_in_time_e_reapresentacao(tmp_path):
    arm = Armazem(tmp_path)
    v1 = pd.DataFrame({"cnpj": ["1"], "dt_refer": [pd.Timestamp("2025-12-31")], "versao": [1], "lucro": [100.0],
                       "data_divulgacao": [pd.Timestamp("2026-03-01")]})
    v2 = v1.assign(versao=2, lucro=80.0, data_divulgacao=pd.Timestamp("2026-05-10"))
    assert arm.gravar("t", v1, ["cnpj", "dt_refer", "versao"]) == 1
    assert arm.gravar("t", v1, ["cnpj", "dt_refer", "versao"]) == 0  # idempotente
    assert arm.gravar("t", v2, ["cnpj", "dt_refer", "versao"]) == 1  # reapresentação entra como linha nova
    em_abril = arm.ate("t", "2026-04-01")
    assert list(em_abril["lucro"]) == [100.0]  # em abril ninguém conhecia a versão 2
    assert len(arm.ate("t", "2026-06-01")) == 2


def test_armazem_exige_data_divulgacao(tmp_path):
    with pytest.raises(ValueError, match="point-in-time"):
        Armazem(tmp_path).gravar("t", pd.DataFrame({"a": [1]}), ["a"])


def test_armazem_chave_com_vazios(tmp_path):
    arm = Armazem(tmp_path)
    df = pd.DataFrame({"a": ["x", None], "b": [1.0, float("nan")], "data_divulgacao": pd.Timestamp("2026-01-01")})
    assert arm.gravar("t", df, ["a", "b"]) == 2
    assert arm.gravar("t", df, ["a", "b"]) == 0


def test_trimestres():
    assert bcb.trimestres(3, dt.date(2026, 2, 10)) == [202512, 202509, 202506]
    assert bcb.trimestres(2, dt.date(2026, 7, 1)) == [202606, 202603]


def test_liquidez_e_classe_mais_liquida():
    datas = pd.bdate_range("2026-09-01", periods=70)
    cot = pd.concat([pd.DataFrame({"ticker": t, "data": datas, "volume": v})
                     for t, v in (("TAEE11", 9e7), ("TAEE4", 1e6), ("TAEE3", 5e5))])
    liq = descoberta.liquidez(cot)
    df = pd.DataFrame({"cnpj": ["07859971000130"], "codigos": [["TAEE3", "TAEE4", "TAEE11", "TAEE-DEB1"]]})
    fca = pd.DataFrame({"cnpj": [], "ticker": []})
    cfg = {"universo": {"dias_sem_negocio_deslistada": 10_000}}
    out = descoberta.escolher_classes(df, liq, fca, cfg)
    assert out["ticker"].iloc[0] == "TAEE11"
    assert out["outras_classes"].iloc[0] == ["TAEE4", "TAEE3"]
    assert out["vol_21d"].iloc[0] == pytest.approx(9e7)


def test_subgrupo_banco():
    cfg = {"universo": {"bancos_grande_ativo_min": 5e11}}
    base = {"setor": "bancos", "controle": "PRIVADO"}
    assert descoberta.subgrupo_banco(pd.Series(base), 2.8e12, cfg) == "grande de varejo"
    assert descoberta.subgrupo_banco(pd.Series(base), 4e10, cfg) == "médio/nicho"
    assert descoberta.subgrupo_banco(pd.Series(base | {"controle": "ESTATAL"}), 2e12, cfg) == "público/estadual"
    assert descoberta.subgrupo_banco(pd.Series(base | {"setor": "holding_banco"}), None, cfg) == "holding de banco"


def test_regex_ativo_de_contrato():
    import re
    casa = ["Ativo de contrato de concessão", "Ativo Contratual da Concessão", "Ativos de Contrato",
            "Ativo da Concessão", "Ativo de Concessão"]
    nao = ["Ativo financeiro de concessão", "Contrato de Concessão", "Ativo Financeiro da Concessão"]
    for d in casa:
        assert re.search(descoberta.RE_ATIVO_CONTRATO, d.lower()) and "financeir" not in d.lower(), d
    for d in nao:
        assert not (re.search(descoberta.RE_ATIVO_CONTRATO, d.lower()) and "financeir" not in d.lower()), d


@pytest.mark.rede
def test_fontes_principais_respondem():
    from vellus.fontes import cvm
    assert len(cvm.cadastro()) > 1000
    assert len(bcb.valores(202606, 1, "5", ["C0080099"])) > 10
