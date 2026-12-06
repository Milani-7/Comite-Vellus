"""Fase 2 — indicadores. Casos conferidos à mão (números reais quando possível)."""

from __future__ import annotations

import math

import pandas as pd
import pytest

from vellus.armazenamento.armazem import Armazem
from vellus.indicadores import contabil, leituras, macro
from vellus.indicadores.calculo import participacao_economica
from vellus.indicadores.precos import Precos, valor_de_mercado
from vellus.indicadores.setores import bancos


# ------------------------------------------------------------------ bancos
def _ifdata_lucro(valores: dict[int, float], cnpj: str = "60872504000123") -> pd.DataFrame:
    linhas = []
    for per, v in valores.items():
        linhas.append({"cnpj": cnpj, "periodo": per, "relatorio": "4", "grupo": "", "valor": v,
                       "coluna": "Lucro Líquido (z) = (w) + (x) + (y)" if per >= 202503 else
                       "Lucro Líquido (j) = (g) + (h) + (i)", "cod_inst": "C1",
                       "regime_contabil": "res4966" if per >= 202503 else "cosif_antigo",
                       "coletado_em": pd.Timestamp("2026-12-06")})
    return pd.DataFrame(linhas)


def test_itau_lucro_trimestral_real():
    """IF.data do Itaú: 1T26 = 12,150492 bi (trimestre); 1S26 = 24,670306 bi (semestre) → 2T26 = 12,519814 bi."""
    ifd = _ifdata_lucro({202509: 11.77230e9, 202512: 24.08872e9, 202603: 12.150492e9, 202606: 24.670306e9})
    df = bancos.trimestralizar(bancos.campos(ifd))
    tri = df.set_index("periodo")["lucro_tri"]
    assert tri[202606] == pytest.approx(12.519814e9)
    assert tri[202603] == pytest.approx(12.150492e9)
    assert tri[202512] == pytest.approx(24.08872e9 - 11.77230e9)
    # 12 meses = 3T25 + 4T25 + 1T26 + 2T26 = 2S25 + 1S26
    assert df.set_index("periodo")["lucro_12m"][202606] == pytest.approx(24.08872e9 + 24.670306e9)


def test_trimestre_sem_o_anterior_fica_vazio():
    df = bancos.trimestralizar(bancos.campos(_ifdata_lucro({202606: 24.670306e9})))
    assert math.isnan(df["lucro_tri"].iloc[0])


def test_nome_base_ifdata():
    assert bancos.nome_base("Lucro Líquido (z) = (w) + (x) + (y)") == "Lucro Líquido"
    assert bancos.nome_base("Resultado com Perda Esperada (f)") == "Resultado com Perda Esperada"
    rwa = "Ativos Ponderados pelo Risco (RWA)"
    assert bancos.nome_base(f"{rwa} (j) = (f) + (g)") == rwa


def test_pvp_justo_gordon():
    # (0,20 − 0,04) / (0,15 − 0,04) = 0,16 / 0,11
    assert bancos.pvp_justo(0.20, 0.04, 0.15) == pytest.approx(1.454545, rel=1e-5)
    assert math.isnan(bancos.pvp_justo(0.20, 0.15, 0.10))  # Ke ≤ g não tem sentido


def test_retorno_implicito_e_ke():
    # ROE 20%, P/VP 1,0, payout 80%, g 4% → 20% × 0,8 + 4% = 20%
    assert bancos.retorno_implicito(0.20, 1.0, 0.8, 0.04) == pytest.approx(0.20)
    # (1 + 7%) × (1 + 4%) − 1 + 5% = 16,28%
    assert bancos.ke_nominal(0.07, 0.04, 0.05) == pytest.approx(0.1628)


def test_formacao_npl():
    """2 trimestres: saldo problemático 100 → 110; despesa de provisão 30; estoque 200 → 210.
    Baixas = 30 − (210 − 200) = 20. Formação = (110 − 100 + 20) / carteira anterior 1000 = 3%."""
    base = {"cnpj": "1", "grupo": "", "cod_inst": "C", "regime_contabil": "res4966",
            "coletado_em": pd.Timestamp("2026-12-06")}
    linhas = []
    for per, npl, prov, desp in ((202603, 100, -200, -15), (202606, 110, -210, -45)):  # semestre: 15 + 30
        linhas += [
            base | {"periodo": per, "relatorio": "16", "coluna": "Ativos problemáticos", "valor": npl},
            base | {"periodo": per, "relatorio": "16", "coluna": "Total Geral", "valor": 1000},
            base | {"periodo": per, "relatorio": "2", "grupo": "Operações de Crédito", "coluna": "Perda Esperada (e2)",
                    "valor": prov},
            base | {"periodo": per, "relatorio": "4", "coluna": "Resultado com Perda Esperada (f)", "valor": desp},
        ]
    ind = bancos.indicadores(pd.DataFrame(linhas))
    ult = ind.iloc[-1]
    assert ult["baixas_tri"] == pytest.approx(20)
    assert ult["formacao_npl_tri"] == pytest.approx(0.03)
    assert ult["npl"] == pytest.approx(0.11)
    assert ult["cobertura"] == pytest.approx(210 / 110)


