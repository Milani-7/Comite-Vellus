"""Motor de pontuação: filtros → fatores → 6 pilares → nota 0–100 → quadrante → hurdle → confiança → histerese.

Tudo decomponível: a tabela `fatores` guarda, para cada empresa, cada indicador usado, o valor, a nota entre pares,
a nota contra o próprio histórico, a nota final do fator e o peso. A nota da empresa é só a soma ponderada disso.
Pesos, fatores, limites e penalidades vêm do YAML (`pontuacao`, `filtros`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.config import carregar
from vellus.indicadores.calculo import Resultado
from vellus.indicadores.dicionario import FORMATO, NOME

PILARES = ["valor", "qualidade", "momento", "dividendo", "risco", "eventos"]
QUADRANTES = {(True, True): "OPORTUNIDADE", (True, False): "ARMADILHA DE VALOR", (False, True): "QUALIDADE",
              (False, False): "EVITAR"}
ORDEM_QUADRANTE = {"OPORTUNIDADE": 0, "QUALIDADE": 1, "EVITAR": 2, "ARMADILHA DE VALOR": 3, "SEM DADOS": 4}
ROTULO_QUADRANTE = {"OPORTUNIDADE": "barato+melhorando", "ARMADILHA DE VALOR": "barato+piorando",
                    "QUALIDADE": "caro+melhorando", "EVITAR": "caro+piorando"}


@dataclass
class Notas:
    data: pd.Timestamp
    notas: pd.DataFrame                     # uma linha por empresa
    fatores: pd.DataFrame                   # decomposição: empresa × pilar × fator
    mudancas: list[str] = field(default_factory=list)
    alertas: list[str] = field(default_factory=list)


def _phi(z: float) -> float:
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def pesos_pilares(setor: str, macro: dict[str, Any], cfg: dict[str, Any]) -> dict[str, float]:
    """Pesos do setor + ajustes do regime (YAML), renormalizados para somar 1."""
    pc = cfg["pontuacao"]
    p = dict(pc["pesos_por_setor"][setor])
    for chave in (f"juros_{macro['regime_juros'].replace(' ', '_')}", f"credito_{macro['regime_credito']}"):
        for pilar, d in pc["ajustes_por_regime"].get(chave, {}).get(setor, {}).items():
            p[pilar] = max(0.0, p.get(pilar, 0.0) + d)
    tot = sum(p.values())
    return {k: v / tot for k, v in p.items()}


def _valor_leitura(lei: pd.DataFrame, leitura: str) -> pd.Series:
    if leitura == "cresc_ano":
        base = lei["nivel"] - lei["delta_ano"]
        return (lei["delta_ano"] / base.where(base > 0)).astype(float)
    return pd.to_numeric(lei[leitura], errors="coerce")


def notas_fatores(lei: pd.DataFrame, setores: pd.Series, cfg: dict[str, Any]) -> pd.DataFrame:
    """Nota 0–100 de cada (empresa, pilar, fator). `setores`: cnpj → setor (grupo de pares)."""
    pc = cfg["pontuacao"]
    w_par, w_hist = pc["mistura_pares_historico"]
    zmax, minimo = pc["winsorizar_z"], pc["minimo_pares"]
    lei = lei.drop_duplicates(["cnpj", "indicador"]).copy()
    lei["grupo"] = lei["cnpj"].map(setores)
    linhas = []
    for setor, pilares in pc["fatores"].items():
        g = lei[lei["grupo"] == setor]
        for pilar, fatores in pilares.items():
            for indicador, leitura, sentido, peso in fatores:
                x = g[g["indicador"] == indicador]
                if not len(x):
                    continue
                v = _valor_leitura(x, leitura)
                ok = v.notna()
                n = int(ok.sum())
                rank = (sentido * v[ok]).rank(method="average")
                nota_par = pd.Series(np.nan, index=x.index)
                if n >= minimo:
                    nota_par[ok] = (rank - 0.5) / n
                nota_hist = pd.Series(np.nan, index=x.index)
                if leitura == "nivel":
                    z = pd.to_numeric(x["z_hist"], errors="coerce").clip(-zmax, zmax)
                    nota_hist = (sentido * z).map(lambda t: _phi(t) if not pd.isna(t) else np.nan)
                ambos = nota_par.notna() & nota_hist.notna()
                nota = nota_par.where(nota_par.notna(), nota_hist)
                nota[ambos] = w_par * nota_par[ambos] + w_hist * nota_hist[ambos]
                for i in x.index:
                    linhas.append({"cnpj": x.at[i, "cnpj"], "setor": setor, "pilar": pilar, "indicador": indicador,
                                   "leitura": leitura, "sentido": sentido, "peso": peso, "valor": v.get(i),
                                   "z_hist": x.at[i, "z_hist"] if leitura == "nivel" else np.nan,
                                   "nota_pares": nota_par[i] * 100, "nota_hist": nota_hist[i] * 100,
                                   "nota": nota[i] * 100, "n_pares": n,
                                   "regime_misto": bool(x.at[i, "regime_misto"]) if leitura == "nivel"
                                   and not pd.isna(x.at[i, "regime_misto"]) else False})
    return pd.DataFrame(linhas)


def _fmt(indicador: str, v: float) -> str:
    if v is None or pd.isna(v):
        return "—"
    f = FORMATO.get(indicador, "num")
    if f == "pct":
        return f"{v:.1%}".replace(".", ",")
    if f == "x":
        return f"{v:.2f}x".replace(".", ",")
    if f == "brl":
        return f"R$ {v / 1e9:.1f} bi".replace(".", ",")
    return f"{v:.2f}".replace(".", ",")


def explicar(f: pd.Series) -> str:
    """'P/VP 0,78x (pares: 80/100; histórico: z −1,1)'."""
    nome = NOME.get(f["indicador"], f["indicador"])
    rot = {"delta_ano": " (Δ12m)", "seg_derivada": " (2ª der.)", "delta_tri": " (Δtri)", "cresc_ano": " (cresc. 12m)"}
    valor = _fmt(f["indicador"], f["valor"]) if f["leitura"] == "nivel" else (
        f"{f['valor']:+.1%}".replace(".", ",") if f["leitura"] == "cresc_ano" or FORMATO.get(f["indicador"]) == "pct"
        else f"{f['valor']:+.2f}".replace(".", ","))
    partes = []
    if not pd.isna(f["nota_pares"]):
        partes.append(f"vs pares {f['nota_pares']:.0f}/100")
    if not pd.isna(f["z_hist"]):
        partes.append("histórico z " + f"{f['z_hist']:+.1f}".replace(".", ","))
    return f"{nome}{rot.get(f['leitura'], '')} {valor} ({'; '.join(partes)})"


# -------------------------------------------------------------------- filtros
def filtros(res: Resultado, arm: Armazem, cfg: dict[str, Any]) -> tuple[dict[str, list[str]], list[str]]:
    """Motivos de exclusão por cnpj (antes da nota) e alertas."""
    data = res.data
    emp = res.empresas
    fc, uc = cfg["filtros"], cfg["universo"]
    motivos: dict[str, list[str]] = {c: [] for c in emp["cnpj"]}
    alertas: list[str] = []
    for _, r in emp.iterrows():
        m = motivos[r["cnpj"]]
        liq = r.get("liquidez_21d")
        if pd.isna(liq) or liq < uc["liquidez_min_21d"]:
            m.append(f"liquidez baixa (R$ {0 if pd.isna(liq) else liq / 1e6:.1f} mi/dia < "
                     f"{uc['liquidez_min_21d'] / 1e6:.0f} mi)")
        if r["setor"] == "bancos":
            b = r.get("basileia")
            minimo = cfg["bancos"]["basileia_minima"] + fc["basileia_folga_pp"]
            if not pd.isna(b) and b < minimo:
                m.append(f"Basileia {b:.1%} abaixo do mínimo + folga ({minimo:.1%})")
    uni = arm.ler("universo")
    uni = uni[uni["data_universo"] == uni[uni["data_universo"] <= data]["data_universo"].max()]
    for _, u in uni[uni["cnpj"].isin(motivos) & uni["situacao_especial"].fillna(False)].iterrows():
        motivos[u["cnpj"]].append(f"situação especial: {u['situacao_emissor']}")

    # parecer do auditor: o mais recente já divulgado
    if arm.existe("pareceres"):
        p = arm.ate("pareceres", data)
        p = p[p["cnpj"].isin(motivos) & p["tipo_relatorio"].notna()].sort_values(["dt_refer", "versao"])
        for cnpj, g in p.groupby("cnpj"):
            ult = g.iloc[-1]
            tipo = str(ult["tipo_relatorio"]).lower()
            if any(x in tipo for x in fc["excluir_parecer"]) and not tipo.startswith("sem"):
                motivos[cnpj].append(f"parecer do auditor '{ult['tipo_relatorio']}' na DFP de {ult['dt_refer']:%Y}")
            elif "ênfase" in str(ult.get("texto") or "").lower():
                tk = emp.loc[emp["cnpj"] == cnpj, "ticker"].iloc[0]
                alertas.append(f"{tk}: parecer de {ult['dt_refer']:%Y} tem parágrafo de ênfase (ler o texto)")

    # reapresentação recente com mudança material
    if arm.existe("documentos_cvm"):
        q = fc["reapresentacao_quarentena_dias"]
        d = arm.ate("documentos_cvm", data)
        d = d[d["cnpj"].isin(motivos) & (d["versao"] > 1) & (d["data_divulgacao"] > data - pd.Timedelta(days=q))]
        d = d.sort_values("versao").drop_duplicates(["cnpj", "tipo", "dt_refer"], keep="last")
        for _, r in d.iterrows():
            mudanca = _mudanca_reapresentacao(arm, r["cnpj"], r["dt_refer"], int(r["versao"]))
            tk = emp.loc[emp["cnpj"] == r["cnpj"], "ticker"].iloc[0]
            doc = f"{r['tipo']} de {r['dt_refer']:%m/%Y} (versão {int(r['versao'])}, {r['data_divulgacao']:%d/%m})"
            if mudanca is None:
                alertas.append(f"{tk}: reapresentou o {doc}; versão anterior indisponível para comparar")
            elif mudanca > fc.get("reapresentacao_material", 0.02):
                motivos[r["cnpj"]].append(f"reapresentação material do {doc}: ativo/PL/lucro mudou {mudanca:.1%} "
                                          f"— quarentena de {q} dias")
                alertas.append(f"{tk}: reapresentação MATERIAL do {doc} — ativo/PL/lucro mudou {mudanca:.1%}")
            else:
                alertas.append(f"{tk}: reapresentou o {doc} sem mudança material ({mudanca:.2%})")
    return motivos, alertas


def _mudanca_reapresentacao(arm: Armazem, cnpj: str, dt_refer: pd.Timestamp, versao: int) -> float | None:
    """Maior variação relativa entre a versão nova e a anterior em: ativo total, patrimônio líquido e lucro do
    período (contas identificadas pelo código e pela descrição, valendo para o plano de bancos e o de empresas)."""
    d = arm.sql("""select versao, demonstrativo, conta, descricao, dt_ini, valor from demonstracoes
                   where cnpj = ? and dt_refer = ? and versao in (?, ?)""", [cnpj, dt_refer, versao, versao - 1])
    if d["versao"].nunique() < 2:
        return None
    desc = d["descricao"].str.lower()
    ytd = pd.to_datetime(d["dt_ini"]).dt.month.eq(1) | d["dt_ini"].isna()
    chave = pd.Series(None, index=d.index, dtype=object)
    chave[d["conta"].eq("1")] = "ativo"
    chave[d["conta"].str.match(r"^2\.\d\d$") & desc.str.contains("patrim")] = "pl"
    chave[(d["demonstrativo"] == "DRE") & d["conta"].str.match(r"^3\.\d\d$") & ytd
          & desc.str.contains(r"lucro|preju") & desc.str.contains(r"per[ií]odo|exerc")] = "lucro"
    x = d.assign(k=chave).dropna(subset=["k"]).groupby(["k", "versao"])["valor"].last().unstack()
    if versao not in x or (versao - 1) not in x:
        return None
    rel = ((x[versao] - x[versao - 1]).abs() / x[versao - 1].abs().replace(0, np.nan)).dropna()
    return float(rel.max()) if len(rel) else None


# ----------------------------------------------------------------- eventos
def nota_eventos(arm: Armazem, data: pd.Timestamp, cnpjs: list[str], cfg: dict[str, Any]) -> dict[str, float]:
    """Pilar de eventos: 50 = neutro; cada evento classificado soma direção × materialidade, com meia-vida.
    Sem eventos classificados no período, a empresa fica sem nota no pilar (o peso vai para os outros)."""
    from vellus.eventos.coleta import todos

    ev = todos(arm)
    if not len(ev):
        return {}
    ev = ev[ev["data_divulgacao"] <= data + pd.Timedelta(hours=23, minutes=59)]  # inclui o que saiu ao longo do dia
    janela = cfg["eventos"].get("janela_dias", 90)
    meia_vida = cfg["eventos"].get("meia_vida_dias", 30)
    ev = ev[ev["cnpj"].isin(cnpjs) & (ev["data_divulgacao"] > data - pd.Timedelta(days=janela))
            & ev["direcao"].isin([-1, 1])]
    out = {}
    for cnpj, g in ev.groupby("cnpj"):
        idade = (data - g["data_divulgacao"]).dt.days.clip(lower=0)
        peso = np.where(g["fonte"] == "Google News", cfg["eventos"].get("peso_noticia", 0.5), 1.0)
        soma = float((g["direcao"] * g["materialidade"] * peso * 0.5 ** (idade / meia_vida)).sum())
        out[cnpj] = float(np.clip(50 + 10 * soma, 0, 100))
    return out


# --------------------------------------------------------------------- motor
def pontuar(res: Resultado, arm: Armazem | None = None, cfg: dict[str, Any] | None = None) -> Notas:
    cfg = cfg or carregar()
    arm = arm or Armazem()
    pc = cfg["pontuacao"]
    emp = res.empresas.copy()
    setores = emp.set_index("cnpj")["setor"]
    fat = notas_fatores(res.leituras, setores, cfg)
    motivos, alertas = filtros(res, arm, cfg)
    ev = nota_eventos(arm, res.data, list(emp["cnpj"]), cfg)
    cf = pc["confianca_fatores"]
    linhas = []
    for _, r in emp.iterrows():
        cnpj, setor = r["cnpj"], r["setor"]
        pesos = pesos_pilares(setor, res.macro, cfg)
        f = fat[fat["cnpj"] == cnpj]
        d: dict[str, Any] = {"cnpj": cnpj, "ticker": r["ticker"], "nome": r["nome"], "setor": setor,
                             "perfil": r["perfil"]}
        coberturas = {}
        for pilar in PILARES:
            if pilar == "eventos":
                d["nota_eventos"] = ev.get(cnpj, np.nan)
                continue
            x = f[(f["pilar"] == pilar)]
            ok = x[x["nota"].notna()]
            tot = x["peso"].sum() if len(x) else 0
            d[f"nota_{pilar}"] = float((ok["nota"] * ok["peso"]).sum() / ok["peso"].sum()) if len(ok) else np.nan
            coberturas[pilar] = float(ok["peso"].sum() / tot) if tot else 0.0
            if len(ok):  # os 2 fatores que mais puxaram o pilar (para cima ou para baixo)
                imp = ((ok["nota"] - 50) * ok["peso"]).abs().sort_values(ascending=False)
                d[f"porque_{pilar}"] = "; ".join(explicar(ok.loc[i]) for i in imp.index[:2])
        # penalidades no risco
        pen, motivos_pen = 0.0, []
        if str(r.get("controle") or "").upper().startswith("ESTATAL"):
            pen += pc["penalidades"]["estatal"]
            motivos_pen.append("controle estatal")
        if r.get("alerta_concentracao") is True:
            pen += pc["penalidades"]["concentracao_credito"]
            motivos_pen.append(f"concentração: {r.get('modalidade_mais_cresce')} crescendo rápido")
        if r.get("faca_caindo") is True:
            pen += pc["penalidades"]["faca_caindo"]
            motivos_pen.append("faca caindo (queda forte recente)")
        if not pd.isna(d["nota_risco"]) and pen:
            d["nota_risco"] = max(0.0, d["nota_risco"] - pen)
            d["porque_risco"] = (d.get("porque_risco", "") + f" | penalidade −{pen:.0f}: " + ", ".join(motivos_pen))
        # nota final
        disp = {p: w for p, w in pesos.items() if not pd.isna(d.get(f"nota_{p}"))}
        tot = sum(disp.values())
        d["nota"] = sum(w * d[f"nota_{p}"] for p, w in disp.items()) / tot if tot else np.nan
        for p, w in pesos.items():
            d[f"peso_{p}"] = w / tot if p in disp and tot else 0.0
            d[f"contrib_{p}"] = d[f"peso_{p}"] * d[f"nota_{p}"] if p in disp else 0.0
        # quadrante
        lim = pc["quadrante_limiar"]
        if not pd.isna(d["nota_valor"]) and not pd.isna(d["nota_momento"]):
            d["quadrante"] = QUADRANTES[(d["nota_valor"] >= lim, d["nota_momento"] >= lim)]
        else:
            d["quadrante"] = "SEM DADOS"
        # hurdle
        ri, cdi = r.get("retorno_implicito"), res.macro["cdi_liquido"]
        margem = cfg["fundo"]["margem_seguranca_hurdle"]
        d["retorno_implicito"] = ri
        d["bate_cdi"] = bool(not pd.isna(ri) and ri > cdi + margem)
        d["hurdle_calculo"] = (f"retorno implícito {ri:.1%} vs CDI líquido {cdi:.1%} + margem {margem:.0%} = "
                               f"{cdi + margem:.1%}").replace(".", ",") if not pd.isna(ri) else "sem retorno implícito"
        # confiança
        conf, porque_conf = 1.0, []
        cob = np.mean([coberturas.get(p, 0) for p in ("valor", "qualidade", "momento", "dividendo", "risco")])
        conf *= cob ** cf["cobertura"]
        if cob < 0.9:
            porque_conf.append(f"dados {cob:.0%} completos")
        idade = (res.data - r["data_ref"]).days if not pd.isna(r.get("data_ref")) else 999
        if idade > cf["balanco_velho_dias"]:
            conf *= cf["balanco_velho"]
            porque_conf.append(f"balanço de {idade} dias")
        if f["regime_misto"].any() and setor == "bancos":
            conf *= cf["historico_corta_regime"]
            porque_conf.append("histórico de crédito corta a Res. 4.966")
        if setor == "transmissao" and r["perfil"] == "misto":
            conf *= cf["transmissao_mista"]
            porque_conf.append("transmissão mista (não pure play)")
        if len(f) and (f["n_pares"] < pc["minimo_pares"]).mean() > 0.5:
            conf *= cf["poucos_pares"]
            porque_conf.append("poucos pares")
        if str(r.get("aviso") or "").startswith("mesmo conglomerado"):
            conf *= cf["conglomerado_compartilhado"]
            porque_conf.append("conglomerado compartilhado com outra listada")
        d["confianca_valor"] = conf
        c = pc["confianca"]
        d["confianca"] = "alta" if conf >= c["alta"] else "média" if conf >= c["media"] else "baixa"
        d["confianca_porque"] = "; ".join(porque_conf) or "dados completos e recentes"
        # filtros
        m = motivos.get(cnpj, [])
        centrais = min(coberturas.get("valor", 0), coberturas.get("qualidade", 0))
        if centrais < pc["cobertura_minima_central"]:
            m = m + [f"dados insuficientes (valor/qualidade {centrais:.0%} completos)"]
        d["excluido"] = bool(m)
        d["motivo_exclusao"] = "; ".join(m)
        linhas.append(d)

    notas = pd.DataFrame(linhas)
    notas = _ranking(notas, res.data, arm, cfg)
    mudancas = _o_que_mudou(notas, arm, res.data, cfg)
    fat = fat.merge(notas[["cnpj", "ticker"]], on="cnpj", how="left")
    return Notas(res.data, notas, fat, mudancas, alertas)


def _ranking(notas: pd.DataFrame, data: pd.Timestamp, arm: Armazem, cfg: dict[str, Any]) -> pd.DataFrame:
    """Ranking: só elegíveis; por quadrante (oportunidade > qualidade/watchlist > evitar > armadilha de valor, que
    nunca vai para o topo) e, dentro do quadrante, pela nota. Histerese no top N."""
    h = cfg["pontuacao"]["histerese"]
    n = h["top_n"]
    ok = ~notas["excluido"] & notas["nota"].notna()
    chave = notas["quadrante"].map(ORDEM_QUADRANTE).fillna(4)
    notas = notas.assign(_k=np.where(ok, chave, 9)).sort_values(["_k", "nota"], ascending=[True, False])
    notas["rank_geral"] = np.arange(1, len(notas) + 1).astype(float)
    notas.loc[notas["_k"] == 9, "rank_geral"] = np.nan
    notas["rank_setor"] = notas[notas["_k"] < 9].groupby("setor")["nota"].rank(ascending=False, method="first")
    notas["top_bruto"] = notas["rank_geral"] <= n
    notas = notas.drop(columns="_k")
    hist = arm.ler("notas") if arm.existe("notas") else pd.DataFrame()
    if len(hist):
        hist = hist[hist["data_calculo"] < data]
    datas = sorted(hist["data_calculo"].unique())[-max(h["entrar"], h["sair"]):] if len(hist) else []
    no_top = []
    for _, r in notas.iterrows():
        if not datas:
            no_top.append(bool(r["top_bruto"]))
            continue
        passado = hist[hist["ticker"] == r["ticker"]].set_index("data_calculo")
        estava = bool(passado["no_top"].get(datas[-1], False)) if len(passado) else False
        brutos = [bool(passado["top_bruto"].get(d, False)) if len(passado) else False for d in datas]
        if estava:  # sai só depois de `sair` rodadas seguidas fora
            fora = [not b for b in brutos[-(h["sair"] - 1):]] + [not r["top_bruto"]] if h["sair"] > 1 \
                else [not r["top_bruto"]]
            no_top.append(not all(fora))
        else:  # entra só depois de `entrar` rodadas seguidas dentro
            dentro = brutos[-(h["entrar"] - 1):] + [bool(r["top_bruto"])] if h["entrar"] > 1 else [r["top_bruto"]]
            no_top.append(all(dentro) and len(dentro) >= h["entrar"])
    notas["no_top"] = no_top
    return notas.reset_index(drop=True)


def _o_que_mudou(notas: pd.DataFrame, arm: Armazem, data: pd.Timestamp, cfg: dict[str, Any]) -> list[str]:
    """Variação brusca de nota desde a última rodada → decomposição por pilar."""
    if not arm.existe("notas"):
        return []
    h = arm.ler("notas")
    h = h[h["data_calculo"] < data]
    if not len(h):
        return []
    ant = h[h["data_calculo"] == h["data_calculo"].max()].set_index("ticker")
    lim = cfg["pontuacao"]["alerta_variacao_nota"]
    out = []
    for _, r in notas.iterrows():
        if r["ticker"] not in ant.index or pd.isna(r["nota"]):
            continue
        a = ant.loc[r["ticker"]]
        dn = r["nota"] - a["nota"]
        if abs(dn) >= lim:
            partes = [f"{p} {r[f'contrib_{p}'] - a.get(f'contrib_{p}', 0):+.1f}" for p in PILARES
                      if abs(r[f"contrib_{p}"] - a.get(f"contrib_{p}", 0)) >= 0.5]
            out.append(f"{r['ticker']}: nota {a['nota']:.0f} → {r['nota']:.0f} ({dn:+.0f}). Por pilar: "
                       + ", ".join(partes))
    return out


def gravar(n: Notas, arm: Armazem | None = None) -> None:
    """Histórico diário das notas (refaz o dia se rodar de novo) e decomposição do dia."""
    arm = arm or Armazem()
    agora = pd.Timestamp.now(tz="UTC").tz_localize(None)
    for tabela, df in (("notas", n.notas), ("notas_fatores", n.fatores)):
        novo = df.assign(data_calculo=n.data, data_divulgacao=n.data, coletado_em=agora)
        antigo = arm.ler(tabela)
        if len(antigo):
            antigo = antigo[antigo["data_calculo"] != n.data]
        arm.substituir(tabela, pd.concat([antigo, novo], ignore_index=True))
