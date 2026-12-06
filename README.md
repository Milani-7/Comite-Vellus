# Comitê Vellus v2

Robô que ranqueia **bancos** e **transmissoras de energia** da B3, acompanha a **sua carteira** e avisa pelo
**Telegram**. Roda sozinho no GitHub Actions, sem custo, sem LLM e sem nenhum número inventado: todo número vem de uma
fonte oficial e pode ser conferido no Excel.

O robô **só recomenda e explica**. Ele não envia ordens e não acessa a corretora.

---

## O que você recebe

| Quando | O quê |
|---|---|
| **Dias úteis, ~20h47** (depois que a B3 publica as cotações do dia) | **Comitê diário**: regime de juros e crédito, situação da carteira (🟢/🟡/🔴 por ação, resultado do mês vs CDI líquido e Ibovespa), gatilhos de tese atingidos, top do ranking, o que mudou nas notas, resultados trimestrais divulgados no dia, eventos e agenda dos próximos 7 dias. **Excel completo em anexo.** |
| **A qualquer hora** (vigia a cada 30 min, das 7h às 22h em dias úteis; a cada 2h no fim de semana) | **Alerta imediato**: fato relevante material, anúncio ou corte de dividendo, queda forte de uma ação sua, falha de fonte. Entre 23h e 7h só os 🔴 saem na hora; o resto espera as 7h. Vários alertas viram uma mensagem só. |
| **Sábado, ~9h17** | **Relatório da semana**: ranking completo, quem subiu e quem caiu, armadilhas de valor, carteira na semana e no ano, saúde dos dados e backtest. |

Exemplo do diário:

```
Comitê Vellus — 07/12
Regime: juros caindo (Selic 13,75%) | crédito deteriorando
Carteira: 🟢4 🟡1 🔴1 | mês: +1,2% vs CDI líq. +0,9% · Ibov +0,4%

🔴 BBAS3 — gatilho “roe < 15%” atingido (hoje 8,3%)
🟡 TAEE11 — quadrante: EVITAR

Top oportunidades (nota | conf. | quadrante)
1. PINE4 57 | alta | barato+melhorando | bate CDI ✅
2. CMIG4 56 | alta | barato+melhorando
```

---

## Carteira: tudo pelo Telegram

Mande para o mesmo bot de sempre. O vigia lê os comandos a cada execução e responde em até ~30 minutos.

| Comando | Exemplo |
|---|---|
| `/compra TICKER QTD PREÇO [DD/MM/AAAA] [CUSTOS]` | `/compra ITUB4 100 34,50` |
| `/venda TICKER QTD PREÇO [DD/MM/AAAA] [CUSTOS]` | `/venda TAEE11 50 39,10 05/12/2026` |
| `/desfazer` | apaga a última transação |
| `/tese TICKER texto` | `/tese ITUB4 Banco mais rentável, ROE > 20% com capital sobrando` |
| `/gatilho TICKER regra` | `/gatilho ITUB4 roe < 15% por 2 trimestres` |
| `/gatilhos [TICKER]` | lista os gatilhos |
| `/apagar_gatilho TICKER N` | apaga o gatilho nº N |
| `/watch TICKER` · `/unwatch TICKER` | watchlist (recebe alertas de materialidade ≥ 4) |
| `/carteira` | posições, valor em R$ e resultado |
| `/exportar` | manda a carteira em JSON (backup) |
| `/ajuda` | lista os comandos |

O preço médio, a posição e os **proventos recebidos** são calculados sozinhos, a partir das transações e dos
proventos oficiais da B3 (desdobramentos e bonificações ajustados).

### Gatilhos de tese (como escrever)

Uma regra por gatilho, em português:

- `<indicador> <comparação> <número>[%|x|pp] [por N trimestres]`
  - `roe < 15% por 2 trimestres` · `npl > 6%` · `estágio 3 > 6%` · `cobertura < 1,2x` · `basileia abaixo de 13%`
  - `spread DY − NTN-B < 1 pp` · `p/vp acima de 2,5x` · `dl/ebitda > 4x` · `nota < 40`
- Frases fixas: `corte de dividendo`, `mudança de controle`, `rebaixamento`, `armadilha`, `reapresentação`

Os indicadores aceitos são qualquer nome da aba **Dicionário** do Excel e os apelidos comuns (roe, npl, inadimplência,
cobertura, basileia, cet1, eficiência, custo do risco, p/vp, p/l, dy, spread, dl/ebitda, ev/ebitda, payout, nota…).

Todo dia cada posição recebe um status:

- **🔴 REVER AGORA**: gatilho atingido, evento material negativo, corte de dividendo, reapresentação ou rebaixamento.
- **🟡 ATENÇÃO**: o quadrante virou armadilha ou evitar, a nota caiu ≥ 10 pontos no mês, ou um gatilho está perto.
- **🟢 OK**.

O robô também:

- verifica os limites da política (6 ações, peso máximo por ação e por setor, desvio de peso);
- mede a correlação entre as posições;
- sugere **trocas** só quando um candidato supera uma posição por 10 pontos em 5 rodadas seguidas, já com o custo da
  troca (IR de 15% sobre o ganho, lembrando a isenção de vendas até R$ 20 mil/mês).

