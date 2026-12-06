"""Fase 3 — motor de pontuação."""

from __future__ import annotations

import pandas as pd
import pytest

from vellus.armazenamento.armazem import Armazem
from vellus.config import carregar
from vellus.pontuacao import motor


def _cfg(fatores: dict | None = None) -> dict:
    cfg = dict(carregar())
    pc = dict(cfg["pontuacao"])
    if fatores is not None:
        pc["fatores"] = fatores
    cfg["pontuacao"] = pc
    return cfg


def _lei(valores: list[float], z: list[float] | None = None, indicador: str = "pvp") -> pd.DataFrame:
    n = len(valores)
    return pd.DataFrame({"cnpj": [str(i) for i in range(n)], "indicador": indicador, "nivel": valores,
                         "delta_ano": [0.0] * n, "z_hist": z or [float("nan")] * n, "regime_misto": False})


def test_nota_entre_pares_respeita_o_sentido():
    """P/VP: menor é melhor. Com 4 pares (1, 2, 3, 4), o mais barato tira (4 − 0,5)/4 = 87,5."""
    cfg = _cfg({"bancos": {"valor": [["pvp", "nivel", -1, 1.0]]}})
    lei = _lei([1.0, 2.0, 3.0, 4.0])
    f = motor.notas_fatores(lei, pd.Series("bancos", index=lei["cnpj"]), cfg).set_index("cnpj")
    assert f.loc["0", "nota"] == pytest.approx(87.5)
    assert f.loc["3", "nota"] == pytest.approx(12.5)


def test_mistura_pares_e_historico():
    """60% pares + 40% histórico. z = −1 no P/VP (barato vs o próprio passado) → Φ(+1) = 84,13."""
    cfg = _cfg({"bancos": {"valor": [["pvp", "nivel", -1, 1.0]]}})
    lei = _lei([1.0, 2.0, 3.0, 4.0], z=[-1.0, 0.0, 0.0, 0.0])
    f = motor.notas_fatores(lei, pd.Series("bancos", index=lei["cnpj"]), cfg).set_index("cnpj")
    assert f.loc["0", "nota"] == pytest.approx(0.6 * 87.5 + 0.4 * 84.134, abs=0.01)


def test_poucos_pares_usa_so_historico():
    cfg = _cfg({"bancos": {"valor": [["pvp", "nivel", -1, 1.0]]}})
    lei = _lei([1.0, 2.0], z=[0.0, 2.0])
    f = motor.notas_fatores(lei, pd.Series("bancos", index=lei["cnpj"]), cfg).set_index("cnpj")
    assert f.loc["0", "nota"] == pytest.approx(50.0)
    assert pd.isna(f.loc["0", "nota_pares"])


def test_z_e_cortado():
    cfg = _cfg({"bancos": {"valor": [["pvp", "nivel", -1, 1.0]]}})
    lei = _lei([1.0, 2.0], z=[-40.0, 40.0])
    f = motor.notas_fatores(lei, pd.Series("bancos", index=lei["cnpj"]), cfg).set_index("cnpj")
    assert f.loc["0", "nota"] == pytest.approx(99.865, abs=0.01)  # Φ(3)


def test_pesos_por_regime():
    """Crédito deteriorando: qualidade dos bancos +0,10 e momento −0,05, renormalizado."""
    cfg = _cfg()
    base = cfg["pontuacao"]["pesos_por_setor"]["bancos"]
    p = motor.pesos_pilares("bancos", {"regime_juros": "estável", "regime_credito": "deteriorando"}, cfg)
    tot = sum(base.values()) + 0.10 - 0.05
    assert p["qualidade"] == pytest.approx((base["qualidade"] + 0.10) / tot)
    assert sum(p.values()) == pytest.approx(1.0)


def _notas(linhas: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([{"excluido": False, "setor": "bancos", **r} for r in linhas])


def test_armadilha_nunca_no_topo(tmp_path):
    cfg = _cfg()
    n = _notas([{"ticker": "A", "nota": 90, "quadrante": "ARMADILHA DE VALOR"},
                {"ticker": "B", "nota": 50, "quadrante": "OPORTUNIDADE"},
                {"ticker": "C", "nota": 70, "quadrante": "QUALIDADE"},
                {"ticker": "D", "nota": 99, "quadrante": "OPORTUNIDADE", "excluido": True}])
    r = motor._ranking(n, pd.Timestamp("2026-12-07"), Armazem(tmp_path), cfg).set_index("ticker")
    assert r.loc["B", "rank_geral"] == 1 and r.loc["C", "rank_geral"] == 2 and r.loc["A", "rank_geral"] == 3
    assert pd.isna(r.loc["D", "rank_geral"])


def test_histerese(tmp_path):
    """Entra no top só depois de 3 rodadas seguidas; sai só depois de 3 seguidas fora."""
    cfg = _cfg()
    cfg["pontuacao"] = {**cfg["pontuacao"], "histerese": {"entrar": 3, "sair": 3, "top_n": 1}}
    arm = Armazem(tmp_path)
    hist = []
    # A no top há tempo; B subiu para 1º no bruto nas 2 últimas rodadas
    for i, (a_bruto, b_bruto) in enumerate([(True, False), (False, True), (False, True)]):
        d = pd.Timestamp("2026-12-01") + pd.Timedelta(days=i)
        hist += [{"data_calculo": d, "ticker": "A", "top_bruto": a_bruto, "no_top": True, "nota": 60},
                 {"data_calculo": d, "ticker": "B", "top_bruto": b_bruto, "no_top": False, "nota": 70}]
    arm.substituir("notas", pd.DataFrame(hist))
    n = _notas([{"ticker": "A", "nota": 60, "quadrante": "OPORTUNIDADE"},
                {"ticker": "B", "nota": 70, "quadrante": "OPORTUNIDADE"}])
    r = motor._ranking(n, pd.Timestamp("2026-12-04"), arm, cfg).set_index("ticker")
    assert bool(r.loc["B", "no_top"])          # 3ª rodada seguida no topo bruto → entra
    assert not bool(r.loc["A", "no_top"])      # 3ª rodada seguida fora → sai


def test_histerese_ainda_nao_sai(tmp_path):
    cfg = _cfg()
    cfg["pontuacao"] = {**cfg["pontuacao"], "histerese": {"entrar": 3, "sair": 3, "top_n": 1}}
    arm = Armazem(tmp_path)
    d = pd.Timestamp("2026-12-01")
    arm.substituir("notas", pd.DataFrame([{"data_calculo": d, "ticker": "A", "top_bruto": True, "no_top": True,
                                           "nota": 60}]))
    n = _notas([{"ticker": "A", "nota": 60, "quadrante": "OPORTUNIDADE"},
                {"ticker": "B", "nota": 70, "quadrante": "OPORTUNIDADE"}])
    r = motor._ranking(n, pd.Timestamp("2026-12-02"), arm, cfg).set_index("ticker")
    assert bool(r.loc["A", "no_top"]) and not bool(r.loc["B", "no_top"])


def test_explicacao_legivel():
    f = pd.Series({"indicador": "pvp", "leitura": "nivel", "valor": 0.85, "nota_pares": 54.0, "z_hist": 0.6})
    assert motor.explicar(f) == "P/VP 0,85x (vs pares 54/100; histórico z +0,6)"
