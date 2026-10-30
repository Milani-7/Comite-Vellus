"""
TESTES do robô com arquivos no formato oficial da CVM e do Banco Central.
    python testes.py
"""

import datetime as dt
import io
import zipfile
from pathlib import Path
from unittest import mock

import pandas as pd

import analise
import carteira
import fontes_bcb
import fontes_cvm

CNPJ = "12.345.678/0001-90"
CAB = "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;GRUPO_DFP;MOEDA;ESCALA_MOEDA;ORDEM_EXERC;DT_INI_EXERC;DT_FIM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA;ST_CONTA_FIXA"
CAB_BP = "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;GRUPO_DFP;MOEDA;ESCALA_MOEDA;ORDEM_EXERC;DT_FIM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA;ST_CONTA_FIXA"


def _linha(dt_ref, ini, fim, conta, desc, valor, versao=1, ordem="ÚLTIMO"):
    return f"{CNPJ};{dt_ref};{versao};EMPRESA TESTE;999;DF Consolidado;REAL;MIL;{ordem};{ini};{fim};{conta};{desc};{valor};S"


def _linha_bp(dt_ref, conta, desc, valor, ordem="ÚLTIMO"):
    return f"{CNPJ};{dt_ref};1;EMPRESA TESTE;999;DF Consolidado;REAL;MIL;{ordem};{dt_ref};{conta};{desc};{valor};S"


def _zip(caminho, arquivos):
    with zipfile.ZipFile(caminho, "w") as z:
        for nome, texto in arquivos.items():
            z.writestr(nome, texto.encode("latin-1"))


def teste_cvm(tmp):
    """Trimestres derivados de valores acumulados (ITR) + anual (DFP); reapresentação; escala MIL."""
    dre_itr = [CAB]
    # Receita acumulada 2025: T1=100, S1=250, 9M=420  ->  T2=150, T3=170 ; anual (DFP)=600 -> T4=180
    for ref, ini3, ytd in (("2025-03-31", "2025-01-01", 100), ("2025-06-30", "2025-04-01", 250), ("2025-09-30", "2025-07-01", 420)):
        dre_itr.append(_linha(ref, "2025-01-01", ref, "3.01", "Receita de Venda de Bens e/ou Serviços", ytd))
        dre_itr.append(_linha(ref, ini3, ref, "3.01", "Receita de Venda de Bens e/ou Serviços", 999))  # linha de 3 meses: ignorada
        dre_itr.append(_linha(ref, "2025-01-01", ref, "3.11", "Lucro/Prejuízo Consolidado do Período", ytd / 10))
        dre_itr.append(_linha(ref, "2024-01-01", ref.replace("2025", "2024"), "3.01", "Receita", 1, ordem="PENÚLTIMO"))
    # Reapresentação do T1 (versão 2) com receita 110
    dre_itr.append(_linha("2025-03-31", "2025-01-01", "2025-03-31", "3.01", "Receita de Venda de Bens e/ou Serviços", 110, versao=2))
    dre_itr.append(_linha("2025-03-31", "2025-01-01", "2025-03-31", "3.11", "Lucro/Prejuízo Consolidado do Período", 10, versao=2))
    bpp = [CAB_BP, _linha_bp("2025-09-30", "2.03", "Patrimônio Líquido Consolidado", 5000),
           _linha_bp("2025-09-30", "2.01.04", "Empréstimos e Financiamentos", 300)]
    _zip(tmp / "itr_cia_aberta_2025.zip", {"itr_cia_aberta_DRE_con_2025.csv": "\n".join(dre_itr),
                                          "itr_cia_aberta_BPP_con_2025.csv": "\n".join(bpp)})
    dre_dfp = [CAB, _linha("2025-12-31", "2025-01-01", "2025-12-31", "3.01", "Receita de Venda de Bens e/ou Serviços", 600),
               _linha("2025-12-31", "2025-01-01", "2025-12-31", "3.11", "Lucro/Prejuízo Consolidado do Período", 60)]
    _zip(tmp / "dfp_cia_aberta_2025.zip", {"dfp_cia_aberta_DRE_con_2025.csv": "\n".join(dre_dfp)})

    cnpjs = {fontes_cvm.so_digitos(CNPJ)}
    linhas = pd.concat([fontes_cvm._filtrar_doc(tmp / "itr_cia_aberta_2025.zip", "ITR", 2025, d, cnpjs) for d in fontes_cvm.DOCS]
                       + [fontes_cvm._filtrar_doc(tmp / "dfp_cia_aberta_2025.zip", "DFP", 2025, d, cnpjs) for d in fontes_cvm.DOCS])
    tab = fontes_cvm.series_trimestrais(linhas).set_index("data")
    rec = tab["receita_q"].to_dict()
    esperado = {pd.Timestamp("2025-03-31"): 110e3, pd.Timestamp("2025-06-30"): 140e3,
                pd.Timestamp("2025-09-30"): 170e3, pd.Timestamp("2025-12-31"): 180e3}
    for d, v in esperado.items():
        assert abs(rec[d] - v) < 1e-6, (d, rec[d], v)
    assert tab.loc["2025-09-30", "pl"] == 5_000_000 and tab.loc["2025-09-30", "divida_cp"] == 300_000
    assert abs(tab.loc["2025-12-31", "lucro_q"] - 18e3) < 1e-6
    print("OK  CVM: trimestres, reapresentação, DFP para o 4º tri, escala MIL e balanço")


