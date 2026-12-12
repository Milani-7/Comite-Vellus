# Relatório de fontes — 12/12/2026 12:31

Executado em: **GitHub Actions (Linux, runner GitHub Actions 1000000456)**. 17 de 20 fontes funcionando.

| | Fonte | Uso | Último dado | Atraso | Latência da fonte | Histórico desde | Linhas | Observação |
|---|---|---|---|---|---|---|---|---|
| ✅ | CVM · cadastro | universo, situação (RJ), controle, setor | 2026-11-19 | 23 d | diária | fotografia diária (sem histórico; o robô guarda as mudanças) | 2535 |  |
| ✅ | CVM · FCA (tickers) | ticker ↔ CNPJ | 2026-03-16 | 271 d | anual + alterações | — | 514 |  |
| ✅ | CVM · ITR | balanço, DRE, DFC; DT_RECEB e VERSAO · 96 reapresentações em 2026 | 2026-12-04 | 8 d | D+1 após a entrega | 2011 | 2012 |  |
| ✅ | CVM · DFP | balanço, DRE, DFC; DT_RECEB e VERSAO · 90 reapresentações em 2026 | 2026-11-19 | 23 d | D+1 após a entrega | 2010 | 765 |  |
| ✅ | CVM · DFP parecer | texto do auditor (ressalva/abstenção/ênfase) · tipos: Sem Ressalva, Negativa de Opinião, Com Ressalva, Adverso | 2026-11-19 | 23 d | anual | — | 3787 |  |
| ✅ | CVM · IPE (dados abertos) | histórico de fatos relevantes/comunicados | 2026-12-05 | 7 d | ≈1 dia (arquivo atualizado 1x/dia) | 2003 | 42885 |  |
| ✅ | CVM · RAD (consulta externa) | fatos relevantes em tempo quase real (vigia) · categorias: Assembleia | 2026-12-12 08:57:00 | 0 d | minutos (traz a hora de entrega) | — | 4 |  |
| ✅ | CVM · FRE | governança, controle, remuneração | 2026-12-04 | 8 d | mensal (VLMO) / anual (FRE) | — | 2641 |  |
| ✅ | CVM · VLMO | negociações de insiders | 2026-12-05 | 7 d | mensal (VLMO) / anual (FRE) | — | 4642 |  |
| ❌ | BCB · SGS | CDI, Selic, IPCA, IGP-M, inadimplência e crédito do sistema | — | — | diária (CDI/Selic) · mensal (IPCA, crédito) | — | — | JSONDecodeError: Expecting value: line 1 column 1 (char 0) |
| ✅ | BCB · Focus | expectativas de Selic e IPCA | 2026-12-04 | 8 d | semanal (segunda-feira) | 2000 | 370 |  |
| ❌ | BCB · IF.data | Basileia, capital, DRE, crédito por estágio/modalidade | — | — | trimestral, ~60–90 dias após a data-base | — | — | HTTP 500 |
| ✅ | Tesouro · NTN-B | juro real (Ke) e spread DY − NTN-B · NTN-B mais longa (2060): 7.19% a.a. real | 2026-12-11 | 1 d | diária (D+0) | 2004-12-31 | 63654 |  |
| ✅ | B3 · COTAHIST | preço/volume oficiais (diário incremental + anual) · conferência ITUB4 11/12: fech. R$ 38.80 | 2026-12-11 | 1 d | D+0 (noite do pregão) | 1986 (arquivos anuais) | 1417 |  |
| ✅ | B3 · empresas listadas | classificação setorial, classes de ação, proventos oficiais · Itaú: 'Financeiro / Intermediários Financeiros / Bancos', classes ['ITUB3', 'ITUB4'] | 2026-05-28 | 198 d | D+0 (proventos na aprovação) | 1995-12-28 | 962 |  |
| ❌ | B3 · aluguel de ações | short interest | — | — | — | — | 0 | tabela de posições em aberto de aluguel não encontrada na API pública de arquivos da B3 (a API responde para outras tabelas, ex.: InstrumentsConsolidated). Short interest fica fora. |
| ✅ | Yahoo Finance | intradiário do vigia, reconciliação, Ibovespa · ITUB4 agora R$ 38.80; 158 proventos em 10 anos; Ibovespa ok (5 dias) | 2026-12-11 | 1 d | ~15 min (intradiário) | 2016-12-12 | 2492 |  |
| ✅ | Google News RSS | notícias por empresa (contexto) | 2026-12-12 08:56:03 | 0 d | minutos | só ~30 dias (o RSS não guarda histórico; o robô passa a acumular) | 49 |  |
| ✅ | ONS · transmissão | linhas por agente, entrada em operação, disponibilidade (≈ parcela variável) · maiores (km): AXIA NORDESTE 35,370, AXIA ENERGIA 20,945, ISA ENERGIA BRASIL 15,868, AXIA NORTE 15,355, AXIA SUL 13,889 · disponibilidade FT: 16 arquivos anuais | 2026-12-08 | 4 d | mensal | 1959-01-24 | 2350 |  |
| ✅ | ANEEL · dados abertos | RAP por concessão, reajustes, vencimentos, leilões | — | — | anual (reajuste em julho) | — | 1 |  |