### Privacidade

O repositório é **público**, então a carteira fica **cifrada** (Fernet/AES) no branch `vigia`.

- A chave é derivada do segredo `TELEGRAM_TOKEN`, que já existe, então não há nada novo para configurar.
- Se quiser uma chave só da carteira, crie o segredo `CARTEIRA_CHAVE` (qualquer texto longo) e mande `/exportar`
  antes; ao trocar o segredo, registre de novo a partir do backup.
- O registro de alertas guarda só um código (HMAC), nunca o ticker.
- O Excel público (artefato e branch `data`) **não tem** a aba da carteira. A cópia com a carteira só vai pelo
  Telegram.
- Os logs do GitHub só mostram contagens.

> Se trocar o token do bot, mande `/exportar` **antes**: com outro token a chave muda e a carteira salva não abre mais.

---

## Como a nota funciona

Cada empresa recebe nota de 0 a 100 em seis pilares: **valor, qualidade, momento, dividendo, risco e eventos**. Os
pesos variam por setor e mudam com o regime de juros e de crédito, tudo no YAML.

- **Nota de cada fator** = 60% posição entre os pares (percentil) + 40% posição contra o próprio histórico (z-score).
- **Quadrante**: valor × momento.
  - *barato + melhorando* = OPORTUNIDADE
  - *caro + melhorando* = QUALIDADE
  - *caro + piorando* = EVITAR
  - *barato + piorando* = **ARMADILHA DE VALOR**, que nunca vai para o topo
- **Filtros** que tiram do ranking:
  - liquidez < R$ 2 mi/dia;
  - Basileia abaixo do mínimo + folga;
  - parecer do auditor com ressalva;
  - reapresentação material recente;
  - recuperação judicial ou situação especial.
- **Histerese**: para entrar ou sair do top 10 é preciso ficar 3 rodadas seguidas dentro ou fora.
- **Hurdle**: “bate CDI” = retorno implícito > CDI líquido + 2 p.p.
- Toda nota vem com o **porquê** (ex.: “P/VP 0,85x (vs pares 54/100; histórico z +0,6)”) na aba **Ranking** e na
  **Decomposição**.

**Dossiê** (top 5, todo dia, em `saida/dossies/`): JSON com schema estável (`vellus.dossie/1`, entrada para o robô de
modelagem) e Markdown. Traz:

- por que a ação entrou;
- os números-chave e a tendência;
- o que mudou;
- os riscos;
- os eventos dos últimos 60 dias;
- **perguntas qualitativas para você responder**.

---

## Eventos e notícias

| Fonte | Uso | Atraso real (medido) |
|---|---|---|
| CVM — consulta do RAD | fatos relevantes, comunicados, avisos (com a hora da entrega); o PDF dos fatos relevantes é lido | **minutos**: é a fonte do vigia |
| CVM — IPE (dados abertos) | histórico e conferência | ~1 dia (arquivo atualizado 1x/dia) |
| Google News RSS | contexto (secundária); a mesma notícia em vários veículos conta 1 vez | minutos |
| BCB | Copom (última reunião oficial; a próxima é estimada pelo calendário do ano anterior) | — |
| CVM ITR/DFP | análise automática do trimestre (vs trimestre anterior e vs mesmo trimestre do ano anterior) | no dia da entrega |

A classificação é **por regras** (`config/eventos.yaml`, editável). Cada evento recebe:

- **categoria**: resultado/guidance, dividendos/JCP, crédito, regulatório, M&A, governança/controle, jurídico, rating,
  leilão/projeto ou macro/tributário;
- **materialidade** de 1 a 5;
- **direção**;
- **horizonte**.

O resumo é sempre o assunto escrito pela própria empresa, com o link.

Quem recebe alerta imediato:

- **Carteira**: materialidade ≥ 3, provento, queda intradiária ≥ 5% e gatilhos.
- **Fora da carteira**: só materialidade ≥ 4 e só se a empresa estiver no top 10 ou na watchlist.

---

## Backtest

Todo sábado o robô recalcula as notas de fins de mês passados usando **só o que era público em cada data**. Usa o
mesmo código do dia a dia e calcula 24 meses por sábado até completar desde 2019. Depois simula:

- top 6 com pesos iguais;
- rebalanceamento mensal;
- custo de 0,1% por lado;
- empresas hoje deslistadas incluídas.

O resultado é comparado com o CDI líquido, o Ibovespa e o universo, com **treino** (60% dos meses) e **teste**
separados. O relatório fica em `docs/BACKTEST.md`.

O relatório diz com franqueza se a pontuação **não** agregou valor no teste e aponta, pela correlação com o retorno
seguinte, quais pilares rever. Os pesos **nunca** são ajustados automaticamente: isso evita sobreajuste.

Para calcular tudo de uma vez: Actions → *Vellus v2 · comitê* → Run workflow → modo `backtest` (cerca de 70 minutos).

---

## Configuração (sem mexer em código)