def teste_contas_banco():
    g = pd.DataFrame({"conta": ["3.01", "3.02", "3.02.03", "3.03", "3.04.02", "3.04.03", "3.04.01", "3.04.01.01", "3.11"],
                      "descricao": ["receitas da intermediação financeira", "despesas da intermediação financeira",
                                    "provisão para créditos de liquidação duvidosa", "resultado bruto da intermediação financeira",
                                    "despesas de pessoal", "outras despesas administrativas", "receitas de prestação de serviços",
                                    "rendas de tarifas bancárias", "lucro ou prejuízo líquido consolidado do período"],
                      "valor": [1000, -600, -150, 400, -120, -90, 200, 50, 80.0]})
    g["doc"] = "DRE"
    v = fontes_cvm._extrair(g, fontes_cvm.FLUXOS)
    assert v["receita_interm"] == 1000 and v["res_bruto_interm"] == 400 and v["pdd"] == -150
    assert v["desp_pessoal"] == -120 and v["desp_adm"] == -90 and v["lucro"] == 80
    assert v["rec_servicos"] == 200, v["rec_servicos"]  # não soma a filha (tarifas) duas vezes
    print("OK  CVM: contas de banco pela descrição, sem dupla contagem")


def teste_ifdata():
    csv = ("TipoInstituicao,CodInst,AnoMes,NomeRelatorio,NumeroRelatorio,Grupo,Conta,NomeColuna,DescricaoColuna,Saldo\n"
           '1,C0080099,202606,Informações de Capital,5,,79664,"Índice de\nBasileia",x,0.1512\n'
           '1,C0080099,202606,Informações de Capital,5,,79659,"Índice de Capital Principal",x,0.1201\n'
           '1,12345678,202606,Informações de Capital,5,,79664,"Índice de Basileia",x,0.2\n')

    class R:
        def __init__(self, txt=None, js=None):
            self.text, self._js, self.status_code = txt or "", js, 200

        def raise_for_status(self):
            pass

        def json(self):
            return self._js

    def falso_get(url, params=None, **k):
        if "relatorios" in url:
            return R(js=[{"dt": 202606}, {"dt": 202603}])
        if "arquivos" in url:
            return R(js=[{"c0": "60701190", "c12": "C0080099"}])
        return R(txt=csv)

    with mock.patch.object(fontes_bcb.requests, "get", side_effect=falso_get), \
            mock.patch.object(fontes_bcb, "CACHE", Path("/tmp/_vellus_teste_cache")):
        df = fontes_bcb.capital_bancos(["60701190000104", "12345678000199", "99999999000100"], n_trimestres=1)
    d = df.set_index("cnpj")
    assert abs(d.loc["60701190000104", "basileia"] - 0.1512) < 1e-9 and abs(d.loc["60701190000104", "capital_principal"] - 0.1201) < 1e-9
    assert abs(d.loc["12345678000199", "basileia"] - 0.2) < 1e-9 and "99999999000100" not in d.index
    print("OK  IF.data: conglomerado pelo cadastro, instituição independente e nome de coluna com quebra de linha")