## O que já está guardado (branch `data`)

| Tabela | Linhas | Desde | Até |
|---|---|---|---|
| acionistas | 10,620 | 2016-12-14 | 2026-12-04 |
| acoes_b3 | 35 | 2026-12-06 | 2026-12-10 |
| acoes_emitidas | 1,038 | 2020-04-27 | 2026-11-26 |
| cadastro_cvm | 2,545 | 2026-12-06 | 2026-12-11 |
| cotacoes | 1,726,496 | 2016-01-04 | 2026-12-10 |
| demonstracoes | 480,973 | 2016-03-31 | 2026-09-30 |
| documentos_cvm | 33,346 | 2016-03-30 | 2026-09-30 |
| eventos_acoes | 134 | 1987-02-27 | 2026-11-26 |
| eventos_hist | 36,039 | 2016-01-04 | 2026-12-04 |
| eventos_ipe | 42,232 | 2016-01-04 | 2026-12-04 |
| focus | 54,820 | 2016-01-04 | 2026-12-04 |
| ifdata | 143,967 | 2016-12-31 | 2026-06-30 |
| indicadores | 5,205 | 2026-12-06 | 2026-12-11 |
| indices | 2,488 | 2016-12-05 | 2026-12-10 |
| macro_sgs | 10,270 | 2016-01-01 | 2026-12-11 |
| notas | 135 | 2026-12-06 | 2026-12-11 |
| notas_fatores | 3,625 | 2026-12-06 | 2026-12-11 |
| ntnb | 63,579 | 2004-12-31 | 2026-12-04 |
| ons_linhas | 2,348 | 1959-01-24 | 2026-12-08 |
| pareceres | 732 | 2016-12-31 | 2025-12-31 |
| proventos | 6,677 | 1995-12-28 | 2026-11-30 |
| tesouro | 179,638 | 2004-12-31 | 2026-12-10 |
| tickers_cvm | 438 | 1968-05-02 | 2025-12-22 |
| universo | 440 | 2026-12-06 | 2026-12-11 |

## Última ingestão

- ✅ **B3 · cotações (COTAHIST)** (168.0 s): +582 linhas; total 1,726,496 (2559 tickers) de 04/01/2016 a 10/12/2026
- ✅ **CVM · cadastro** (0.1 s): 2535 companhias; 7 mudanças registradas
- ✅ **Universo automático** (37.7 s): 27 empresas no universo: bancos/grande de varejo: 4; bancos/médio/nicho: 5; bancos/público/estadual: 6; holding_banco/holding de banco: 3; transmissao/misto: 6; transmissao/pure play: 3
- ✅ **CVM · ITR/DFP** (108.1 s): +0 linhas contábeis; 40 empresas desde 2016; 0 documentos novos no índice (4259 reapresentações no total, todas as empresas)
- ✅ **CVM · ações emitidas (composição do capital)** (0.6 s): +0 registros de quantidade de ações
- ✅ **CVM · histórico de tickers (FCA)** (1.0 s): +0 (histórico de códigos de negociação por empresa)
- ✅ **CVM · pareceres de auditoria** (2.0 s): +0; relatórios do auditor: Sem Ressalva: 357, Com Ressalva: 9
- ✅ **CVM · IPE (histórico)** (4.2 s): +0 documentos IPE do universo
- ✅ **BCB · IF.data** (83.8 s): +0 linhas; 17 bancos, data-base 201612 a 202606
- ✅ **Universo · subgrupos e gravação** (0.0 s): 88 linhas gravadas
- ✅ **BCB SGS/Focus + Tesouro NTN-B** (43.7 s): SGS +6; Focus +0; Tesouro +58
- ✅ **B3 · proventos** (21.9 s): +0 proventos
- ✅ **B3 · desdobramentos e grupamentos** (10.2 s): +0 desdobramentos/grupamentos/bonificações
- ✅ **B3 · quantidade de ações** (14.6 s): +0 (quantidade atual de ações pela B3)
- ✅ **CVM · acionistas (FRE)** (8.0 s): +0 posições acionárias (FRE)
- ✅ **Índices (Ibovespa)** (0.2 s): +1 dias do Ibovespa (Yahoo; índices setoriais são montados com as ações do universo)
- ✅ **ONS · linhas de transmissão** (0.2 s): +1 linhas de transmissão

