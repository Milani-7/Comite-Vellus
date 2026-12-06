# Comitê Vellus v2 — Plano de arquitetura (para revisão antes da Fase 1)

> Status: **aprovado com as decisões de 06/12/2026** (seção 0). Fase 1 entregue: ver `docs/RELATORIO_FONTES.md`.
>
> Proposta original abaixo. Nada do robô atual foi apagado. O robô v1 continua rodando
> até o v2 estar validado (troca na Fase 6). O bot do Telegram é o mesmo: os
> segredos `TELEGRAM_TOKEN` e `TELEGRAM_CHAT_ID` já existentes são reaproveitados
> (não precisa criar `TELEGRAM_BOT_TOKEN`).

---

## 0. Decisões do dono (06/12/2026)

| # | Decisão | Consequência no projeto |
|---|---|---|
| D1 | ANEEL: só soluções **gratuitas** | Testar no runner do GitHub (workflow `Vellus v2 · dados`). Se bloquear: transmissão por DFP (ativo de contrato) + **ONS** (linhas por dono, disponibilidade). Nota com confiança reduzida e sem RAP por concessão. |
| D2 | Repositório **público** (sem limite de minutos) | Carteira e movimentações **nunca** em texto aberto: guardadas criptografadas (Fase 5). Antes de abrir, o workflow de comandos do v1 é desligado (ele grava a carteira em CSV aberto). |
| D3 | **Sem dashboard** | Saídas: Telegram (diário, alertas, semanal) + **Excel** com indicadores e decomposição das notas. |
| D4 | Carteira **automática** pelo Telegram | `/compra`, `/venda`, `/tese`, `/gatilho` → posição e valor em R$ calculados pelo robô, proventos creditados sozinhos pela data-com oficial da B3. |
| D5 | Custo zero | Preço oficial B3 (COTAHIST) + Yahoo (intradiário/reconciliação). brapi exige cadastro → fora. |
| D6 | Sem LLM pago | Eventos classificados por **regras** (categoria/espécie da CVM + palavras-chave), resumo = assunto declarado pela empresa à CVM + link. Nenhum número inferido. |

## 1. Checagem prévia das fontes (feita em 06/12/2026, antes de qualquer código)

Testei cada fonte com uma requisição real. Isto ainda **não** é o relatório da
Fase 1 (que vai medir histórico disponível e schema completo de cada uma), mas já
muda a arquitetura em três pontos (ANEEL, latência do IPE e Pages).

| Fonte | Resultado | Latência observada | Observação |
|---|---|---|---|
| CVM cadastro / DFP / ITR | ✅ 200 | diária | ITR/DFP trazem `DT_RECEB` (data de entrega) e `VERSAO` → point-in-time e reapresentação são viáveis |
| CVM IPE (dados abertos) | ✅ 200 | **~1 dia** (arquivo atualizado 1x/dia, ~07h; em 06/12 o último item era de 05/12) | serve para histórico, **não** para alerta imediato |
| **CVM RAD – consulta externa** (`frmConsultaExternaCVM.aspx/ListarDocumentos`) | ✅ 200, JSON | **minutos** (traz hora de entrega, ex.: 04/12 00:36) | **fonte proposta para o vigia em tempo real**. Não é API documentada: é o endpoint usado pelo próprio site da CVM (risco de mudar sem aviso) |
| CVM FRE / VLMO | ✅ 200 (diretórios) | anual / mensal | schema detalhado na Fase 1 |
| BCB IF.data (rest + Olinda) | ✅ 200 | trimestral, ~90 dias após a data-base | já corrigido no v1 (Basileia de 16/18 bancos). Sem data de publicação → ver premissa P4 |
| BCB SGS (CDI, Selic, IPCA…) | ✅ 200 | diária | — |
| BCB Focus (Olinda Expectativas) | ✅ 200 | semanal (segunda) | — |
| Tesouro Transparente – taxas TD | ✅ 200 (14 MB) | diária, com `Data Base` | NTN-B (Tesouro IPCA+) por vencimento |
| B3 COTAHIST anual | ✅ 200 (36 MB, lento) | — | baixar 1x e guardar em cache |
| B3 COTAHIST diário (`COTAHIST_Dddmmaaaa.ZIP`) | ✅ 200 (400 KB) | D+0 noite | entrada incremental diária, leve |
| Yahoo (chart) / brapi.dev | ✅ 200 | intradiário (~15 min atraso) | preço intradiário do vigia + reconciliação |
| B3 lista de empresas listadas | ✅ 200 JSON | — | classificação setorial B3 |
| B3 aluguel (`arquivos.b3.com.br/tabelas`) | ⚠️ devolve página web (SPA) | — | precisa achar a chamada de dados por trás; se não achar, short interest fica de fora |
| Google News RSS | ✅ 200 | minutos | — |
| **ANEEL Dados Abertos** | ❌ **conexão derrubada** (daqui); `www.aneel.gov.br` → 403 | — | provável bloqueio de IP estrangeiro. **Os runners do GitHub também ficam nos EUA.** Ver decisão D1 |
| Anthropic API | ✅ responde (401 sem chave) | — | precisa do segredo `ANTHROPIC_API_KEY` |

