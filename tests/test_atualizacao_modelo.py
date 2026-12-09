import pandas as pd

from vellus.modelagem import atualizacao as at


def _mods(tmp_path):
    for t, d in [("PINE4", "2026-11-01"), ("PINE4", "2026-12-06"), ("BPAC11", "2026-12-06")]:
        (tmp_path / t).mkdir(exist_ok=True)
        (tmp_path / t / f"{t}_modelo_{d}.xlsx").write_bytes(b"")
    (tmp_path / "PINE4" / "rascunho.xlsx").write_bytes(b"")
    return at.modelos(tmp_path)


def test_le_data_do_modelo_mais_recente(tmp_path):
    m = _mods(tmp_path)
    assert m == {"PINE4": pd.Timestamp("2026-12-06"), "BPAC11": pd.Timestamp("2026-12-06")}


def test_itr_depois_do_modelo_avisa(tmp_path):
    m = _mods(tmp_path)
    uni = pd.DataFrame({"cnpj": ["1", "2"], "ticker": ["PINE4", "BPAC11"]})
    docs = pd.DataFrame({
        "cnpj": ["1", "1", "2"], "tipo": ["ITR", "DFP", "ITR"],
        "dt_refer": pd.to_datetime(["2026-09-30", "2026-12-31", "2026-09-30"]), "versao": [1, 1, 1],
        "data_divulgacao": pd.to_datetime(["2026-11-05", "2027-02-10", "2026-12-06"]), "link": ["a", "b", "c"]})
    al = at.de_documentos(docs, uni, m)
    assert [(a.ticker, a.texto[:14]) for a in al] == [("PINE4", "saiu o DFP 4T2")]  # ITR antigo e mesmo dia: não
    assert "revisa o modelo da PINE4 com o 4T26" in al[0].porque


def test_release_no_rad_avisa_e_convite_nao(tmp_path):
    m = _mods(tmp_path)
    base = {"fonte": "CVM RAD", "ticker": "PINE4", "data_divulgacao": pd.Timestamp("2027-02-09 18:00"),
            "categoria_cvm": "Dados Econômico-Financeiros", "categoria": "resultado/guidance", "link": "x"}
    ev = pd.DataFrame([
        {**base, "id": "cvm:10-1", "assunto": "Release de Resultados 4T26", "resumo": ""},
        {**base, "id": "cvm:11-1", "assunto": "Convite para teleconferência de resultados 4T26", "resumo": ""},
        {**base, "id": "cvm:12-1", "assunto": "Release 3T26", "resumo": "",
         "data_divulgacao": pd.Timestamp("2026-11-05")},
        {**base, "id": "news:1", "fonte": "Google News", "assunto": "Pine divulga resultado do 4T26", "resumo": ""},
        {**base, "id": "cvm:13-1", "categoria_cvm": "Comunicado ao Mercado", "categoria": "governança/controle",
         "assunto": "Renúncia de diretor", "resumo": ""},
    ])
    al = at.de_eventos(ev, m)
    assert [a.chave for a in al] == ["modelo:PINE4:cvm:10"]
    assert "4T26" in al[0].porque


def test_classe_diferente_da_mesma_empresa(tmp_path):
    m = _mods(tmp_path)
    assert at._do_modelo("BPAC3", m) == "BPAC11"
    assert at._do_modelo("ITUB4", m) is None