Tudo que é regra fica em **`config/vellus.yaml`**:

- pesos dos pilares por setor e ajustes por regime;
- fatores de cada pilar;
- filtros e limites;
- horários;
- política da carteira (6 ações, pesos máximos, desvio);
- regras de alerta;
- custo de troca e isenção de IR;
- backtest;
- apelidos das empresas para as notícias.

As regras de eventos ficam em **`config/eventos.yaml`**.

### Adicionar um setor (ex.: seguradoras)

1. Crie `vellus/indicadores/setores/seguradoras.py` com a função de indicadores do setor (veja `transmissao.py` como
   modelo).
2. No `config/vellus.yaml`:
   - em `geral.setores_ativos`, acrescente `seguradoras`;
   - em `universo.setores_cvm_candidatos` e em `universo.classificacao_b3`, coloque como reconhecer o setor;
   - em `pontuacao.pesos_por_setor` e em `pontuacao.fatores`, defina pesos e fatores do novo setor.
3. Acrescente os novos indicadores em `vellus/indicadores/dicionario.py` (nome, fórmula, fonte, formato e sentido).

---

## Onde ficam as coisas

| Branch | Quem escreve | Conteúdo |
|---|---|---|
| `claude/serene-bohr-spq8jy` / `main` | você/eu | código |
| `data` | comitê diário e sábado | Parquet point-in-time (preços, demonstrações, IF.data, notas, indicadores, eventos históricos), Excel público, dossiês e relatórios. Uma foto por execução, sem inchar o repositório. |
| `vigia` | vigia (30 min) | eventos em tempo quase real, alertas enviados (cifrados), carteira (cifrada) |

Os dois robôs nunca escrevem no mesmo branch, por isso um não apaga o trabalho do outro.

O Excel de cada dia também fica em Actions → execução → **Artifacts** (sem a carteira).

---

## Horários, atrasos e minutos do GitHub

- O cron do GitHub é em **UTC** (Brasília = UTC − 3). A tabela abaixo já está convertida para Brasília.
- O GitHub pode **atrasar o início de 5 a 20 minutos** e, em horário de pico, pular uma execução do vigia. A próxima
  execução compensa, porque o vigia sempre olha o dia inteiro na CVM.
- Agendamentos **só disparam a partir do branch padrão (`main`)**.

| Execução | Frequência | Duração | Minutos/mês |
|---|---|---|---|
| Comitê diário | 22 dias úteis | ~15 min | ~330 |
| Vigia | ~32 por dia útil + 12 por fim de semana | ~1,5 min (o processamento leva < 20 s; o resto é instalar) | ~1.200 |
| Sábado + backtest | 4–5 | ~20–30 min | ~120 |
| **Total** | | | **~1.650** |

Em repositório **público** os minutos são **ilimitados** no plano gratuito. Mesmo se voltar a ser privado, o total cabe
nos 2.000 min/mês. Se passar disso, aumente `vigia_util.a_cada_min` para 60.

---

## Segredos do GitHub (Settings → Secrets and variables → Actions)

| Segredo | Obrigatório | Para quê |
|---|---|---|
| `TELEGRAM_TOKEN` | sim (já existe) | enviar mensagens e ler comandos; também gera a chave da carteira |
| `TELEGRAM_CHAT_ID` | sim (já existe) | só aceita comandos e só manda mensagens para este chat |
| `CARTEIRA_CHAVE` | não | chave própria para cifrar a carteira (senão, derivada do token) |

---

## Rodar no computador (opcional)

```bash
uv sync
uv run vellus diario            # rodada completa (baixa dados, calcula, manda Telegram)
uv run vellus indicadores       # mesma conta, sem baixar e sem mandar nada
uv run vellus vigia --sem-envio
uv run vellus semanal
uv run vellus backtest --meses 12
uv run pytest
```

---

## Premissas e limitações (honestas)

- **IF.data** não informa a data de publicação: o robô considera a informação pública 90 dias após a data-base
  (configurável).
- **Resolução CMN 4.966** (2025): as séries de crédito mudam de regime. O robô não compara níveis antigos com novos e
  reduz a confiança de quem tem histórico misturado.
- **RAP** das transmissoras não tem fonte aberta estruturada. A aproximação usada é DY líquido + IPCA esperado, e a
  regra fica documentada no Dicionário.
- O **calendário do Copom** é estimado pelo padrão do ano anterior (o BCB não publica o calendário futuro em formato
  aberto). Datas de resultado são estimadas pela entrega do ano anterior.
- **Notícias** são secundárias e classificadas só pelo título. Podem trazer ruído local (ex.: falta de luz numa cidade
  para a distribuidora), por isso valem metade no pilar de eventos e sozinhas nunca passam de materialidade 3.
- **Backtest**: o universo histórico é o que o robô conhece hoje, incluindo deslistadas; empresas que saíram da bolsa
  há muitos anos podem faltar.

---

## Versão 1

A v1 (`comite.py`, `comandos.py`, workflows *Comitê Vellus diário* e *Comandos Vellus*) foi desligada quando a v2
entrou no ar. Os arquivos ficam no repositório só como histórico.