---

## 2. Premissas que assumi

- **P1. Bot e segredos:** mantenho `TELEGRAM_TOKEN`/`TELEGRAM_CHAT_ID`. Novos segredos: `ANTHROPIC_API_KEY` (opcional) e `CARTEIRA_YAML`.
- **P2. Migração sem apagão:** o v2 nasce numa pasta `vellus/` nova; o v1 continua agendado até a Fase 6. O que funciona do v1 (IF.data corrigido, CVM, Telegram) é reaproveitado e reescrito tipado.
- **P3. Point-in-time:** CVM usa `DT_RECEB` (e a versão vigente *naquela data*). Preço usa a data do pregão. Tesouro usa `Data Base`. Focus usa a data da pesquisa.
- **P4. IF.data não tem data de publicação.** Assumo disponibilidade = data-base + 90 dias (configurável) para o histórico; daqui em diante, registro a data em que o robô viu o dado pela 1ª vez.
- **P5. Resolução CMN 4.966:** marco a quebra em 01/01/2025. Indicadores de crédito (inadimplência, PDD, estágios) ganham a flag `regime_contabil` e o z-score histórico só usa dados do mesmo regime; com menos de 8 trimestres pós-quebra, a confiança dessas comparações cai para "baixa".
- **P6. Transmissão:** visão regulatória (RAP) depende da ANEEL (ver D1). Sem ANEEL, uso apenas DFP/ITR (receita de operação e manutenção + remuneração do ativo de contrato) e marco a nota com confiança "baixa".
- **P7. Universo:** bancos = setor CVM "Bancos" + classificação B3 "Financeiro/Intermediários Financeiros/Bancos", situação ativa, com ação negociada. Transmissão = setor CVM "Energia Elétrica" + segmento B3 de energia, filtrado por ter receita de transmissão (RAP na ANEEL ou conta de ativo de contrato de concessão na DFP).
- **P8. Holdings de banco** (ex.: holdings que só detêm participação em banco) são identificadas por terem PL quase todo em investimento em controlada financeira; ficam num grupo separado, com o desconto de holding calculado à parte.
- **P9. Subgrupos de bancos:** por regra no YAML: estatal (controle estatal no cadastro/FRE), grande (ativo total ≥ R$ 500 bi no IF.data), demais = médio/nicho.
- **P10. Retorno implícito e hurdle:** CDI líquido usa alíquota de IR de 15% (horizonte > 2 anos). JCP líquido de 15% de IR na fonte. Tudo configurável.
- **P11. LLM:** só classifica e resume texto. Modelo barato (Haiku). Orçamento de US$ 5/mês com corte automático. Sem chave, eventos entram sem classificação e com materialidade por regra simples (palavras-chave + tipo de documento).
- **P12. Ruff + pytest + mypy**, gerenciador `uv`.

---

## 3. Estrutura de pastas

