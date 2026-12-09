"""Vigia (a cada 30 min, 7h–22h nos dias úteis; a cada 2h no fim de semana): leve, < 1 minuto.

1. comandos do Telegram (carteira);
2. documentos novos na CVM (RAD, com hora de entrega) das empresas do universo — PDF lido nos fatos relevantes;
3. notícias novas (Google News) das empresas do universo;
4. queda intradiária das ações da carteira (Yahoo, atraso ~15 min), só no pregão;
5. saúde: falha de fonte e comitê diário parado;
6. modelo desatualizado: saiu ITR/DFP ou release de empresa com modelo em `modelos/`;
7. alertas → uma mensagem só, respeitando o silêncio noturno.
"""

from __future__ import annotations

import time
from typing import Any

import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.carteira import comandos
from vellus.carteira import posicoes as ps
from vellus.config import carregar
from vellus.eventos import alertas, coleta
from vellus.eventos.alertas import Alerta
from vellus.fontes import yahoo
from vellus.modelagem import atualizacao


def top_ranking(arm: Armazem, n: int) -> dict[str, int]:
    if not arm.existe("notas"):
        return {}
    no = arm.ler("notas")
    no = no[no["data_calculo"] == no["data_calculo"].max()]
    no = no[no["rank_geral"].notna()].sort_values("rank_geral").head(n)
    return {r.ticker: int(r.rank_geral) for r in no.itertuples()}


def quedas(carteira: list[str], agora: pd.Timestamp, limite: float) -> tuple[list[Alerta], dict[str, float]]:
    """Queda intradiária ≥ limite vs fechamento anterior (só em horário de pregão, 10h–18h)."""
    out: list[Alerta] = []
    precos: dict[str, float] = {}
    if agora.weekday() >= 5 or not (10 <= agora.hour < 18):
        return out, precos
    for t in carteira:
        try:
            q = yahoo.preco_agora(t)
        except Exception:  # noqa: BLE001, S112 — preço intradiário é auxiliar
            continue
        if not q["preco"] or not q["anterior"]:
            continue
        precos[t] = float(q["preco"])
        var = q["preco"] / q["anterior"] - 1
        if var <= -limite:
            out.append(Alerta("🔴", t, f"cai {var:.1%} no dia (R$ {q['preco']:.2f})".replace(".", ","),
                              f"está na carteira · queda intradiária acima do limite de {limite:.0%}",
                              f"https://finance.yahoo.com/quote/{t}.SA", f"queda:{t}:{agora:%Y-%m-%d}"))
    return out, precos


def saude(arm: Armazem, agora: pd.Timestamp, falhas: list[str]) -> list[Alerta]:
    out = []
    ex = arm.ler("vigia_execucoes") if arm.existe("vigia_execucoes") else pd.DataFrame()
    for f in falhas:  # alerta só se a mesma fonte falhou também na execução anterior (evita ruído)
        if len(ex) and f in str(ex["falhas"].iloc[-1]):
            out.append(Alerta("⚠️", "SISTEMA", f"fonte {f} falhou em 2 execuções seguidas do vigia",
                              "sem ela o vigia não enxerga eventos novos", "", f"falha:{f}:{agora:%Y-%m-%d}"))
    if arm.existe("notas") and agora.weekday() < 5 and agora.hour >= 12:
        ult = pd.Timestamp(arm.ler("notas")["data_calculo"].max())
        dias_uteis = len(pd.bdate_range(ult + pd.Timedelta(days=1), agora.normalize() - pd.Timedelta(days=1)))
        if dias_uteis >= 1:
            out.append(Alerta("⚠️", "SISTEMA", f"o comitê diário não roda desde {ult:%d/%m}",
                              "ranking e indicadores estão parados", "", f"parado:diario:{agora:%Y-%m-%d}"))
    return out


def rodar(enviar: bool = True, agora: pd.Timestamp | None = None) -> dict[str, Any]:
    t0 = time.time()
    cfg = carregar()
    arm = Armazem()
    agora = agora or coleta.agora_brt()
    falhas: list[str] = []
    info: dict[str, Any] = {}

    carteira = ps.carregar(arm)
    quedas_al, precos = quedas(carteira.tickers(), agora, cfg["eventos"]["queda_intradiaria_alerta"])
    info["comandos"] = comandos.processar(arm, agora, precos) if enviar else 0
    carteira = ps.carregar(arm)  # pode ter mudado pelos comandos

    novos = []
    try:
        ev = coleta.novos_rad(arm, agora)
        novos.append(ev)
        info["cvm"] = len(ev)
    except Exception as e:  # noqa: BLE001
        falhas.append("CVM RAD")
        info["cvm_erro"] = str(e)[:200]
    try:
        uni = coleta.universo_ativo(arm)
        nt = coleta.novas_noticias(arm, uni, dias=cfg.get("noticias", {}).get("janela_dias_vigia", 2))
        novos.append(nt)
        info["noticias"] = len(nt)
    except Exception as e:  # noqa: BLE001
        falhas.append("Google News")
        info["noticias_erro"] = str(e)[:200]
    ev = pd.concat([x for x in novos if len(x)], ignore_index=True) if any(len(x) for x in novos) else pd.DataFrame()

    top = top_ranking(arm, cfg["pontuacao"]["histerese"]["top_n"])
    al = alertas.de_eventos(ev, carteira.tese_por_ticker(), top, set(carteira.watchlist), cfg)
    al += quedas_al + saude(arm, agora, falhas)
    try:
        mod = atualizacao.alertas(arm)
        al += mod
        info["modelos"] = len(mod)
    except Exception as e:  # noqa: BLE001 — aviso de modelo é auxiliar; não derruba o vigia
        info["modelos_erro"] = str(e)[:200]
    info.update(alertas.despachar(arm, al, agora, cfg, enviar=enviar))
    info["segundos"] = round(time.time() - t0, 1)
    arm.gravar("vigia_execucoes", pd.DataFrame([{
        "data_divulgacao": agora, "segundos": info["segundos"], "eventos_cvm": info.get("cvm", 0),
        "noticias": info.get("noticias", 0), "alertas": info.get("enviados", 0), "falhas": ",".join(falhas),
    }]), ["data_divulgacao"])
    return info