## Universo descoberto

| Setor | Perfil | Ticker | Outras classes | Vol. 21d (R$ mi) | Empresa | Controle | % transm. (estim.) | Fora do ranking? |
|---|---|---|---|---|---|---|---|---|
| bancos | grande de varejo | ITUB4 | ITUB3 | 1,116.4 | ITAUUNIBANCO | PRIVADO |  |  |
| bancos | público/estadual | BBAS3 |  | 956.5 | BRASIL | ESTATAL |  |  |
| bancos | grande de varejo | BPAC11 | BPAC3,BPAC5 | 906.1 | BTGP BANCO | PRIVADO |  |  |
| bancos | grande de varejo | BBDC4 | BBDC3 | 891.3 | BRADESCO | PRIVADO |  |  |
| bancos | grande de varejo | SANB11 | SANB4,SANB3 | 104.4 | SANTANDER BR | ESTRANGEIRO HOLDING |  |  |
| bancos | público/estadual | BRSR6 | BRSR3,BRSR5 | 32.6 | BANRISUL | ESTATAL |  |  |
| bancos | médio/nicho | ABCB4 |  | 16.0 | ABC BRASIL | ESTRANGEIRO |  |  |
| bancos | médio/nicho | PINE4 | PINE3 | 12.5 | PINE | PRIVADO |  |  |
| bancos | médio/nicho | BMGB4 |  | 8.7 | BANCO BMG | PRIVADO |  |  |
| bancos | médio/nicho | BMEB4 | BMEB3 | 0.9 | MERCANTIL | PRIVADO |  |  |
| bancos | público/estadual | BAZA3 |  | 0.3 | AMAZONIA | ESTATAL |  |  |
| bancos | público/estadual | BEES3 | BEES4 | 0.1 | BANESTES | ESTATAL |  |  |
| bancos | público/estadual | BGIP4 |  | 0.0 | BANESE | ESTATAL |  |  |
| bancos | público/estadual | BNBR3 |  | 0.0 | NORD BRASIL | ESTATAL |  |  |
| bancos | médio/nicho | BMIN4 | BMIN3 | 0.0 | MERC INVEST | PRIVADO |  |  |
| bancos | público/estadual | nan |  | 0.0 | BANPARA | ESTATAL |  | sem negócios recentes (deslistada ou ilíquida) |
| bancos | médio/nicho | nan |  | 0.0 | PARANA | PRIVADO |  | sem negócios recentes (deslistada ou ilíquida) |
| energia_outros |  | EQTL3 |  | 534.4 | EQUATORIAL | PRIVADO | 7% | energia sem transmissão relevante |
| energia_outros |  | ENEV3 |  | 311.7 | ENEVA | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | ENGI11 | ENGI4,ENGI3 | 246.5 | ENERGISA | PRIVADO | 18% | energia sem transmissão relevante |
| energia_outros |  | AURE3 |  | 47.9 | AUREN | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | LIGT3 |  | 13.7 | LIGHT S/A | PRIVADO | 4% | energia sem transmissão relevante |
| energia_outros |  | CLSC4 | CLSC3 | 2.9 | CELESC | ESTATAL | 10% | energia sem transmissão relevante |
| energia_outros |  | COCE5 | COCE3 | 0.2 | COELCE | PRIVADO | 12% | energia sem transmissão relevante |
| energia_outros |  | EQPA3 | EQPA5,EQPA7 | 0.1 | EQTL PARA | PRIVADO | 6% | energia sem transmissão relevante |
| energia_outros |  | CEBR5 | CEBR3,CEBR6 | 0.1 | CEB | ESTATAL | 58% | energia sem transmissão relevante |
| energia_outros |  | RNEW3 | RNEW4 | 0.1 | RENOVA | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | ENMT3 | ENMT4 | 0.0 | ENERGISA MT | PRIVADO | 9% | energia sem transmissão relevante |
| energia_outros |  | CEEB3 | CEEB5 | 0.0 | COELBA | PRIVADO HOLDING | 10% | energia sem transmissão relevante |
| energia_outros |  | EKTR4 |  | 0.0 | ELEKTRO | PRIVADO | 6% | energia sem transmissão relevante |
| energia_outros |  | GEPA4 | GEPA3 | 0.0 | GER PARANAP | PRIVADO |  | energia sem transmissão relevante |
| energia_outros |  | REDE3 |  | 0.0 | REDE ENERGIA | PRIVADO | 7% | energia sem transmissão relevante |
| energia_outros |  | CBEE3 |  | 0.0 | AMPLA ENERG | ESTRANGEIRO | 5% | energia sem transmissão relevante |
| energia_outros |  | CEED3 |  | 0.0 | CEEE-D | ESTATAL | 14% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | FOZDORIOCLAR | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | ENERGISAMRIO | PRIVADO | 3% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | ENERSUL | PRIVADO | 6% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | SERENA GER | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | SERENA | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | ENERGIPE | PRIVADO | 5% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | ELETROPAULO | PRIVADO | 8% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | ESCELSA | PRIVADO | 6% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | EBE | PRIVADO | 8% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | CONTOUR | ESTRANGEIRO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | EQTLMARANHAO | PRIVADO | 5% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | ASSURUA | PRIVADO HOLDING | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | AESOPERACOES | PRIVADO HOLDING | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | TERP GLBL BR | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | FGENERGIA | PRIVADO HOLDING | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | TERM. PE III | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | EMAE | ESTATAL | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | NORTEENERGIA | PRIVADO | 0% | energia sem transmissão relevante |
| energia_outros |  | nan |  | 0.0 | CELGPAR | ESTATAL HOLDING | 28% | energia sem transmissão relevante |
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
| holding_banco | holding de banco | ITSA4 | ITSA3 | 316.1 | ITAUSA | PRIVADO |  |  |
| holding_banco | holding de banco | BRBI11 |  | 6.0 | BR PARTNERS | PRIVADO |  |  |
| holding_banco | holding de banco | RPAD5 | RPAD3,RPAD6 | 0.0 | ALFA HOLDING | PRIVADO HOLDING |  |  |
| transmissao | misto | AXIA3 | AXIA7 | 650.5 | AXIA ENERGIA | ESTATAL | 35% |  |
| transmissao | misto | CPLE3 |  | 346.2 | COPEL | ESTATAL HOLDING | 22% |  |
| transmissao | pure play | ISAE4 | ISAE3 | 244.7 | ISA ENERGIA | PRIVADO HOLDING | 90% |  |
| transmissao | misto | CMIG4 | CMIG3 | 166.1 | CEMIG | ESTATAL | 25% |  |
| transmissao | pure play | TAEE11 | TAEE4,TAEE3 | 91.4 | TAESA | PRIVADO | 92% |  |
| transmissao | misto | CPFE3 |  | 82.2 | CPFL ENERGIA | PRIVADO HOLDING | 17% |  |
| transmissao | misto | EGIE3 |  | 75.9 | ENGIE BRASIL | PRIVADO | 20% |  |
| transmissao | misto | ALUP11 | ALUP4,ALUP3 | 45.4 | ALUPAR | PRIVADO | 74% |  |
| transmissao | pure play | AFLT3 |  | 0.0 | AFLUENTE T | PRIVADO HOLDING | 89% |  |
| transmissao | misto | nan |  | 0.0 | AXIASUL | PRIVADO | 62% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | misto | nan |  | 0.0 | AXIA NORTE | PRIVADO | 33% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | pure play | nan |  | 0.0 | ARGOTRANSVII | PRIVADO HOLDING | 94% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | pure play | nan |  | 0.0 | ARGOVITRANS | PRIVADO HOLDING | 95% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | pure play | nan |  | 0.0 | ARGOVTRANS | PRIVADO HOLDING | 95% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | misto | nan |  | 0.0 | CEMIG GT | ESTATAL | 40% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | misto | nan |  | 0.0 | CEMIG DIST | ESTATAL | 16% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | misto | nan |  | 0.0 | NEOENERGIA | PRIVADO | 24% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | pure play | nan |  | 0.0 | NORTEBR | PRIVADO | 92% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | pure play | nan |  | 0.0 | CEEE-T | ESTATAL | 89% | sem negócios recentes (deslistada ou ilíquida) |
| transmissao | pure play | nan |  | 0.0 | CACHOEIRA | PRIVADO HOLDING | 84% | sem negócios recentes (deslistada ou ilíquida) |