def teste_comandos():
    t = pd.DataFrame(columns=carteira.COLUNAS)
    t, r = carteira.aplicar_comando("/compra itub4 10 37,50", t, hoje=dt.date(2026, 10, 1))
    t, r = carteira.aplicar_comando("/compra ITUB4 10 40", t, hoje=dt.date(2026, 10, 2))
    assert carteira.posicoes(t)["ITUB4"] == (20, 38.75)
    t, r = carteira.aplicar_comando("/venda ITUB4 30 41", t)
    assert "não tem" in r and len(t) == 2
    t, r = carteira.aplicar_comando("/venda ITUB4 5 41 15/10/2026", t)
    assert carteira.posicoes(t)["ITUB4"] == (15, 38.75)
    t, r = carteira.aplicar_comando("/desfazer", t)
    assert carteira.posicoes(t)["ITUB4"][0] == 20
    _, r = carteira.aplicar_comando("/compra XX 1 1", t)
    assert "inválido" in r
    print("OK  Telegram: /compra, /venda (com validação), /desfazer, preço médio")


def teste_cota():
    dias = pd.bdate_range("2026-01-01", periods=5)
    fech = {"AAAA3": pd.Series([10, 11, 11, 12.1, 12.1], index=dias)}
    trans = pd.DataFrame([{"data": dias[0], "tipo": "compra", "ticker": "AAAA3", "quantidade": 1, "preco": 10.0}])
    cdi = pd.Series(0.001, index=dias)
    c = carteira.cota_vs_cdi(trans, fech, fech, cdi)
    assert abs(c["retorno"] - 0.21) < 1e-9 and abs(c["cdi"] - (1.001 ** 4 - 1)) < 1e-12
    print("OK  Cota: retorno ponderado no tempo e CDI acumulado")


def teste_pontuacao():
    regra = {"nome": "ROE", "pilar": "Qualidade", "campo": "roe", "tipo": "maior", "limites": [0.18, 0.14]}
    emp = {f"T{i}": {"roe": v} for i, v in enumerate([0.05, 0.10, 0.15, 0.20, 0.25, 0.30])}
    cfg = {"modo_pontuacao": "hibrido", "minimo_pares_relativo": 5}
    p = analise.pontuar_setor(emp, [regra], cfg)
    assert p["T5"]["ROE"][1] == 2 and p["T0"]["ROE"][1] == 0 and p["T2"]["ROE"][1] == 1 and p["T3"]["ROE"][1] == 1.5
    cfg2 = {"classificacao": {"comprar": 7, "manter": 4, "solidez_minima": 0.5}, "liquidez_minima": 1e6}
    assert analise.classificar(8, {"Solidez": 0.4}, {"liquidez": 5e6}, [], cfg2) == "MANTER (VETO SOLIDEZ)"
    assert analise.classificar(8, {"Solidez": 0.6}, {"liquidez": 1e5}, [], cfg2) == "MANTER (VETO LIQUIDEZ)"
    assert analise.classificar(8, {"Solidez": 0.6}, {"liquidez": 5e6}, [], cfg2) == "COMPRAR"
    assert analise.classificar(8, {"Solidez": 0.6}, {"liquidez": 5e6}, ["x"], cfg2) == "SAIR (ALERTA)"
    print("OK  Pontuação híbrida e vetos de solidez e liquidez")


if __name__ == "__main__":
    tmp = Path("/tmp/_vellus_teste")
    tmp.mkdir(exist_ok=True)
    teste_cvm(tmp)
    teste_contas_banco()
    teste_ifdata()
    teste_comandos()
    teste_cota()
    teste_pontuacao()
    print("\nTodos os testes passaram.")
