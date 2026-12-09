"""Fases 4–6: eventos, alertas, carteira cifrada, gatilhos, política e backtest."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from vellus.armazenamento.armazem import Armazem
from vellus.backtest import _metricas
from vellus.carteira import cofre, gatilhos, monitor
from vellus.carteira import posicoes as ps
from vellus.config import carregar
from vellus.eventos import alertas, classificador, coleta


@pytest.fixture(autouse=True)
def _chave(monkeypatch):
    monkeypatch.setenv("CARTEIRA_CHAVE", "chave-de-teste")
    monkeypatch.delenv("TELEGRAM_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)


# ------------------------------------------------------------------ fase 4
def test_classifica_fato_relevante_de_controle():
    c = classificador.classificar("Acordo ou Contrato de Transferência do Controle Acionário", "", "Fato Relevante")
    assert c.categoria == "governança/controle" and c.materialidade == 5 and c.horizonte == "estrutural"


def test_assembleia_e_rotina():
    c = classificador.classificar("AGO/E Edital de Convocação aprovação das contas", "", "Assembleia")
    assert c.rotina and c.materialidade == 1 and c.direcao == 0


def test_noticia_nunca_passa_de_3():
    c = classificador.classificar("Banco sofre intervenção do Banco Central e entra em liquidação extrajudicial")
    assert c.materialidade == 3 and c.direcao == -1


def test_recompra_nao_e_mna():
    c = classificador.classificar("Aquisição de Ações de Emissão da Própria Companhia", "", "Fato Relevante")
    assert c.categoria == "dividendos/JCP"


def test_id_cvm_igual_no_rad_e_no_ipe():
    rad = "https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?Tela=ext&numSequencia=1&numVersao=2&numProtocolo=99"
    ipe = "https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?Tela=ext&numProtocolo=99&numSequencia=1&numVersao=2"
    assert coleta.id_cvm(rad) == coleta.id_cvm(ipe) == "cvm:99-2"


def test_mesma_noticia_em_varios_veiculos():
    a = coleta._tokens("Moody's rebaixa nota individual do Banco do Brasil (BBAS3) e prevê 12 meses de pressão")
    b = coleta._tokens("Moody’s rebaixa nota individual do Banco do Brasil")
    assert coleta._parecida(a, b, 0.6)
    assert not coleta._parecida(coleta._tokens("Itaú anuncia dividendos"), coleta._tokens("Itaú anuncia recompra"),
                                0.6)


def _ev(**kw):
    base = {"id": "cvm:1-1", "ticker": "AAAA4", "materialidade": 3, "direcao": -1, "categoria": "jurídico",
            "horizonte": "estrutural", "resumo": "Fato Relevante: multa", "link": "x", "fonte": "CVM RAD",
            "rotina": False}
    return pd.DataFrame([{**base, **kw}])


def test_regras_de_alerta():
    cfg = carregar()
    assert len(alertas.de_eventos(_ev(), {"AAAA4": "tese"}, {}, set(), cfg)) == 1           # carteira, mat 3
    assert not alertas.de_eventos(_ev(), {}, {"AAAA4": 1}, set(), cfg)                       # fora, mat 3
    assert len(alertas.de_eventos(_ev(materialidade=4), {}, {"AAAA4": 1}, set(), cfg)) == 1   # top N, mat 4
    assert not alertas.de_eventos(_ev(materialidade=5), {}, {}, set(), cfg)                  # fora do top
    assert len(alertas.de_eventos(_ev(materialidade=4), {}, {}, {"AAAA4"}, cfg)) == 1        # watchlist


def test_silencio_e_nao_repete(tmp_path):
    cfg = carregar()
    arm = Armazem(tmp_path)
    a = alertas.Alerta("🟡", "AAAA4", "x", "y", "", "cvm:1")
    noite = pd.Timestamp("2026-12-07 23:30")
    r = alertas.despachar(arm, [a], noite, cfg, enviar=False)
    assert r == {"enviados": 0, "pendentes": 1}                 # 🟡 de madrugada espera
    r = alertas.despachar(arm, [], pd.Timestamp("2026-12-08 07:05"), cfg, enviar=False)
    assert r == {"enviados": 1, "pendentes": 0}                 # sai às 7h
    r = alertas.despachar(arm, [a], pd.Timestamp("2026-12-08 09:00"), cfg, enviar=False)
    assert r["enviados"] == 0                                   # nunca duas vezes
    vermelho = alertas.Alerta("🔴", "AAAA4", "x", "y", "", "cvm:2")
    assert alertas.despachar(arm, [vermelho], noite, cfg, enviar=False)["enviados"] == 1
    # o registro não revela o ticker
    assert "AAAA4" not in arm.ler("alertas_enviados").to_string()


# ------------------------------------------------------------------ fase 5
def test_cofre_cifra_e_abre(tmp_path):
    arm = Armazem(tmp_path)
    c = ps.Carteira(transacoes=[{"data": "2026-01-02", "tipo": "compra", "ticker": "ITUB4", "quantidade": 10,
                                 "preco": 30.0, "custos": 0}])
    ps.salvar(arm, c)
    bruto = (tmp_path / "vigia" / "tratado" / "carteira.parquet").read_bytes()
    assert b"ITUB4" not in bruto
    assert ps.carregar(arm).transacoes == c.transacoes


def test_cofre_chave_errada(tmp_path, monkeypatch):
    arm = Armazem(tmp_path)
    ps.salvar(arm, ps.Carteira(watchlist=["X"]))
    monkeypatch.setenv("CARTEIRA_CHAVE", "outra")
    with pytest.raises(cofre.SemChave):
        ps.carregar(arm)


def test_preco_medio_e_venda():
    c = ps.Carteira(transacoes=[
        {"data": "2026-01-02", "tipo": "compra", "ticker": "A", "quantidade": 100, "preco": 10.0, "custos": 10},
        {"data": "2026-02-02", "tipo": "compra", "ticker": "A", "quantidade": 100, "preco": 20.0, "custos": 0},
        {"data": "2026-03-02", "tipo": "venda", "ticker": "A", "quantidade": 50, "preco": 30.0, "custos": 0}])
    p = ps.posicoes(c).set_index("ticker").loc["A"]
    assert p["quantidade"] == 150
    assert p["preco_medio"] == pytest.approx(15.05)           # (1000 + 10 + 2000) / 200
    assert p["lucro_realizado"] == pytest.approx(50 * (30 - 15.05))
    assert ps.vendas_no_mes(c, pd.Timestamp("2026-03-20")) == 1500


def test_gatilhos_em_portugues():
    g = gatilhos.interpretar("ROE recorrente < 15% por 2 trimestres")
    assert (g.indicador, g.op, g.limite, g.periodos) == ("roe_12m", "<", 0.15, 2)
    assert gatilhos.interpretar("spread DY − NTN-B < 1 p.p.").indicador == "spread_dy_ntnb"
    assert gatilhos.interpretar("P/VP acima de 2,5x").limite == 2.5
    assert gatilhos.interpretar("corte de dividendo").tipo == "corte_dividendo"
    with pytest.raises(gatilhos.GatilhoInvalido):
        gatilhos.interpretar("lua cheia > 3")


def test_gatilho_por_dois_trimestres():
    emp = pd.DataFrame({"cnpj": ["1"], "roe_12m": [0.14]})
    g = gatilhos.interpretar("roe < 15% por 2 trimestres")
    ctx = {"empresas": emp, "eventos": pd.DataFrame(), "notas": pd.DataFrame()}
    lei = pd.DataFrame({"cnpj": ["1"], "indicador": ["roe_12m"], "nivel": [0.14], "delta_tri": [-0.03]})
    assert not gatilhos.avaliar(g, "A", "1", {**ctx, "leituras": lei})["atingido"]   # antes 17%: ainda não
    lei["delta_tri"] = -0.002
    assert gatilhos.avaliar(g, "A", "1", {**ctx, "leituras": lei})["atingido"]       # antes 14,2%: atingido


def test_politica():
    cfg = carregar()
    pos = pd.DataFrame({"ticker": ["A", "B"], "setor": ["bancos", "bancos"], "peso": [0.7, 0.3]})
    msgs = " | ".join(monitor.politica(pos, cfg))
    assert "A pesa 70%" in msgs and "setor bancos pesa 100%" in msgs and "desvio" in msgs


# ------------------------------------------------------------------ fase 6
def test_metricas_do_backtest():
    r = pd.Series([0.01] * 12, index=pd.date_range("2020-01-31", periods=12, freq="ME"))
    m = _metricas(r, pd.Series(0.0, index=r.index))
    assert m["retorno_anual"] == pytest.approx(1.01 ** 12 - 1)
    assert m["max_drawdown"] == 0 and m["volatilidade"] == pytest.approx(0) and np.isnan(m["sharpe_vs_cdi"])


def test_telegram_tenta_de_novo_quando_a_rede_cai(monkeypatch):
    import requests

    from vellus.saidas import telegram

    chamadas = []

    def post(*a, **kw):
        chamadas.append(1)
        if len(chamadas) < 3:
            raise requests.ConnectionError("Network is unreachable")
        r = requests.Response()
        r.status_code = 200
        return r

    monkeypatch.setenv("TELEGRAM_TOKEN", "x")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    monkeypatch.setattr(telegram.requests, "post", post)
    assert telegram._chamar("sendMessage", esperas=(0, 0, 0), data={}).status_code == 200
    assert len(chamadas) == 3
    chamadas.clear()
    monkeypatch.setattr(telegram.requests, "post", lambda *a, **k: (_ for _ in ()).throw(requests.Timeout()))
    try:
        telegram._chamar("sendMessage", esperas=(0,), data={})
        raise AssertionError("devia propagar na última tentativa")
    except requests.Timeout:
        pass