```
Comite-Vellus/
├── config/
│   ├── vellus.yaml              # regras, pesos, limites, horários (seção 6 deste doc)
│   └── setores/
│       ├── bancos.yaml          # indicadores e pesos do setor
│       └── transmissao.yaml
├── vellus/                      # pacote Python (código tipado)
│   ├── fontes/                  # 1 módulo por fonte; cada um tem verificar() + baixar()
│   │   ├── base.py              # interface Fonte, retry, cache, staleness, registro de saúde
│   │   ├── cvm_cadastro.py  cvm_dfp_itr.py  cvm_ipe.py  cvm_rad.py
│   │   ├── cvm_fre.py  cvm_vlmo.py
│   │   ├── bcb_ifdata.py  bcb_sgs.py  bcb_focus.py
│   │   ├── tesouro.py  aneel.py
│   │   ├── b3_cotahist.py  b3_listados.py  b3_aluguel.py
│   │   ├── yahoo.py  brapi.py  noticias_rss.py
│   ├── armazenamento/           # DuckDB + Parquet, gravação point-in-time
│   │   ├── banco.py             # conexão, views, “as_of(data)”
│   │   └── esquemas.py          # validação pandera de cada tabela
│   ├── universo/                # descoberta automática, classes de ação, subgrupos
│   ├── indicadores/
│   │   ├── leituras.py          # nível, tendência, 2ª derivada, z-score MAD, percentil
│   │   ├── mercado.py  macro.py
│   │   └── setores/
│   │       ├── base.py          # interface Setor (adicionar setor = novo arquivo aqui + YAML)
│   │       ├── bancos.py
│   │       └── transmissao.py
│   ├── pontuacao/               # filtros, pilares, quadrantes, hurdle, confiança, histerese
│   ├── eventos/                 # IPE/RAD, PDF→texto, notícias, dedup, LLM, calendário
│   ├── carteira/                # leitura do secret, gatilhos, status, trocas, performance
│   ├── saidas/                  # telegram.py, dashboard/, dossie.py, relatorio_semanal.py
│   ├── backtest/
│   └── cli.py                   # vellus diario | vigia | semanal | verificar-fontes | backtest
├── tests/                       # unitários + fixtures de casos reais calculados à mão
├── .github/workflows/           # diario.yml, vigia.yml, semanal.yml
├── docs/                        # este plano, relatório de fontes, README de setores
├── pyproject.toml  uv.lock
└── README.md
```

Branch `data` (separado do código, só dados):
```
data/
├── bruto/<fonte>/<data_coleta>.parquet     # o que a fonte devolveu, sem tratar
├── tratado/*.parquet                       # tabelas validadas, com data_divulgacao
├── estado/vistos.json                      # IDs de eventos já alertados, histerese, fila noturna
└── historico/notas.parquet                 # nota diária por ativo, decomposta por fator
```
O DuckDB é só o motor de consulta sobre os Parquet (o arquivo `.duckdb` não é versionado: é recriado a cada rodada, o que evita conflitos de merge).

---

## 4. Fluxo de dados

```
            ┌───────────── fontes/ (verificar → baixar → validar pandera) ─────────────┐
            │  falha / atraso / dado absurdo  →  saude  →  Telegram "🩺 saúde do robô"  │
            └──────────────────────────────┬──────────────────────────────────────────┘
                                           ▼
                 armazenamento (Parquet point-in-time, chave: entidade + data_divulgacao)
                                           ▼
                 universo (bancos, transmissão, classe mais líquida, subgrupos, pure play)
                                           ▼
     indicadores (nível · tendência · 2ª derivada · z-score histórico · percentil pares) + regime macro
                                           ▼
     pontuação: filtros → 6 pilares (pesos por setor × regime) → nota 0-100 + decomposição
                → quadrante (valor × momento) → hurdle CDI líq. → confiança → histerese
                                           ▼
     carteira (gatilhos de tese, 🔴🟡🟢, trocas, limites, correlação, performance)
                                           ▼
     saídas: Telegram diário · alerta imediato · semanal · dashboard · dossiê JSON/MD
```

