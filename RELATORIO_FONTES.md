# Relatório de fontes — 02/01/2027 03:46

Executado em: **GitHub Actions (Linux, runner GitHub Actions 1000000568)**. 13 de 20 fontes funcionando.

| | Fonte | Uso | Último dado | Atraso | Latência da fonte | Histórico desde | Linhas | Observação |
|---|---|---|---|---|---|---|---|---|
| ✅ | CVM · cadastro | universo, situação (RJ), controle, setor | 2026-11-19 | 44 d | diária | fotografia diária (sem histórico; o robô guarda as mudanças) | 2535 |  |
| ✅ | CVM · FCA (tickers) | ticker ↔ CNPJ | 2026-03-16 | 292 d | anual + alterações | — | 514 |  |
| ✅ | CVM · ITR | balanço, DRE, DFC; DT_RECEB e VERSAO · 96 reapresentações em 2026 | 2026-12-23 | 10 d | D+1 após a entrega | 2011 | 2025 |  |
| ✅ | CVM · DFP | balanço, DRE, DFC; DT_RECEB e VERSAO · 90 reapresentações em 2026 | 2026-11-19 | 44 d | D+1 após a entrega | 2010 | 767 |  |
| ✅ | CVM · DFP parecer | texto do auditor (ressalva/abstenção/ênfase) · tipos: Sem Ressalva | 2026-12-23 | 10 d | anual | — | 70 |  |
| ❌ | CVM · IPE (dados abertos) | histórico de fatos relevantes/comunicados | — | — | ≈1 dia (arquivo atualizado 1x/dia) | — | — | HTTP 404 |
| ✅ | CVM · RAD (consulta externa) | fatos relevantes em tempo quase real (vigia) · categorias: Assembleia, Fato Relevante, Comunicado ao Mercado, Reunião da Administração, Estatuto Social | 2026-12-31 19:42:00 | 2 d | minutos (traz a hora de entrega) | — | 21 |  |
| ❌ | CVM · FRE | governança, controle, remuneração | — | — | mensal (VLMO) / anual (FRE) | — | — | HTTP 404 |
| ❌ | CVM · VLMO | negociações de insiders | — | — | mensal (VLMO) / anual (FRE) | — | — | HTTP 404 |
| ✅ | BCB · SGS | CDI, Selic, IPCA, IGP-M, inadimplência e crédito do sistema · último dado: cdi_diario: 30/12/2026; cdi_anual: 30/12/2026; selic_meta: 02/01/2027; ipca_mensal: 01/11/2026; igpm_mensal: 01/12/2026; inadimplencia_total: 01/11/2026; inadimplencia_pf: 01/11/2026; inadimplencia_pj: 01/11/2026; credito_saldo_total: 01/11/2026 | 2027-01-02 | 0 d | diária (CDI/Selic) · mensal (IPCA, crédito) | CDI 1986, Selic 1999, inadimplência/crédito 2011 | 9 |  |
| ✅ | BCB · Focus | expectativas de Selic e IPCA | 2026-12-24 | 9 d | semanal (segunda-feira) | 2000 | 370 |  |
| ❌ | BCB · IF.data | Basileia, capital, DRE, crédito por estágio/modalidade | — | — | trimestral, ~60–90 dias após a data-base | — | — | HTTP 500 |
| ✅ | Tesouro · NTN-B | juro real (Ke) e spread DY − NTN-B · NTN-B mais longa (2060): 7.18% a.a. real | 2026-12-30 | 3 d | diária (D+0) | 2004-12-31 | 63819 |  |
| ✅ | B3 · COTAHIST | preço/volume oficiais (diário incremental + anual) · conferência ITUB4 30/12: fech. R$ 39.47 | 2026-12-30 | 3 d | D+0 (noite do pregão) | 1986 (arquivos anuais) | 1396 |  |
| ❌ | B3 · empresas listadas | classificação setorial, classes de ação, proventos oficiais | — | — | D+0 (proventos na aprovação) | — | — | HTTP 403 |
| ❌ | B3 · aluguel de ações | short interest | — | — | — | — | 0 | tabela de posições em aberto de aluguel não encontrada na API pública de arquivos da B3 (a API responde para outras tabelas, ex.: InstrumentsConsolidated). Short interest fica fora. |
| ✅ | Yahoo Finance | intradiário do vigia, reconciliação, Ibovespa · ITUB4 agora R$ 39.47; 157 proventos em 10 anos; Ibovespa ok (5 dias) | 2026-12-30 | 3 d | ~15 min (intradiário) | 2017-01-02 | 2489 |  |
| ✅ | Google News RSS | notícias por empresa (contexto) | 2027-01-01 10:16:23 | 1 d | minutos | só ~30 dias (o RSS não guarda histórico; o robô passa a acumular) | 47 |  |
| ✅ | ONS · transmissão | linhas por agente, entrada em operação, disponibilidade (≈ parcela variável) · maiores (km): AXIA NORDESTE 35,422, AXIA ENERGIA 20,945, ISA ENERGIA BRASIL 15,868, AXIA NORTE 15,355, AXIA SUL 13,889 · disponibilidade FT: 16 arquivos anuais | 2026-12-23 | 10 d | mensal | 1959-01-24 | 2355 |  |
| ❌ | ANEEL · dados abertos | RAP por concessão, reajustes, vencimentos, leilões | — | — | anual (reajuste em julho) | — | — | ConnectTimeout: HTTPSConnectionPool(host='dadosabertos.aneel.gov.br', port=443): Max retries exceeded with url: /api/3/action/package_se |

