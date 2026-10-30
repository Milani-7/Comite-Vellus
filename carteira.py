"""
CARTEIRA — posições a partir das transações e cota comparada ao CDI.

Você não edita arquivo: as compras e vendas chegam pelos comandos do Telegram
(/compra e /venda) e ficam registradas em dados/transacoes.csv.
"""

import datetime as dt
from pathlib import Path

import pandas as pd

PASTA = Path(__file__).resolve().parent
TRANSACOES = PASTA / "dados" / "transacoes.csv"
COLUNAS = ["data", "tipo", "ticker", "quantidade", "preco"]


def ler_transacoes():
    if not TRANSACOES.exists():
        return pd.DataFrame(columns=COLUNAS)
    df = pd.read_csv(TRANSACOES, dtype={"ticker": str})
    df["data"] = pd.to_datetime(df["data"])
    return df.sort_values("data", kind="stable").reset_index(drop=True)


def salvar_transacoes(df):
    TRANSACOES.parent.mkdir(exist_ok=True)
    out = df.copy()
    out["data"] = pd.to_datetime(out["data"]).dt.strftime("%Y-%m-%d")
    out[COLUNAS].to_csv(TRANSACOES, index=False)


def posicoes(trans):
    """Quantidade e preço médio de cada ação (vendas não mudam o preço médio)."""
    pos = {}
    for _, t in trans.iterrows():
        q, pm = pos.get(t["ticker"], (0.0, 0.0))
        if t["tipo"] == "compra":
            novo_q = q + t["quantidade"]
            pm = (q * pm + t["quantidade"] * t["preco"]) / novo_q
            q = novo_q
        else:
            q = max(0.0, q - t["quantidade"])
        pos[t["ticker"]] = (q, pm)
    return {k: v for k, v in pos.items() if v[0] > 0}


def avaliar(pos, precos):
    """precos: {ticker: (preço hoje, preço do pregão anterior)}."""
    linhas = []
    for tk, (q, pm) in pos.items():
        atual, ant = precos.get(tk, (None, None))
        linhas.append({"Ticker": tk, "Quantidade": q, "Preço médio": pm, "Preço atual": atual,
                       "Var. dia": atual / ant - 1 if atual and ant else None,
                       "Valor hoje": atual * q if atual else None,
                       "Valor ontem": ant * q if ant else None,
                       "Retorno total": atual / pm - 1 if atual and pm else None})
    df = pd.DataFrame(linhas)
    total = {"valor": None, "var_dia": None, "retorno": None}
    if len(df) and df["Valor hoje"].notna().any():
        vh, vo = df["Valor hoje"].sum(), df["Valor ontem"].sum()
        custo = (df["Quantidade"] * df["Preço médio"]).sum()
        total = {"valor": vh, "var_dia": vh / vo - 1 if vo else None, "retorno": vh / custo - 1 if custo else None}
        df["Peso"] = df["Valor hoje"] / vh
    return df.drop(columns=["Valor ontem"], errors="ignore"), total


def cota_vs_cdi(trans, fech, fech_aj, cdi_dia):
    """Cota da carteira (retorno ponderado no tempo, com dividendos) contra o CDI acumulado.
    fech/fech_aj: {ticker: série de preços} (sem e com ajuste de proventos)."""
    if not len(trans):
        return None
    inicio = trans["data"].min()
    datas = sorted({d for s in fech_aj.values() for d in s.index if d >= inicio})
    if len(datas) < 2:
        return None
    cota, cdi_acum, linhas = 1.0, 1.0, []
    for ant, hoje in zip(datas, datas[1:]):
        pos = posicoes(trans[trans["data"] <= ant])
        valores, rets = {}, {}
        for tk, (q, _) in pos.items():
            if tk not in fech or tk not in fech_aj:
                continue
            p_ant = fech[tk][fech[tk].index <= ant]
            a0, a1 = fech_aj[tk][fech_aj[tk].index <= ant], fech_aj[tk][fech_aj[tk].index <= hoje]
            if len(p_ant) and len(a0) and len(a1):
                valores[tk] = q * float(p_ant.iloc[-1])
                rets[tk] = float(a1.iloc[-1]) / float(a0.iloc[-1]) - 1
        tot = sum(valores.values())
        r = sum(valores[t] / tot * rets[t] for t in valores) if tot else 0.0
        cota *= 1 + r
        if cdi_dia is not None and len(cdi_dia):
            janela = cdi_dia[(cdi_dia.index > ant) & (cdi_dia.index <= hoje)]
            cdi_acum *= float((1 + janela).prod())
        linhas.append({"data": hoje, "cota": cota, "cdi": cdi_acum})
    df = pd.DataFrame(linhas)
    ret, ret_cdi = cota - 1, cdi_acum - 1
    return {"serie": df, "retorno": ret, "cdi": ret_cdi, "inicio": inicio.date(),
            "pct_cdi": ret / ret_cdi if ret_cdi > 0 else None}