O **vigia** usa só um atalho: `cvm_rad` + `noticias_rss` + preço intradiário da carteira → compara com `estado/vistos.json` → LLM só nos itens novos → alerta agrupado (fila noturna para alertas não 🔴).

---

## 5. Execução no GitHub Actions e consumo de minutos

O repositório é **privado**: o plano gratuito dá **2.000 min/mês**, e o GitHub **arredonda cada execução para cima, em minutos inteiros**. Cron é em UTC (Brasília = UTC−3) e costuma atrasar de 5 a 20 minutos em horários cheios.

| Workflow | Frequência pedida | Execuções/mês | Min/execução | Min/mês |
|---|---|---|---|---|
| Vigia — dias úteis | 30 em 30 min, 7h–22h | 31 × 22 = 682 | 1–2 | 682–1.364 |
| Vigia — fim de semana | 2 em 2 h | 12 × 8–9 ≈ 104 | 1–2 | 104–208 |
| Diário | 19h30, dias úteis | 22 | ~8 (incremental) | ~176 |
| Semanal | sábado | 4–5 | ~15 | ~70 |
| v1 (até a troca) | comandos de hora em hora + comitê 6/6 h | ~520 | 1–6 | ~800 |
| **Total v2** | | | | **≈ 1.030 a 1.820** |

O v2 sozinho fica **no limite** (no pior caso passa de 90% da cota) e, enquanto o v1 estiver junto, **estoura**. Ver decisão D2. Vou medir o tempo real de cada workflow na Fase 1 e atualizar esta tabela.

---

## 6. YAML de configuração — valores padrão propostos

```yaml
# config/vellus.yaml
geral:
  fuso: America/Sao_Paulo
  setores_ativos: [bancos, transmissao]   # adicionar "seguradoras" aqui + config/setores/seguradoras.yaml

horarios:                      # em horário de Brasília; o workflow converte para UTC
  diario: "19:30"              # dias úteis
  semanal: "sab 09:00"
  vigia_util: {inicio: "07:00", fim: "22:00", a_cada_min: 30}
  vigia_fim_semana: {a_cada_min: 120}
  silencio: {inicio: "23:00", fim: "07:00"}   # alertas não 🔴 esperam até o fim

fundo:
  meta: cdi_liquido
  horizonte_anos: [3, 5]
  n_acoes: 6
  peso_max_acao: 0.25
  peso_max_setor: 0.60
  drift_max: 0.05              # desvio de peso que gera alerta
  ir_cdi: 0.15
  ir_jcp: 0.15
  margem_seguranca_hurdle: 0.02  # retorno implícito > CDI líq. + 2 p.p.

dados:
  reconciliacao_preco_max: 0.01      # 1% de divergência entre fontes
  reconciliacao_provento_max: 0.02
  ifdata_atraso_dias: 90             # premissa P4
  quebra_4966: "2025-01-01"
  janela_historica_anos: 10
  staleness_dias:                    # acima disso, alerta de fonte atrasada
    cotacao: 1
    sgs: 3
    focus: 8
    tesouro: 3
    ipe: 2
    rad: 1
    itr_dfp: 120
    ifdata: 200
  limites_absurdos:
    roe: [-1.0, 1.0]
    pvp: [0.0, 20.0]
    dy: [0.0, 0.5]

universo:
  liquidez_min_21d: 2_000_000        # R$/dia
  pure_play_transmissao: 0.80
  peso_confianca_misto: 0.7
  incluir_bdrs_comparacao: false
  subgrupos_bancos:
    grande_ativo_min: 500_000_000_000
  penalidade_estatal: 5              # pontos (0-100) no pilar Risco

macro:
  regimes:
    juros: {janela_meses: 6, limiar_pp: 0.5}    # subindo / no pico / caindo
    credito: {janela_meses: 6, limiar_pp: 0.3}  # deteriorando / estável / melhorando
  ke_premio: 0.05                    # Ke = NTN-B longa + IPCA esperado + prêmio
  g_perpetuo_real: 0.0
  roe_sustentavel_haircut: 0.10      # usa ROE médio 5a × (1 − 10%)

pontuacao:
  winsorizar: [0.05, 0.95]
  mistura_relativo_historico: [0.6, 0.4]   # percentil nos pares × z-score próprio
  minimo_pares: 4
  quadrante_limiar: 50               # nota do pilar acima = barato / melhorando
  histerese: {entrar: 3, sair: 3, top_n: 10}
  alerta_variacao_nota: 10           # pontos em 1 dia → "o que mudou?"
  confianca:
    alta: 0.85                       # cobertura de dados mínima
    media: 0.65
  pesos_por_setor:
    bancos:      {valor: 0.20, qualidade: 0.25, momento: 0.15, dividendo: 0.20, risco: 0.15, eventos: 0.05}
    transmissao: {valor: 0.25, qualidade: 0.15, momento: 0.10, dividendo: 0.25, risco: 0.20, eventos: 0.05}
  ajustes_por_regime:                # somados aos pesos e renormalizados
    juros_caindo:          {transmissao: {valor: +0.05}}
    credito_deteriorando:  {bancos: {qualidade: +0.10, momento: -0.05}}

filtros:
  basileia_folga_pp: 0.015           # mínimo regulatório + colchões + 1,5 p.p.
  excluir_parecer: [ressalva, abstencao, adverso]
  excluir_enfase_palavras: [continuidade operacional]
  reapresentacao_quarentena_dias: 30

eventos:
  llm:
    modelo: claude-haiku-5-5
    orcamento_mensal_usd: 5
  materialidade_alerta_carteira: 3
  materialidade_alerta_fora: 4
  queda_intradiaria_alerta: 0.05
  dedup_similaridade: 0.85

carteira:
  troca:
    margem_nota: 10
    rodadas_seguidas: 5
    corretagem: 0.0
    isencao_ir_mensal: 20_000
    ir_ganho: 0.15
  correlacao_alerta: 0.80

saidas:
  dossie_top_n: 5
  dashboard: a_definir               # ver decisão D3
```