## O que já está guardado (branch `data`)

| Tabela | Linhas | Desde | Até |
|---|---|---|---|
| acionistas | 11,569 | 2016-12-14 | 2026-12-24 |
| acoes_b3 | 36 | 2026-12-06 | 2026-12-23 |
| acoes_emitidas | 1,038 | 2020-04-27 | 2026-11-26 |
| backtest_notas | 1,944 | 2019-06-28 | 2025-05-30 |
| cadastro_cvm | 2,558 | 2026-12-06 | 2026-12-31 |
| cotacoes | 1,733,589 | 2016-01-04 | 2026-12-30 |
| demonstracoes | 480,973 | 2016-03-31 | 2026-09-30 |
| documentos_cvm | 33,367 | 2016-03-30 | 2026-09-30 |
| eventos_acoes | 135 | 1987-02-27 | 2026-12-22 |
| eventos_hist | 36,263 | 2016-01-04 | 2026-12-24 |
| eventos_ipe | 42,477 | 2016-01-04 | 2026-12-24 |
| focus | 55,100 | 2016-01-04 | 2026-12-24 |
| ifdata | 148,642 | 2016-12-31 | 2026-09-30 |
| indicadores | 20,820 | 2026-12-06 | 2027-01-01 |
| indices | 2,500 | 2016-12-05 | 2026-12-30 |
| macro_sgs | 10,328 | 2016-01-01 | 2027-01-01 |
| notas | 540 | 2026-12-06 | 2027-01-01 |
| notas_fatores | 14,500 | 2026-12-06 | 2027-01-01 |
| ntnb | 63,579 | 2004-12-31 | 2026-12-04 |
| ons_linhas | 2,354 | 1959-01-24 | 2026-12-23 |
| pareceres | 732 | 2016-12-31 | 2025-12-31 |
| proventos | 6,704 | 1995-12-28 | 2026-12-30 |
| tesouro | 180,334 | 2004-12-31 | 2026-12-30 |
| tickers_cvm | 489 | 1968-05-02 | 2025-12-22 |
| universo | 1,660 | 2026-12-06 | 2026-12-31 |

## Última ingestão

- ❌ **B3 · cotações (COTAHIST)** (9.1 s): RuntimeError: anos sem cotação: 2027: HTTP 404 (os demais foram gravados: +0)
- ✅ **CVM · cadastro** (0.1 s): 2535 companhias; 0 mudanças registradas
- ❌ **Universo automático** (0.2 s): HTTP 403
- ✅ **CVM · ITR/DFP** (89.6 s): +0 linhas contábeis; 40 empresas desde 2016; 0 documentos novos no índice (4264 reapresentações no total, todas as empresas)
- ✅ **CVM · ações emitidas (composição do capital)** (0.6 s): +0 registros de quantidade de ações
- ✅ **CVM · histórico de tickers (FCA)** (0.8 s): +51 (histórico de códigos de negociação por empresa)
- ✅ **CVM · pareceres de auditoria** (1.9 s): +0; relatórios do auditor: Sem Ressalva: 357, Com Ressalva: 9
- ❌ **CVM · IPE (histórico)** (3.6 s): HTTP 404
- ❌ **BCB · IF.data** (8.0 s): HTTP 500
- ✅ **Universo · subgrupos e gravação** (0.0 s): universo não foi descoberto hoje (ver etapa acima)
- ✅ **BCB SGS/Focus + Tesouro NTN-B** (25.5 s): SGS +3; Focus +0; Tesouro +58
- ✅ **B3 · proventos** (0.6 s): +0 proventos; falhas: ['ABC BRASIL: HTTP 403', 'AFLUENTE T: HTTP 403', 'ALFA HOLDING: HTTP 403']
- ❌ **B3 · desdobramentos e grupamentos** (0.0 s): HTTP 403
- ❌ **B3 · quantidade de ações** (0.0 s): HTTP 403
- ✅ **CVM · acionistas (FRE)** (3.5 s): +0 posições acionárias (FRE)
- ✅ **Índices (Ibovespa)** (0.2 s): +0 dias do Ibovespa (Yahoo; índices setoriais são montados com as ações do universo)
- ✅ **ONS · linhas de transmissão** (0.8 s): +0 linhas de transmissão

