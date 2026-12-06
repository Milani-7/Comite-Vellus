"""Relatório da Fase 1: quais fontes funcionam, latência, histórico disponível (no armazém)."""

from __future__ import annotations

import datetime as dt
import json
import os
import platform
from pathlib import Path

from vellus.armazenamento.armazem import Armazem
from vellus.config import PASTA_DADOS, RAIZ
from vellus.fontes import b3, bcb, cvm, energia, noticias, tesouro, yahoo
from vellus.fontes.base import Verificacao


def verificar_todas() -> list[Verificacao]:
    out: list[Verificacao] = []
    for mod in (cvm, bcb, tesouro, b3, yahoo, noticias, energia):
        out += mod.verificar()
    return out


def _onde() -> str:
    if os.environ.get("GITHUB_ACTIONS"):
        return f"GitHub Actions ({os.environ.get('RUNNER_OS', '')}, runner {os.environ.get('RUNNER_NAME', '')})"
    return f"máquina local ({platform.node()})"


def escrever(verifs: list[Verificacao], destino: Path | None = None) -> Path:
    destino = destino or RAIZ / "docs" / "RELATORIO_FONTES.md"
    ok = sum(v.ok for v in verifs)
    li = [
        f"# Relatório de fontes — {dt.datetime.now():%d/%m/%Y %H:%M}",
        "",
        f"Executado em: **{_onde()}**. {ok} de {len(verifs)} fontes funcionando.",
        "",
        "| | Fonte | Uso | Último dado | Atraso | Latência da fonte | Histórico desde | Linhas | Observação |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for v in verifs:
        atraso = f"{v.atraso_dias:.0f} d" if v.atraso_dias is not None else "—"
        obs = (v.detalhe or "").replace("|", "/")
        li.append(
            f"| {'✅' if v.ok else '❌'} | {v.fonte} | {v.uso.replace('|', '/')} | {v.ultimo_dado or '—'} | "
            f"{atraso} | {v.latencia} | {v.historico_desde or '—'} | {v.linhas if v.linhas is not None else '—'}"
            f" | {obs} |"
        )
    arm = Armazem()
    if any(arm.pasta.glob("*.parquet")):
        li += [
            "",
            "## O que já está guardado (branch `data`)",
            "",
            "| Tabela | Linhas | Desde | Até |",
            "|---|---|---|---|",
        ]
        datas = {
            "cotacoes": "data",
            "demonstracoes": "dt_refer",
            "documentos_cvm": "dt_refer",
            "ifdata": "data_base",
            "macro_sgs": "data",
            "focus": "data_divulgacao",
            "ntnb": "data",
            "proventos": "data_com",
            "eventos_ipe": "data_divulgacao",
            "pareceres": "dt_refer",
            "universo": "data_universo",
            "cadastro_cvm": "data_divulgacao",
            "ons_linhas": "entrada_operacao",
        }
        for arq in sorted(arm.pasta.glob("*.parquet")):
            col = datas.get(arq.stem, "data_divulgacao")
            r = arm.sql(f"select count(*) n, min({col}) i, max({col}) f from {arq.stem}")
            li.append(f"| {arq.stem} | {r['n'][0]:,} | {str(r['i'][0])[:10]} | {str(r['f'][0])[:10]} |")
        ing = PASTA_DADOS / "estado" / "ultima_ingestao.json"
        if ing.exists():
            li += ["", "## Última ingestão", ""]
            for e in json.loads(ing.read_text())["etapas"]:
                li.append(f"- {'✅' if e['ok'] else '❌'} **{e['etapa']}** ({e['s']} s): {e['detalhe']}")
        if arm.existe("universo"):
            u = arm.sql("select * from universo where data_universo = (select max(data_universo) from universo)")
            li += [
                "",
                "## Universo descoberto",
                "",
                "| Setor | Perfil | Ticker | Outras classes | Vol. 21d (R$ mi) | Empresa | Controle | % transm. "
                "(estim.) | Fora do ranking? |",
                "|---|---|---|---|---|---|---|---|---|",
            ]
            for _, r in u.sort_values(["setor", "vol_21d"], ascending=[True, False]).iterrows():
                pct = (
                    f"{r['pct_transmissao']:.0%}"
                    if r.get("pct_transmissao") == r.get("pct_transmissao") and r.get("pct_transmissao") is not None
                    else ""
                )
                li.append(
                    f"| {r['setor']} | {r['perfil']} | {r['ticker'] or '—'} | {r['outras_classes']} | "
                    f"{(r['vol_21d'] or 0) / 1e6:,.1f} | {r['nome_pregao']} | {r['controle']} | {pct} | "
                    f"{r['motivo_fora']} |"
                )
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("\n".join(li) + "\n", encoding="utf-8")
    (PASTA_DADOS / "estado").mkdir(parents=True, exist_ok=True)
    (PASTA_DADOS / "estado" / "verificacao_fontes.json").write_text(
        json.dumps([v.como_dict() for v in verifs], ensure_ascii=False, indent=1, default=str)
    )
    return destino