Exemplo de `CARTEIRA_YAML` (vai no segredo, nunca no repositório):
```yaml
posicoes:
  - ticker: XXXX4
    quantidade: 1000
    preco_medio: 32.10
    entrada: 2026-03-15
    tese: "Banco de nicho com ROE alto e payout crescente."
    gatilhos:
      - "roe_recorrente < 0.15 por 2 trimestres"
      - "estagio3_pct > 0.06"
      - "corte_dividendo"
      - "mudanca_controle"
watchlist: [AAAA3, BBBB11]
```
Os gatilhos são uma mini-linguagem `indicador operador valor [por N trimestres]` avaliada por código; nada é interpretado por LLM.

---

## 7. Decisões que dependem de você

**D1. Dados da ANEEL (RAP).** O portal não aceitou conexão a partir daqui, e os runners do GitHub também ficam fora do Brasil.
- a) Na Fase 1, testo de dentro do GitHub Actions. Se funcionar, ótimo.
- b) Se não funcionar: runner próprio no Brasil (um PC/Raspberry seu ou uma VPS brasileira de ~R$ 20–30/mês) só para o download da ANEEL, 1x por semana.
- c) Sem ANEEL: transmissão só com DFP/ITR (nota com confiança “baixa”, sem RAP por concessão, sem duration da receita nem TIR implícita).

**D2. Minutos do GitHub Actions.** *(decidido: público)*
- a) Repositório **público** → minutos ilimitados. Código e dados de empresas ficam visíveis; a carteira continua secreta, mas notas e alertas gravados no branch `data` ficariam públicos.
- b) Privado e vigia mais espaçado: 30 em 30 min só das 8h às 20h nos dias úteis e de 4 em 4 h no fim de semana (≈ 900–1.300 min/mês).
- c) Privado + plano GitHub Pro (US$ 4/mês, 3.000 min).
- Em qualquer caso: desligar o workflow de comandos do v1 e ler os comandos do Telegram dentro do vigia.

