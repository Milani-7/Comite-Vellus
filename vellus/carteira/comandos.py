"""Comandos do Telegram (lidos pelo vigia a cada execução; resposta em até ~30 min).

/compra TICKER QTD PREÇO [DD/MM/AAAA] [CUSTOS]   ex.: /compra ITUB4 100 34,50
/venda  TICKER QTD PREÇO [DD/MM/AAAA] [CUSTOS]
/desfazer                    apaga a última transação
/tese TICKER texto           tese em 1–3 frases
/gatilho TICKER regra        ex.: /gatilho ITUB4 roe < 15% por 2 trimestres
/gatilhos [TICKER]           lista os gatilhos
/apagar_gatilho TICKER N     apaga o gatilho nº N
/watch TICKER · /unwatch TICKER
/carteira                    posições, valor em R$ e resultado
/exportar                    manda a carteira (JSON) como arquivo, para backup
/ajuda
"""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.carteira import gatilhos as gt
from vellus.carteira import posicoes as ps
from vellus.saidas import telegram
from vellus.saidas.telegram import esc

RE_TICKER = re.compile(r"^[A-Z]{4}\d{1,2}$")


def _num(s: str) -> float:
    s = s.strip().replace("R$", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    return float(s)


def _data(s: str) -> str:
    return pd.to_datetime(s, dayfirst=True).strftime("%Y-%m-%d")


def brl(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _transacao(tipo: str, args: list[str], c: ps.Carteira, hoje: pd.Timestamp) -> str:
    if len(args) < 3:
        return f"Uso: /{tipo} TICKER QUANTIDADE PREÇO [DD/MM/AAAA] [CUSTOS]"
    t = args[0].upper()
    if not RE_TICKER.match(t):
        return f"Ticker inválido: {esc(t)}"
    q, p = _num(args[1]), _num(args[2])
    data = _data(args[3]) if len(args) > 3 else hoje.strftime("%Y-%m-%d")
    custos = _num(args[4]) if len(args) > 4 else 0.0
    if q <= 0 or p <= 0:
        return "Quantidade e preço precisam ser positivos."
    if tipo == "venda":
        tem = ps.quantidade_em(c, t, pd.Timestamp(data))
        if q > tem + 1e-9:
            return f"Você tem {tem:g} {t} em {pd.Timestamp(data):%d/%m/%Y}; não dá para vender {q:g}."
    c.transacoes.append({"data": data, "tipo": tipo, "ticker": t, "quantidade": q, "preco": p, "custos": custos})
    pos = ps.posicoes(c)
    linha = pos[pos["ticker"] == t]
    depois = (f"agora {linha['quantidade'].iloc[0]:g} ações, preço médio {brl(linha['preco_medio'].iloc[0])}"
              if len(linha) else "posição zerada")
    return f"✅ {tipo} registrada: {q:g} {t} a {brl(p)} em {pd.Timestamp(data):%d/%m/%Y} — {depois}."


def resumo_carteira(c: ps.Carteira, precos: dict[str, float]) -> str:
    pos = ps.posicoes(c)
    if not len(pos):
        return "Carteira vazia. Use /compra TICKER QTD PREÇO."
    linhas, total, custo = [], 0.0, 0.0
    for r in pos.itertuples(index=False):
        px = precos.get(r.ticker)
        v = r.quantidade * px if px else float("nan")
        total += v if px else r.custo_total
        custo += r.custo_total
        res = f"{px / r.preco_medio - 1:+.1%}".replace(".", ",") if px else "s/ preço"
        linhas.append(f"• <b>{r.ticker}</b> {r.quantidade:g} × {brl(px) if px else 'n/d'} = "
                      f"{brl(v) if px else 'n/d'} ({res}; médio {brl(r.preco_medio)})")
    var = f"{total / custo - 1:+.1%}".replace(".", ",") if custo else "n/d"
    return ("<b>Carteira</b>\n" + "\n".join(linhas) + f"\n\nTotal {brl(total)} · custo {brl(custo)} · {var}"
            "\n<i>Proventos, desempenho vs CDI/Ibov e status das teses: no resumo diário.</i>")


def processar(arm: Armazem, hoje: pd.Timestamp, precos_agora: dict[str, float] | None = None) -> int:
    """Lê as mensagens novas do bot, executa e responde. Devolve quantos comandos foram tratados."""
    est = arm.ler("telegram")
    offset = int(est["offset"].iloc[-1]) if len(est) else None
    try:
        upd = telegram.atualizacoes(offset)
    except Exception as e:  # noqa: BLE001
        print(f"Telegram getUpdates falhou: {e}")
        return 0
    if not upd:
        return 0
    c = ps.carregar(arm)
    mudou = False
    n = 0
    for u in upd:
        txt = (u["texto"] or "").strip()
        if not u["do_dono"] or not txt.startswith("/"):
            continue
        cmd, *args = txt.split()
        cmd = cmd.split("@")[0].lower()
        n += 1
        try:
            resp, alterou = _executar(cmd, args, txt, c, hoje, precos_agora or {})
        except Exception as e:  # noqa: BLE001 — erro de digitação não pode derrubar o vigia
            resp, alterou = f"Não entendi: {esc(e)}\nUse /ajuda.", False
        mudou |= alterou
        if resp:
            if resp.startswith("ARQUIVO:"):
                telegram.enviar_arquivo(resp[8:], "Carteira (backup). Guarde em lugar seguro.")
                Path(resp[8:]).unlink(missing_ok=True)
            else:
                telegram.enviar(resp)
    if mudou:
        ps.salvar(arm, c)
    arm.substituir("telegram", pd.DataFrame({"offset": [max(u["update_id"] for u in upd) + 1],
                                             "data_divulgacao": [hoje]}))
    return n


def _executar(cmd: str, args: list[str], txt: str, c: ps.Carteira, hoje: pd.Timestamp,
              precos: dict[str, float]) -> tuple[str, bool]:
    if cmd in ("/compra", "/venda"):
        r = _transacao(cmd[1:], args, c, hoje)
        return r, r.startswith("✅")
    if cmd == "/desfazer":
        if not c.transacoes:
            return "Nada para desfazer.", False
        x = c.transacoes.pop()
        return f"↩️ Desfeito: {x['tipo']} de {x['quantidade']:g} {x['ticker']} em {x['data']}.", True
    if cmd == "/tese":
        if len(args) < 2:
            return "Uso: /tese TICKER texto da tese", False
        t = args[0].upper()
        c.teses[t] = txt.split(None, 2)[2].strip()
        return f"✅ Tese de {t} salva.", True
    if cmd == "/gatilho":
        if len(args) < 2:
            return "Uso: /gatilho TICKER regra (ex.: roe < 15% por 2 trimestres)", False
        t, regra = args[0].upper(), txt.split(None, 2)[2].strip()
        g = gt.interpretar(regra)  # valida antes de salvar
        c.gatilhos.setdefault(t, []).append(regra)
        return f"✅ Gatilho de {t}: “{esc(regra)}” ({g.indicador or g.tipo}). Avaliado todo dia.", True
    if cmd == "/gatilhos":
        alvo = [args[0].upper()] if args else sorted(c.gatilhos)
        linhas = [f"<b>{t}</b>\n" + "\n".join(f"  {i + 1}. {esc(g)}" for i, g in enumerate(c.gatilhos.get(t, [])))
                  for t in alvo if c.gatilhos.get(t)]
        return ("\n".join(linhas) or "Nenhum gatilho. Use /gatilho TICKER regra."), False
    if cmd == "/apagar_gatilho":
        t, i = args[0].upper(), int(args[1]) - 1
        apagado = c.gatilhos.get(t, []).pop(i)
        return f"🗑️ Gatilho apagado de {t}: “{esc(apagado)}”.", True
    if cmd in ("/watch", "/unwatch"):
        t = args[0].upper()
        if cmd == "/watch" and t not in c.watchlist:
            c.watchlist.append(t)
        if cmd == "/unwatch" and t in c.watchlist:
            c.watchlist.remove(t)
        return f"👀 Watchlist: {', '.join(c.watchlist) or 'vazia'}.", True
    if cmd == "/carteira":
        if not precos:
            from vellus.fontes import yahoo

            for t in c.tickers():
                try:
                    precos[t] = float(yahoo.preco_agora(t)["preco"])
                except Exception:  # noqa: BLE001, S112
                    continue
        return resumo_carteira(c, precos), False
    if cmd == "/exportar":
        from dataclasses import asdict

        f = Path(tempfile.mkdtemp()) / f"carteira_{hoje:%Y-%m-%d}.json"
        f.write_text(json.dumps(asdict(c), ensure_ascii=False, indent=1))
        return f"ARQUIVO:{f}", False
    if cmd in ("/ajuda", "/start", "/help"):
        return "<b>Comandos</b>\n" + esc(__doc__.split("\n\n", 1)[1]), False
    return "Comando desconhecido. Use /ajuda.", False
