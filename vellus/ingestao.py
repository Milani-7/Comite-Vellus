"""Ingestão: baixa cada fonte e grava no armazém point-in-time (branch `data`). Incremental e tolerante a falhas:
uma fonte quebrada vira registro de saúde, não derruba as outras."""

from __future__ import annotations

import datetime as dt
import json
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field

import pandas as pd

from vellus.armazenamento.armazem import Armazem
from vellus.config import PASTA_DADOS, carregar
from vellus.fontes import b3, bcb, cvm, energia, tesouro, yahoo
from vellus.fontes.base import resumir_erro
from vellus.universo import descoberta


@dataclass
class Saude:
    etapas: list[dict] = field(default_factory=list)

    def rodar(self, nome: str, func: Callable[[], str]) -> None:
        t0 = time.time()
        try:
            detalhe = func()
            self.etapas.append({"etapa": nome, "ok": True, "detalhe": detalhe, "s": round(time.time() - t0, 1)})
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            seg = round(time.time() - t0, 1)
            self.etapas.append({"etapa": nome, "ok": False, "detalhe": resumir_erro(e), "s": seg})
        ult = self.etapas[-1]
        print(f"[{'OK' if ult['ok'] else 'FALHA'}] {nome}: {ult['detalhe']} ({ult['s']}s)", flush=True)