## Universo descoberto

| Setor | Perfil | Ticker | Outras classes | Vol. 21d (R$ mi) | Empresa | Controle | % transm. (estim.) | Fora do ranking? |
|---|---|---|---|---|---|---|---|---|
| bancos | grande de varejo | ITUB4 | ITUB3 | 998.8 | ITAUUNIBANCO | PRIVADO |  |  |
| bancos | grande de varejo | BBDC4 | BBDC3 | 782.8 | BRADESCO | PRIVADO |  |  |
| bancos | público/estadual | BBAS3 |  | 609.9 | BRASIL | ESTATAL |  |  |
| bancos | grande de varejo | BPAC11 | BPAC3,BPAC5 | 577.8 | BTGP BANCO | PRIVADO |  |  |
| bancos | grande de varejo | SANB11 | SANB4,SANB3 | 63.6 | SANTANDER BR | ESTRANGEIRO HOLDING |  |  |
| bancos | público/estadual | BRSR6 | BRSR3,BRSR5 | 46.0 | BANRISUL | ESTATAL |  |  |
| bancos | médio/nicho | ABCB4 |  | 14.5 | ABC BRASIL | ESTRANGEIRO |  |  |
| bancos | médio/nicho | BMGB4 |  | 13.7 | BANCO BMG | PRIVADO |  |  |
| bancos | médio/nicho | PINE4 | PINE3 | 9.8 | PINE | PRIVADO |  |  |
| bancos | médio/nicho | BMEB4 | BMEB3 | 1.0 | MERCANTIL | PRIVADO |  |  |
| bancos | público/estadual | BAZA3 |  | 0.1 | AMAZONIA | ESTATAL |  |  |
| bancos | público/estadual | BEES3 | BEES4 | 0.1 | BANESTES | ESTATAL |  |  |
| bancos | público/estadual | BNBR3 |  | 0.0 | NORD BRASIL | ESTATAL |  |  |
| bancos | público/estadual | BGIP4 | BGIP3 | 0.0 | BANESE | ESTATAL |  |  |
| bancos | médio/nicho | BMIN4 | BMIN3 | 0.0 | MERC INVEST | PRIVADO |  |  |
| bancos | público/estadual | nan |  | 0.0 | BANPARA | ESTATAL |  | sem negócios recentes (deslistada ou ilíquida) |
| bancos | médio/nicho | nan |  | 0.0 | PARANA | PRIVADO |  | sem negócios recentes (deslistada ou ilíquida) |
| energia_outros |  | EQTL3 |  | 333.1 | EQUATORIAL | PRIVADO | 7% | energia sem transmissão relevante |
| energia_outros |  | ENEV3 |  | 217.8 | ENEVA | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | ENGI11 | ENGI4,ENGI3 | 195.9 | ENERGISA | PRIVADO | 18% | energia sem transmissão relevante |
| energia_outros |  | AURE3 |  | 32.0 | AUREN | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | LIGT3 |  | 8.3 | LIGHT S/A | PRIVADO | 4% | energia sem transmissão relevante |
| energia_outros |  | CLSC4 | CLSC3 | 1.6 | CELESC | ESTATAL | 10% | energia sem transmissão relevante |
| energia_outros |  | COCE5 | COCE3 | 0.2 | COELCE | PRIVADO | 12% | energia sem transmissão relevante |
| energia_outros |  | CEBR5 | CEBR3,CEBR6 | 0.1 | CEB | ESTATAL | 58% | energia sem transmissão relevante |
| energia_outros |  | EQPA3 |  | 0.1 | EQTL PARA | PRIVADO | 6% | energia sem transmissão relevante |
| energia_outros |  | RNEW3 | RNEW4 | 0.0 | RENOVA | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | CEEB3 | CEEB5 | 0.0 | COELBA | PRIVADO HOLDING | 10% | energia sem transmissão relevante |
| energia_outros |  | ENMT3 | ENMT4 | 0.0 | ENERGISA MT | PRIVADO | 9% | energia sem transmissão relevante |
| energia_outros |  | GEPA4 | GEPA3 | 0.0 | GER PARANAP | PRIVADO |  | energia sem transmissão relevante |
| energia_outros |  | EKTR4 |  | 0.0 | ELEKTRO | PRIVADO | 6% | energia sem transmissão relevante |
| energia_outros |  | REDE3 |  | 0.0 | REDE ENERGIA | PRIVADO | 7% | energia sem transmissão relevante |
| energia_outros |  | CBEE3 |  | 0.0 | AMPLA ENERG | ESTRANGEIRO | 5% | energia sem transmissão relevante |
| energia_outros |  | CEED3 |  | 0.0 | CEEE-D | ESTATAL | 14% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | ENERGISAMRIO | PRIVADO | 3% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | FOZDORIOCLAR | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | ENERSUL | PRIVADO | 6% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | SERENA GER | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | SERENA | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | ELETROPAULO | PRIVADO | 8% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | ESCELSA | PRIVADO | 6% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | EBE | PRIVADO | 8% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | CONTOUR | ESTRANGEIRO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | EQTLMARANHAO | PRIVADO | 5% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | ASSURUA | PRIVADO HOLDING | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | AESOPERACOES | PRIVADO HOLDING | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | ENERGIPE | PRIVADO | 5% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | TERP GLBL BR | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | TERM. PE III | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | FGENERGIA | PRIVADO HOLDING | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | CELGPAR | ESTATAL HOLDING | 28% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | NORTEENERGIA | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | PAUL F LUZ | PRIVADO | 10% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | CEEE-G | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | CPFL PIRATIN | PRIVADO | 9% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | LIGHT | PRIVADO HOLDING | 4% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | CELPE | PRIVADO HOLDING | 6% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | COMERC PAR | PRIVADO | 5% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | COSERN | PRIVADO | 6% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | AES SUL | PRIVADO | 8% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | COPELSA | ESTATAL HOLDING | 3% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | HELIO | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | CPFL RENOVAV | PRIVADO | 1% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | PROMAN | PRIVADO | 0% | energia sem transmissão relevante |
| holding_banco | holding de banco | ITSA4 | ITSA3 | 289.9 | ITAUSA | PRIVADO |  |  |
| holding_banco | holding de banco | BRBI11 |  | 4.2 | BR PARTNERS | PRIVADO |  |  |
| holding_banco | holding de banco | RPAD5 | RPAD3 | 0.0 | ALFA HOLDING | PRIVADO HOLDING |  |  |
| transmissao | misto | AXIA3 | AXIA7 | 596.9 | AXIA ENERGIA | ESTATAL | 35% |  |
| transmissao | misto | CPLE3 |  | 254.8 | COPEL | ESTATAL HOLDING | 22% |  |
| transmissao | misto | CMIG4 | CMIG3 | 198.9 | CEMIG | ESTATAL | 25% |  |
| transmissao | pure play | ISAE4 | ISAE3 | 186.7 | ISA ENERGIA | PRIVADO HOLDING | 90% |  |
| transmissao | misto | EGIE3 |  | 82.4 | ENGIE BRASIL | PRIVADO | 20% |  |
| transmissao | misto | CPFE3 |  | 71.9 | CPFL ENERGIA | PRIVADO HOLDING | 17% |  |
| transmissao | pure play | TAEE11 | TAEE4,TAEE3 | 64.2 | TAESA | PRIVADO | 92% |  |
| transmissao | misto | ALUP11 | ALUP4,ALUP3 | 50.3 | ALUPAR | PRIVADO | 74% |  |
| transmissao | pure play | AFLT3 |  | 0.0 | AFLUENTE T | PRIVADO HOLDING | 89% |  |
| transmissao | misto | nan |  | 0.0 | AXIA NORTE | PRIVADO | 33% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | misto | nan |  | 0.0 | AXIASUL | PRIVADO | 62% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | pure play | nan |  | 0.0 | ARGOTRANSVII | PRIVADO HOLDING | 94% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | pure play | nan |  | 0.0 | ARGOVITRANS | PRIVADO HOLDING | 95% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | pure play | nan |  | 0.0 | ARGOVTRANS | PRIVADO HOLDING | 95% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | misto | nan |  | 0.0 | CEMIG GT | ESTATAL | 40% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | misto | nan |  | 0.0 | CEMIG DIST | ESTATAL | 16% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | misto | nan |  | 0.0 | NEOENERGIA | PRIVADO | 24% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | pure play | nan |  | 0.0 | NORTEBR | PRIVADO | 92% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | pure play | nan |  | 0.0 | CEEE-T | ESTATAL | 89% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | pure play | nan |  | 0.0 | CACHOEIRA | PRIVADO HOLDING | 84% | sem negócios recentes (deslistada ou ilíquida) |