def test_btg_vira_atacado():
    cfg = {"bancos": {"varejo_min_pf": 0.35, "varejo_min_carteira_ativo": 0.32}}
    assert bancos.subgrupo_corrigido("grande de varejo", 0.56, 0.25, cfg) == "grande de atacado"  # BTG 06/2026
    assert bancos.subgrupo_corrigido("grande de varejo", 0.62, 0.43, cfg) == "grande de varejo"   # Itaú 06/2026
    assert bancos.subgrupo_corrigido("médio/nicho", 0.10, 0.10, cfg) == "médio/nicho"


# ------------------------------------------------------------------ leituras
def test_z_robusto_a_mao():
    """Histórico 1..10: mediana 5,5; MAD = 2,5 → σ ≈ 3,7065. Valor 15 → z = 9,5 / 3,7065 = 2,563."""
    z, n = leituras.z_robusto(15, pd.Series(range(1, 11)))
    assert n == 10
    assert z == pytest.approx(9.5 / (2.5 * 1.4826))
    assert math.isnan(leituras.z_robusto(15, pd.Series(range(1, 5)))[0])  # histórico curto demais


def test_leituras_nao_misturam_regime():
    s = pd.DataFrame({"data": pd.date_range("2022-03-31", periods=14, freq="QE"),
                      "valor": [0.05] * 10 + [0.09] * 4, "regime": ["antigo"] * 10 + ["novo"] * 4})
    r = leituras.leituras_serie(s).iloc[-1]
    assert math.isnan(r["delta_ano"])  # Δ ano atravessaria a quebra
    assert r["n_hist"] == 3 and r["regime_misto"]


# ------------------------------------------------------------------ macro
def test_regimes():
    assert macro.regime_juros(0.1375, -0.0075, 0.13, 0.005) == "caindo"
    assert macro.regime_juros(0.15, 0.0, 0.13, 0.005) == "no pico"
    assert macro.regime_juros(0.15, 0.01, 0.15, 0.005) == "subindo"
    assert macro.regime_juros(0.15, 0.0, 0.149, 0.005) == "estável"
    assert macro.regime_credito(0.0046, 0.003) == "deteriorando"
    assert macro.regime_credito(-0.004, 0.003) == "melhorando"
    assert macro.regime_credito(0.001, 0.003) == "estável"


def test_focus_12m_pondera_anos():
    f = pd.DataFrame({"indicador": "Selic", "ano_referencia": [2026, 2027], "mediana": [15.0, 12.0],
                      "data_divulgacao": pd.Timestamp("2026-03-27")})
    # em março: 9/12 do fim de 2026 + 3/12 do fim de 2027 = 14,25%
    assert macro.focus_12m(f, "Selic", pd.Timestamp("2026-03-31")) == pytest.approx(0.1425)


# ------------------------------------------------------------------ CVM
def test_doze_meses_cvm():
    """9M26 = 80; ano de 2025 = 100; 9M25 = 70 → 12 meses = 80 + 100 − 70 = 110."""
    df = pd.DataFrame({"cnpj": "1", "dt_refer": pd.to_datetime(["2025-09-30", "2025-12-31", "2026-09-30"]),
                       **{f: [70.0, 100.0, 80.0] for f in contabil.FLUXOS_CVM}})
    out = contabil.doze_meses(df).set_index("dt_refer")
    assert out.loc["2026-09-30", "lucro_12m"] == pytest.approx(110)
    assert out.loc["2025-12-31", "lucro_12m"] == pytest.approx(100)


def test_versao_point_in_time():
    dem = pd.DataFrame({"cnpj": "1", "tipo": "ITR", "dt_refer": pd.Timestamp("2026-03-31"), "versao": [1, 2],
                        "data_divulgacao": pd.to_datetime(["2026-05-10", "2026-08-01"]), "valor": [10, 12]})
    assert contabil.versoes_ate(dem, pd.Timestamp("2026-06-30"))["valor"].tolist() == [10]
    assert contabil.versoes_ate(dem, pd.Timestamp("2026-12-01"))["valor"].tolist() == [12]