def ingerir(anos: int | None = None) -> Saude:
    cfg = carregar()
    anos = anos or cfg["dados"]["historico_anos"]
    hoje = dt.date.today()
    arm, saude = Armazem(), Saude()
    estado: dict = {}

    # 1. Cotações (COTAHIST): todas as ações em lote padrão, inclusive deslistadas (sem viés de sobrevivência)
    def cotacoes() -> str:
        ja = arm.sql("select year(max(data)) a, count(*) n from cotacoes") if arm.existe("cotacoes") else None
        primeiro = hoje.year - anos if ja is None or not ja["n"].iloc[0] else int(ja["a"].iloc[0])
        novas, falhas = 0, []
        for ano in range(primeiro, hoje.year + 1):
            try:
                df = b3.cotahist_ano(ano)
            except Exception as e:  # noqa: BLE001 — um ano ruim não derruba os outros
                falhas.append(f"{ano}: {resumir_erro(e)}")
                continue
            df = df[df["codbdi"].isin(["02", "12", "96"])]  # lote padrão, fundos/units, fracionário não
            novas += arm.gravar("cotacoes", df, ["ticker", "data"])
        # complementa com os arquivos diários (o anual pode estar 1 dia atrás)
        for i in range(5, -1, -1):
            d = hoje - dt.timedelta(days=i)
            if d.weekday() < 5:
                df = b3.cotahist_dia(d)
                novas += arm.gravar(
                    "cotacoes", df[df["codbdi"].isin(["02", "12", "96"])] if len(df) else df, ["ticker", "data"]
                )
        if falhas:
            raise RuntimeError(f"anos sem cotação: {'; '.join(falhas)} (os demais foram gravados: +{novas})")
        tot = arm.sql("select count(*) n, min(data) i, max(data) f, count(distinct ticker) t from cotacoes")
        return (
            f"+{novas} linhas; total {tot['n'][0]:,} ({tot['t'][0]} tickers) de {tot['i'][0]:%d/%m/%Y} "
            f"a {tot['f'][0]:%d/%m/%Y}"
        )

    saude.rodar("B3 · cotações (COTAHIST)", cotacoes)

    # 2. Cadastro CVM (fotografia; só mudanças entram)
    def cadastro() -> str:
        cad = cvm.cadastro()
        cad["data_divulgacao"] = pd.Timestamp(hoje)
        n = arm.gravar(
            "cadastro_cvm", cad, ["cnpj", "situacao", "situacao_emissor", "setor_cvm", "controle", "auditor"]
        )
        return f"{len(cad)} companhias; {n} mudanças registradas"

    saude.rodar("CVM · cadastro", cadastro)

    # 3. Universo
    def universo() -> str:
        cot = arm.sql(
            "select ticker, data, volume from cotacoes where data >= ?", [pd.Timestamp(hoje - dt.timedelta(days=120))]
        )
        ativos = {}
        if arm.existe("ifdata"):
            a = arm.sql("""select cnpj, valor from ifdata where relatorio='1' and coluna='Ativo Total'
                           qualify row_number() over (partition by cnpj order by data_base desc) = 1""")
            ativos = dict(zip(a["cnpj"], a["valor"], strict=False))
        if cot["data"].nunique() < 40:
            raise RuntimeError(f"só {cot['data'].nunique()} pregões nas cotações: universo não é confiável hoje")
        uni = descoberta.descobrir(cot, ativos)
        dentro = (uni["motivo_fora"] == "") & uni["setor"].isin(["bancos", "transmissao"])
        if dentro.sum() < 10:
            raise RuntimeError(f"universo com só {dentro.sum()} empresas: algo está errado nas fontes")
        estado["universo"] = uni
        dentro = uni[uni["motivo_fora"] == ""]
        cont = dentro.groupby(["setor", "perfil"]).size().to_dict()
        return f"{len(dentro)} empresas no universo: " + "; ".join(f"{s}/{p}: {n}" for (s, p), n in cont.items())

    saude.rodar("Universo automático", universo)
    uni = estado.get("universo")
    if uni is None:  # sem universo não há o que detalhar; usa o último salvo
        ult = arm.ler("universo")
        uni = ult[ult["data_universo"] == ult["data_universo"].max()] if len(ult) else pd.DataFrame()
    alvo = uni[uni["setor"].isin(["bancos", "holding_banco", "transmissao"])] if len(uni) else uni
    cnpjs = set(alvo["cnpj"]) if len(alvo) else set()

    # 4. Demonstrações (ITR + DFP, todas as versões) e índice de documentos
    def demonstracoes() -> str:
        novas = docs = 0
        for ano in range(hoje.year - anos, hoje.year + 1):
            for tipo in ("ITR", "DFP"):
                try:
                    idx = cvm.indice_documentos(tipo, ano)
                except Exception as e:  # noqa: BLE001
                    if "404" in resumir_erro(e):
                        continue
                    raise
                docs += arm.gravar("documentos_cvm", idx, ["cnpj", "tipo", "dt_refer", "versao"])
                df = cvm.demonstracoes(tipo, ano, cnpjs)
                if len(df):
                    df = df[df["ordem"] == "atual"]
                    novas += arm.gravar(
                        "demonstracoes",
                        df,
                        ["cnpj", "tipo", "dt_refer", "versao", "demonstrativo", "conta", "dt_ini", "dt_fim"],
                    )
        r = arm.sql("select count(*) n, count(distinct cnpj) c, min(dt_refer) i from demonstracoes")
        reap = arm.sql("select count(*) n from documentos_cvm where versao > 1")["n"][0]
        return (
            f"+{novas} linhas contábeis; {r['c'][0]} empresas desde {r['i'][0]:%Y}; {docs} documentos novos "
            f"no índice ({reap} reapresentações no total, todas as empresas)"
        )

    saude.rodar("CVM · ITR/DFP", demonstracoes)

    def acoes() -> str:
        n = 0
        for ano in range(hoje.year - anos, hoje.year + 1):
            for tipo in ("ITR", "DFP"):
                try:
                    n += arm.gravar("acoes_emitidas", cvm.acoes_emitidas(tipo, ano, cnpjs),
                                    ["cnpj", "tipo", "dt_refer", "versao"])
                except Exception as e:  # noqa: BLE001
                    if "404" not in resumir_erro(e):
                        raise
        return f"+{n} registros de quantidade de ações"

    saude.rodar("CVM · ações emitidas (composição do capital)", acoes)

    def tickers_hist() -> str:
        n = 0
        for ano in range(hoje.year - anos, hoje.year + 1):
            vm = cvm.valores_mobiliarios(ano)
            vm = vm[vm["cnpj"].isin(cnpjs)].assign(ano_fca=ano)
            vm["data_divulgacao"] = vm["inicio_negociacao"].fillna(pd.Timestamp(ano, 1, 1))
            n += arm.gravar("tickers_cvm", vm, ["ticker", "cnpj", "ano_fca"])
        return f"+{n} (histórico de códigos de negociação por empresa)"

    saude.rodar("CVM · histórico de tickers (FCA)", tickers_hist)

    def pareceres() -> str:
        n = 0
        for ano in range(hoje.year - anos, hoje.year):
            try:
                chave = ["cnpj", "dt_refer", "versao", "tipo_relatorio"]
                n += arm.gravar("pareceres", cvm.pareceres(ano, cnpjs), chave)
            except Exception as e:  # noqa: BLE001
                if "404" not in resumir_erro(e):
                    raise
        t = arm.sql("""select tipo_relatorio, count(*) n from pareceres
                       where tipo_relatorio is not null group by 1 order by 2 desc""")
        tipos = ", ".join(f"{a}: {b}" for a, b in zip(t.iloc[:, 0], t["n"], strict=False))
        return f"+{n}; relatórios do auditor: {tipos}"

    saude.rodar("CVM · pareceres de auditoria", pareceres)

    def eventos() -> str:
        n = 0
        for ano in range(hoje.year - anos, hoje.year + 1):
            df = cvm.ipe(ano)
            n += arm.gravar("eventos_ipe", df[df["cnpj"].isin(cnpjs)], ["protocolo", "versao"])
        return f"+{n} documentos IPE do universo"

    saude.rodar("CVM · IPE (histórico)", eventos)

    # 5. Banco Central
    def ifdata() -> str:
        bancos = sorted(uni.loc[uni["setor"].isin(["bancos", "holding_banco"]), "cnpj"]) if len(uni) else []
        ja = set(arm.sql("select distinct periodo from ifdata")["periodo"]) if arm.existe("ifdata") else set()
        recentes = set(bcb.trimestres(2))  # os 2 últimos sempre de novo (podem sair/ser revisados)
        periodos = [p for p in bcb.trimestres(anos * 4) if p not in ja or p in recentes]
        df = bcb.coletar_bancos(bancos, periodos)
        # relatórios 2 (ativo: estoque de provisão) e 3 (passivo: depósitos) entraram na Fase 2
        ja23 = set(arm.sql("select distinct periodo from ifdata where relatorio='2'")["periodo"]) \
            if arm.existe("ifdata") else set()
        faltam = [p for p in bcb.trimestres(anos * 4) if p not in ja23 or p in recentes]
        if faltam:
            df = pd.concat([df, bcb.coletar_bancos(bancos, faltam, ("2", "3"))], ignore_index=True)
        n = arm.gravar("ifdata", df, ["cnpj", "periodo", "relatorio", "grupo", "coluna", "valor"])
        r = arm.sql("select count(distinct cnpj) b, min(periodo) i, max(periodo) f from ifdata")
        return f"+{n} linhas; {r['b'][0]} bancos, data-base {r['i'][0]} a {r['f'][0]}"

    saude.rodar("BCB · IF.data", ifdata)

    def gravar_universo() -> str:
        u = estado.get("universo")
        if u is None:
            return "universo não foi descoberto hoje (ver etapa acima)"
        if arm.existe("ifdata"):
            a = arm.sql("""select cnpj, valor from ifdata where relatorio='1' and coluna='Ativo Total'
                           qualify row_number() over (partition by cnpj order by data_base desc) = 1""")
            ativos = dict(zip(a["cnpj"], a["valor"], strict=False))
            banc = u["setor"].isin(["bancos", "holding_banco"])
            u.loc[banc, "perfil"] = u[banc].apply(
                lambda r: descoberta.subgrupo_banco(r, ativos.get(r["cnpj"]), cfg), axis=1)
        # o universo do dia é refeito por inteiro (uma rodada ruim mais cedo não pode prevalecer)
        u = u.assign(outras_classes=u["outras_classes"].map(",".join),
                     coletado_em=pd.Timestamp(dt.datetime.now(dt.UTC).replace(tzinfo=None)))
        antigo = arm.ler("universo")
        if len(antigo):
            antigo = antigo[antigo["data_universo"] != u["data_universo"].iloc[0]]
        arm.substituir("universo", pd.concat([antigo, u], ignore_index=True))
        return f"{len(u)} linhas gravadas"

    saude.rodar("Universo · subgrupos e gravação", gravar_universo)

    def macro() -> str:
        sg = bcb.sgs_tabela(cfg["dados"]["sgs"], dt.date(hoje.year - anos, 1, 1))
        n = arm.gravar("macro_sgs", sg, ["serie", "data", "valor"])
        fo = bcb.focus(("Selic", "IPCA", "IGP-M", "PIB Total"), dt.date(hoje.year - anos, 1, 1))
        m = arm.gravar("focus", fo, ["indicador", "ano_referencia", "data_divulgacao"])
        tt = tesouro.taxas(somente_ntnb=False)  # NTN-B + prefixados (inclinação da curva)
        k = arm.gravar("tesouro", tt, ["titulo", "vencimento", "data"])
        return f"SGS +{n}; Focus +{m}; Tesouro +{k}"

    saude.rodar("BCB SGS/Focus + Tesouro NTN-B", macro)

    # 6. Proventos oficiais da B3
    def proventos() -> str:
        n, falhas = 0, []
        for nome in sorted(set(alvo["nome_pregao"])) if len(alvo) else []:
            try:
                n += arm.gravar(
                    "proventos", b3.proventos(nome), ["nome_pregao", "classe", "tipo", "data_com", "valor_por_acao"]
                )
            except Exception as e:  # noqa: BLE001
                falhas.append(f"{nome}: {resumir_erro(e)}")
        return f"+{n} proventos" + (f"; falhas: {falhas[:3]}" if falhas else "")

    saude.rodar("B3 · proventos", proventos)

    def eventos_acoes() -> str:
        n = 0
        for emissor in sorted(set(alvo["emissor"])) if len(alvo) else []:
            n += arm.gravar("eventos_acoes", b3.eventos_acoes(emissor), ["isin", "tipo", "data_com", "fator"])
        return f"+{n} desdobramentos/grupamentos/bonificações"

    saude.rodar("B3 · desdobramentos e grupamentos", eventos_acoes)

    def acoes_b3() -> str:
        linhas = [b3.acoes_b3(e) for e in sorted(set(alvo["emissor"]))] if len(alvo) else []
        df = pd.DataFrame([x for x in linhas if x]).assign(data=pd.Timestamp(hoje), data_divulgacao=pd.Timestamp(hoje))
        n = arm.gravar("acoes_b3", df, ["emissor", "total", "on", "pn"])
        return f"+{n} (quantidade atual de ações pela B3)"

    saude.rodar("B3 · quantidade de ações", acoes_b3)

    def fre() -> str:
        n = 0
        for ano in range(hoje.year - anos, hoje.year + 1):
            try:
                n += arm.gravar("acionistas", cvm.posicao_acionaria(ano, cnpjs),
                                ["cnpj", "dt_refer", "versao", "id_acionista"])
            except Exception as e:  # noqa: BLE001
                if "404" not in resumir_erro(e):
                    raise
        return f"+{n} posições acionárias (FRE)"

    saude.rodar("CVM · acionistas (FRE)", fre)

    def indices() -> str:
        df, _ = yahoo.historico("^BVSP", f"{anos}y")
        df = df.reset_index().rename(columns={"index": "data"})
        df["data"] = pd.to_datetime(df.iloc[:, 0]).dt.tz_localize(None).dt.normalize()
        df = df.assign(indice="IBOV", data_divulgacao=df["data"])[["indice", "data", "fechamento", "data_divulgacao"]]
        n = arm.gravar("indices", df, ["indice", "data"])
        return f"+{n} dias do Ibovespa (Yahoo; índices setoriais são montados com as ações do universo)"

    saude.rodar("Índices (Ibovespa)", indices)

    def ons() -> str:
        df = energia.ons_linhas()
        n = arm.gravar("ons_linhas", df, ["codigo", "entrada_operacao"])
        return f"+{n} linhas de transmissão"

    saude.rodar("ONS · linhas de transmissão", ons)

    (PASTA_DADOS / "estado").mkdir(parents=True, exist_ok=True)
    (PASTA_DADOS / "estado" / "ultima_ingestao.json").write_text(
        json.dumps(
            {"quando": dt.datetime.now().isoformat(timespec="seconds"), "etapas": saude.etapas},
            ensure_ascii=False,
            indent=1,
        )
    )
    return saude