# =============================================================
# COMANDOS DO TELEGRAM
# =============================================================
AJUDA = ("Comandos do Comitê Vellus:\n"
         "/compra TICKER QTD PREÇO [DD/MM/AAAA]  ex.: /compra ITUB4 10 37,50\n"
         "/venda TICKER QTD PREÇO [DD/MM/AAAA]\n"
         "/carteira  mostra as posições\n"
         "/desfazer  apaga a última transação\n"
         "/ajuda")


def _num_br(s):
    return float(str(s).replace(".", "").replace(",", ".")) if "," in str(s) else float(s)


def aplicar_comando(texto, trans, hoje=None):
    """Interpreta um comando. Devolve (transações atualizadas, resposta)."""
    import re

    hoje = hoje or dt.date.today()
    partes = texto.strip().split()
    if not partes:
        return trans, None
    cmd = partes[0].lower().split("@")[0]
    if cmd in ("/ajuda", "/start", "/help"):
        return trans, AJUDA
    if cmd == "/carteira":
        pos = posicoes(trans)
        if not pos:
            return trans, "Carteira vazia. Registre com /compra TICKER QTD PREÇO"
        linhas = [f"{tk}: {q:g} ações · PM R$ {pm:.2f}".replace(".", ",") for tk, (q, pm) in sorted(pos.items())]
        # (quantidades fracionárias aparecem com vírgula, como no padrão brasileiro)
        return trans, "💼 Posições:\n" + "\n".join(linhas) + "\n\nRentabilidade completa no relatório das 19h."
    if cmd == "/desfazer":
        if not len(trans):
            return trans, "Não há transação para desfazer."
        u = trans.iloc[-1]
        preco_txt = f"{u['preco']:.2f}".replace(".", ",")
        return trans.iloc[:-1], f"↩️ Desfeito: {u['tipo']} de {u['quantidade']:g} {u['ticker']} a R$ {preco_txt}"
    if cmd in ("/compra", "/venda"):
        if len(partes) < 4:
            return trans, f"Formato: {cmd} TICKER QTD PREÇO [DD/MM/AAAA]"
        tk = partes[1].upper()
        if not re.fullmatch(r"[A-Z]{4}\d{1,2}", tk):
            return trans, f"Ticker inválido: {tk}"
        try:
            q, p = _num_br(partes[2]), _num_br(partes[3])
            data = dt.datetime.strptime(partes[4], "%d/%m/%Y").date() if len(partes) > 4 else hoje
        except ValueError:
            return trans, "Não entendi a quantidade, o preço ou a data. Ex.: /compra ITUB4 10 37,50 27/10/2026"
        if q <= 0 or p <= 0:
            return trans, "Quantidade e preço precisam ser maiores que zero."
        tipo = "compra" if cmd == "/compra" else "venda"
        if tipo == "venda" and q > posicoes(trans).get(tk, (0, 0))[0] + 1e-9:
            return trans, f"Você não tem {q:g} {tk} para vender."
        nova = pd.DataFrame([{"data": pd.Timestamp(data), "tipo": tipo, "ticker": tk, "quantidade": q, "preco": p}])
        trans = pd.concat([trans, nova], ignore_index=True)
        preco_txt = f"{p:.2f}".replace(".", ",")
        return trans, f"✅ Registrado: {tipo} de {q:g} {tk} a R$ {preco_txt} em {data:%d/%m/%Y}"
    return trans, "Comando não reconhecido. Mande /ajuda"