def test_participacao_economica_itausa():
    """FRE do Itaú (2026): Itaúsa direta 19,975%; IUPAR 26,346%, da qual a Itaúsa tem 66,532%."""
    a = pd.DataFrame({
        "cnpj": "60872504000123", "dt_refer": pd.Timestamp("2026-01-01"), "versao": 1,
        "id_acionista": ["12", "02", "10", "03"], "id_relacionado": ["", "", "02", "02"],
        "cnpj_acionista": ["61532644000115", "04676564000108", "61532644000115", "04679283000109"],
        "pct_total": [0.19975, 0.26346, 0.66532, 0.33468]})
    p = participacao_economica(a, "61532644000115", "60872504000123")
    assert p == pytest.approx(0.19975 + 0.66532 * 0.26346)  # ≈ 37,5%


# ------------------------------------------------------------------ preços
def _armazem_precos(tmp_path, precos: list[float], eventos: pd.DataFrame | None = None) -> Precos:
    arm = Armazem(tmp_path)
    datas = pd.bdate_range("2026-01-05", periods=len(precos))
    arm.gravar("cotacoes", pd.DataFrame({"ticker": "TEST4", "data": datas, "fechamento": precos, "volume": 1e6,
                                         "isin": "BRTESTACNPR1", "data_divulgacao": datas}), ["ticker", "data"])
    arm.gravar("tickers_cvm", pd.DataFrame({"ticker": ["TEST4"], "cnpj": ["1"],
                                            "data_divulgacao": [datas[0]]}), ["ticker", "cnpj"])
    arm.gravar("proventos", pd.DataFrame({"nome_pregao": ["X"], "classe": ["ON"], "tipo": ["DIVIDENDO"],
                                          "valor_por_acao": [0.0], "data_com": [datas[0]],
                                          "data_divulgacao": [datas[0]]}), ["nome_pregao"])
    if eventos is not None:
        arm.gravar("eventos_acoes", eventos, ["isin", "tipo", "data_com", "fator"])
    else:
        arm.gravar("eventos_acoes", pd.DataFrame({"isin": ["OUTRO"], "tipo": ["DESDOBRAMENTO"], "fator": [100.0],
                                                  "data_com": [datas[0]], "data_divulgacao": [datas[0]]}),
                   ["isin", "tipo", "data_com", "fator"])
    return Precos(arm, datas[-1])


def test_desdobramento_oficial_formato_percentual(tmp_path):
    """B3 publica desdobramento 1:2 como fator 100 (= +100% de ações). O preço cai de 20 para 10."""
    datas = pd.bdate_range("2026-01-05", periods=20)
    ev = pd.DataFrame({"isin": ["BRTESTACNPR1"], "tipo": ["DESDOBRAMENTO"], "fator": [100.0],
                       "data_com": [datas[9]], "data_divulgacao": [datas[0]]})
    p = _armazem_precos(tmp_path, [20.0] * 10 + [10.0] * 10, ev)
    aj = p.ajustada("TEST4", "1")
    assert aj["fech_aj"].iloc[0] == pytest.approx(10.0)
    assert aj["ret"].abs().max() < 1e-9
    assert not p.alertas


def test_desdobramento_inferido_sem_evento(tmp_path):
    """TRPL4 em 04/2019: preço cai 4× sem evento na B3 → inferido e alertado."""
    p = _armazem_precos(tmp_path, [80.0] * 10 + [20.0] * 10)
    aj = p.ajustada("TEST4", "1")
    assert aj["fech_aj"].iloc[0] == pytest.approx(20.0)
    assert any("inferido" in a for a in p.alertas)


def test_papel_iliquido_nao_vira_desdobramento(tmp_path):
    """Dobra e volta no dia seguinte (AFLT3 em 09/2019): não é desdobramento."""
    p = _armazem_precos(tmp_path, [10.0] * 10 + [20.0, 10.5] + [10.0] * 8)
    p.ajustada("TEST4", "1")
    assert not any("inferido" in a for a in p.alertas)


def test_valor_de_mercado_classes_e_unit():
    assert valor_de_mercado(100, 200, 10.0, 12.0) == pytest.approx(100 * 10 + 200 * 12)
    # só a unit negocia (BRBI11: 1 unit = 3 ações, R$ 10,23) → R$ 3,41 por ação
    assert valor_de_mercado(200.0, 100.0, None, None, 10.23, 3.0) == pytest.approx(300 * 3.41)