**D3. Dashboard.** GitHub Pages em repositório privado exige plano pago, e Pages é sempre público na internet.
- a) Cloudflare Pages + Cloudflare Access (grátis, privado com login por e-mail) — **recomendado**.
- b) GitHub Pro + Pages com link difícil de adivinhar (continua público tecnicamente).
- c) HTML como artefato do Actions (privado, mas ruim no celular: precisa baixar o zip).

**D4. Comandos do Telegram (`/compra`, `/venda`).** No v2 a carteira vem do segredo `CARTEIRA_YAML`. O robô não consegue editar um segredo sozinho. Opções: (a) você edita o segredo no GitHub quando comprar/vender; (b) mantenho os comandos e guardo as movimentações criptografadas no branch `data` (chave em segredo), e o YAML do segredo fica só com teses e gatilhos.

**D5. Preço oficial.** COTAHIST (B3) como fonte principal, Yahoo/brapi para intradiário e reconciliação. brapi gratuito tem limite de requisições; ok para 6–40 papéis. Confirma que não quer nenhuma fonte paga?

**D6. LLM.** Confirma Anthropic (Haiku) com teto de US$ 5/mês? Sem a chave, o robô funciona com classificação por regras.

---

## 8. Plano das fases (cada uma termina com uma parada para revisão)

1. **Dados:** `verificar-fontes` (relatório: funciona? schema? histórico desde quando? latência?), ingestão point-in-time, universo automático, branch `data`. Entrega: `docs/RELATORIO_FONTES.md`.
2. **Indicadores** dos dois setores + macro/regime, com testes e 2–3 casos calculados à mão.
3. **Motor de pontuação.**
4. **Eventos e notícias.**
5. **Carteira e alertas.**
6. **Telegram, dashboard, workflows, backtest** e desligamento do v1.

---

## 9. Como ficou (Fases 1–6 entregues em 06/12/2026)

```
vellus/
  fontes/            CVM (cadastro, DFP/ITR, IPE, RAD, FRE), B3, BCB (SGS, Focus, IF.data), Tesouro, Yahoo, Google News
  armazenamento/     Armazém point-in-time (Parquet + DuckDB). Tabelas do vigia vão para o branch `vigia`.
  universo/          descoberta automática dos bancos, holdings e transmissoras
  indicadores/       macro, bancos, contábil (CVM), preços/proventos, cálculo do dia, Excel, dicionário
  pontuacao/motor.py pilares, quadrantes, filtros, histerese, explicações, "o que mudou"
  eventos/           classificador por regras, coleta (RAD/IPE/notícias), alertas, calendário, análise de resultados,
                     vigia (30 min)
  carteira/          cofre (cifra), posições, gatilhos em português, comandos do Telegram, monitor diário
  saidas/            Telegram, mensagens (diária e semanal), dossiê (JSON + Markdown)
  rodada.py          comitê diário e relatório de sábado
  backtest.py        backtest point-in-time incremental
config/vellus.yaml   todas as regras · config/eventos.yaml  regras de classificação de eventos
```

Fluxo:

- **Diário** (`Vellus v2 · comitê`, 20h47):
  1. ingestão;
  2. verificação das fontes;
  3. IPE classificado (`eventos_hist`);
  4. indicadores e notas;
  5. resultados ITR/DFP entregues (`analises_resultado`);
  6. calendário;
  7. monitor da carteira;
  8. Excel público e dossiês;
  9. Telegram (mensagem e Excel com carteira);
  10. branch `data`.
- **Vigia** (`Vellus v2 · vigia`, 30 min):
  1. comandos do Telegram;
  2. CVM RAD (PDF dos fatos relevantes);
  3. Google News;
  4. queda intradiária da carteira;
  5. saúde;
  6. alertas (uma mensagem, silêncio 23h–7h, nunca repete);
  7. branch `vigia`.
- **Sábado**: rodada do dia útil anterior, relatório da semana, backtest (+24 meses por semana), `docs/BACKTEST.md`.

Desvios do plano original, por decisão do dono: sem LLM (regras), sem dashboard (Telegram e Excel), carteira pelo
Telegram e cifrada (o repositório ficou público).
