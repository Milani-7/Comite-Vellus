# ITUB4 — Itaú Unibanco · notas do modelo

Gerado por `modelos/ITUB4/gerar_modelo.py` a partir das planilhas de séries históricas do RI do Itaú, que o usuário
enviou em 09/12/2026 e que **não ficam no repositório**:

```
uv run python modelos/ITUB4/gerar_modelo.py <Planilha_de_Séries_Históricas_-_Descontinuada.xlsx> <planilha_series_historicas_brgaap_ifrs_3t26.xlsx>
```

## Fase 1 (09/12/2026): histórico e dados operacionais
- Pedido do usuário: **por enquanto, só histórico e dados operacionais**. Sem projeção, valuation e Summary.
- Abas:
  - Como ler
  - Organization
  - Information
  - Histórico: DRE gerencial recorrente, balanço gerencial e retorno, com checks.
  - Dados operacionais: carteira por produto, qualidade, NIM, serviços, pessoas, captação e capital.
  - Trimestral: 1T24 a 3T26.
- Colunas: 2018 a 2025 (dezembro) e UDM 3T26. No UDM, fluxos são os últimos 12 meses e saldos são os de set/26.
- Quebra de série em 2024 (Resolução 4.966):
  - Até 2023 os números vêm da planilha descontinuada (regra antiga, PDD).
  - De 2024 em diante vêm da planilha nova (perda esperada, 2024 pro forma).
  - NPL e carteira passam a incluir títulos privados.
- Ações dos anos até 2023 foram ajustadas pela bonificação. O fator é a divisão entre o número de ações do 1T24 na planilha nova e na antiga.
- Serviços foram reagrupados em 2024:
  - adquirência saiu de Cartões e foi para Pagamentos;
  - Conta corrente passou a ser só PF;
  - Assessoria e corretagem saiu de Outros.

  Para ver a evolução, compare pelo total.

## Números de referência (UDM 3T26)
- Lucro recorrente R$ 49,6 bi.
- ROE (PL médio) 23,9%.
- NIM clientes 8,8%.
- Custo do crédito 2,6% da carteira média.
- NPL 90 de 2,0%.
- Eficiência 37,6%.
- Basileia 15,4%.
- Carteira R$ 1,54 tri, +10,2% contra o 3T25.

## Pendências para a fase 2 (projeção e valuation)
- Motores sem média histórica:
  - carteira por produto = mercado BCB × participação;
  - margem = saldo médio × spread por produto;
  - custo do crédito = NPL creation × severidade;
  - despesas = pessoas × custo por pessoa;
  - dividendos = capital acima da meta.
- Valuation por lucro residual com Ke pelo CAPM (regra do usuário). Aba Summary no formato da Ascenty.
- Ainda falta trazer para a base:
  - teleconferência e guidance do 3T26;
  - meta de capital principal;
  - abertura pessoal × administrativas (notas do ITR).

## Correções do usuário (valem sempre)
- Todas as regras da seção 0 de `docs/modelagem/PADRAO_MODELO.md`:
  - cores da empresa;
  - cenários só onde importam;
  - toda linha com histórico;
  - premissa com lógica;
  - Summary;
  - Ke pelo CAPM.

## Revisão do usuário (09/12/2026)
- O usuário reorganizou o Histórico (layout agora é regra na seção 0 do PADRAO_MODELO.md): 2021–2025 + UDM,
  DRE montada pelos drivers, custo do crédito e despesas abertos, inputs do RI no fim com check.
- A versão dele é a referência para a fase 2. O `gerar_modelo.py` ainda gera o layout antigo: adaptar na fase 2.
- Pontos apontados na revisão: B2 do Histórico com #VALUE!; painéis congelados em C117/C128 (deveria ser C5);
  nota da NIM ajustada ao risco (ela cai, não cresce); "Serviços ÷ clientes" em Dados operacionais divide só por PF;
  custo do crédito ÷ carteira com sinal negativo; YoY UDM da carteira (estoque) deveria ser "-";
  check do fim usa "Erro" em vez de "Error" (a formatação condicional procura "Error").

## Pistas para a projeção (releases, Projeções e apresentações na CVM, dez/26)
- Guidance 2026 (mantido no 3T26): carteira +5,5–9,5% (Brasil +6,5–10,5%); margem clientes +5–9%; margem mercado R$ 2,5–5,5 bi;
  custo do crédito R$ 38,5–43,5 bi; serviços+seguros +2–5% (revisado de +5–9% no 2T26); despesas +1,5–5,5%; IR 28–29% (revisado no 3T26).
- Custo de capital do próprio Itaú: 15% (fev/26) → 15,25% (nov/26). Usar como checagem do Ke CAPM.
- Macro do banco (4T25): Selic fim de 2026 12,75%; PIB 1,9%; IPCA 4,0%.
- ROE por negócio 9M26: crédito 15,3%; trading 24,2%; serviços e seguros 47,9%; excesso de capital 10,8%. Capital regulatório médio R$ 206 bi.
- CET1 de referência 11,5% (ROE recalculado nessa base: 24,7% no 3T26). CET1 em set/26: 12,7% → excesso ~1,2 p.p.
- 3T26: NIM comprime por mix com garantia e spread de ativos; NPL creation +12% a/a; cobertura 218% → 201%.
- Transcrições das calls: o site de RI bloqueia acesso automático; pedir ao usuário.

## Call 3T26 (transcrição enviada pelo usuário; não versionada) — pistas de premissa
- Macro 2027 (visão do banco, revisada): PIB ~0–0,5%, IPCA ~6%, Selic 13–14% por mais tempo, desemprego subindo, renda das famílias comprometida.
- Carteira 2027: crescimento "não muito diferente de 2026", foco em média/alta renda (2 dígitos) e garantidos; imobiliário mantém ritmo (~15%, funding de poupança/à vista);
  veículos sem crescimento forte; consignado privado +94% a/a (líder); MPME 58% garantida (72% em micro/pequenas); atacado: demanda menor, pode ganhar com mercado de capitais travado.
- NIM: "relativamente estável no ciclo" com mix mais garantido (spread menor), compensado por passivos e estruturadas. Foco na NIM ajustada ao risco. 3T26: NIM 9,0% consolidada, 9,9% Brasil; ajustada 6,1% / 6,6%.
- Custo do crédito: 2,7% da carteira estável desde 1T25; atacado "despesa" R$ 0,8–0,9 bi/trimestre; forward-looking agravado no varejo; 2027 "pior na margem" no atacado.
  NPL MPME estável em 2,1% no 4T26. Itaú over15 PF 6,7% vs mercado 13,1%.
- Serviços+seguros: fim de 2026 no piso do guidance (+2%); depende de atividade/mercado de capitais.
- Despesas: +1,5% a/a no 3T26; 2027 com pressão (inflação/salários, prédios, TI/tokens) — eficiência melhora menos.
- IR 28–29% (TJLP); reforma tributária (CBS/IBS) sem impacto estimado ainda ("regime específico").
- Capital: CET1 12,7% + AT1 1,5%; apetite 11,5%, referência 12% para distribuir; dividendo adicional no início do ano = excedente acima de 12%; "não reter excesso". Phase-in regulatório (3º ano) consome capital.
- Custo de capital 15,25% (piso histórico 12–12,5%, teto 17%). ROE: sem guidance; "boa rentabilidade", possivelmente um pouco menor em 2027.

## Fase 2 — projeção e valuation (09/12/2026)

Gerado por `projetar.py` sobre o modelo histórico revisado pelo usuário (o xlsx dele não vai para o repositório):
`uv run python modelos/ITUB4/projetar.py <modelo_usuario.xlsx> <ri_antiga.xlsx> <ri_nova.xlsx> [pasta_macro] [pasta_saida]`.
Dados: `dados_proj.py` (BCB/SGS, Tesouro Direto, aba NIM das planilhas do RI).

**Correlações usadas (aba Correlações, fórmulas vivas):**
- Crédito do SFN = 0,9% + 1,25 × PIB nominal (anual 2008–2025, R² 0,48) → mercado de cada produto.
- Taxa do capital de giro próprio = 2,8% + 0,56 × CDI (trimestral 2T16–3T26, R² 0,91) → é por aqui que a Selic entra.
- Taxa das operações sensíveis a spread × CDI: R² 0,02 → spread projetado pelo mix de produtos, não pela Selic.
- Custo do crédito × desemprego / CDI: R² < 0,1 → custo = perda estrutural do mix × calibração + choque de desemprego (0,25, premissa 🔴).
- Serviços: elasticidade de 0,30 ao PIB nominal (CAGR 2021–25).

**Âncora 2026:** margem, taxas e custo do crédito de 2026 = realizado 9M26 anualizado; 2027+ calibra em 2026.
2026E dentro do guidance: margem com clientes +5,2%, custo do crédito R$ 40,7 bi, despesas +2,5%, IR 28,5%.

**Resultado (Base):** lucro 2026E R$ 50,7 bi; 2027E R$ 49,7 bi (desemprego sobe e Selic cai); ROE converge a ~21%;
payout ~60% (excedente sobre CET1 12%). Ke CAPM 15,0% (NTN-B 7,62%, β Blume 1,13, prêmio 3%). Preço-alvo dez/27
R$ 37,0 (Upside R$ 39,7 / Downside R$ 33,4) vs R$ 40,81; Ke implícito no preço 13,7%.

**Premissas que mais pesam:** prêmio de risco, sensibilidade do custo ao desemprego, ROE de longo prazo, ajuste de spread,
produtividade das despesas. Pendências: RWA/CET1 calibrados por fator (densidade 0,95, capital/PL 0,85) — trocar pelo Pilar 3.

## Macro do Itaú BBA (16/12/2026) — regra do usuário

- **Toda premissa macro vem da planilha "Brazil long-term forecasts" do Itaú BBA** (enviada pelo usuário, não versionada;
  6º argumento do `projetar.py`). Anos depois do último ano do BBA (2029) **repetem o último ano**.
- Aba `BBA` no modelo com a cópia dos números; `Macro` linka nela. Upside/Downside = BBA ± desvios (amarelo, a partir de 2027).
- Efeito: preço-alvo caiu de R$ 37,0 para **R$ 32,4** (Upside 38,8 / Downside 24,9). Motivos: desemprego do BBA sobe a 7,3%
  em 2029 e fica lá para sempre (custo do risco ~3,1% na perpetuidade, ROE LP 19,6%); IPCA LP 4,0% sobe o Ke para 15,3%.
- Aba `Roteiro`: 26 passos de revisão na ordem do cálculo, com link, valor de 2027e ao vivo e colunas para o usuário marcar.

## Horizonte explícito: 2026–2030 (decisão do usuário, 16/12/2026)
- O Itaú é maduro: o ROE estabiliza em ~20% em 2029–30 e a macro do BBA acaba em 2029 (depois repete). Projetar até 2035 só repetia o mesmo ano.
- Projeção explícita até 2030 (`ANO_FIM` em `projetar.py`), perpetuidade a partir de 2031 com ROE de 2030 e g = (1 + IPCA) × (1 + PIB) − 1.
- Verificação contra a versão de 10 anos (preço-alvo, R$): Base 32,37 → 31,77; Upside 38,83 → 37,01; Downside 24,86 → 25,51. Ke implícito 12,9% → 12,7%.
- A diferença vinha de 2031–35 com PL/carteira crescendo ~7,5% a.a. (crédito 1,25 × PIB nominal) contra g de 5,3% da perpetuidade, ou seja, crédito/PIB subindo sem parar. Cortar remove essa premissa otimista; a conclusão (alvo abaixo da cotação em todos os cenários) não muda.

## Sem cenários macro + Ke implícito + Summary do usuário (16/12/2026)
- **Regra do usuário:** a macro é a do Itaú BBA, sem contestar (o mercado inteiro usa). Cenário macro só existe se o BBA publicar cenários; hoje publica um só, então o modelo não tem Upside/Downside. `Macro!D2` virou o rótulo fixo "Itaú BBA" (a Summary do usuário lê essa célula).
- **Ke implícito (TIR implícita)** ao vivo no Valuation: taxa que iguala o preço justo do modelo ao preço de hoje, por iterações de Newton visíveis (parte do Ke do CAPM e converge em ~5 passos). Nome definido `Ke.Impl`. Em 16/12: 12,7% contra 15,3% do CAPM, ou seja, o preço embute um prêmio de risco de só ~0,7% sobre a NTN-B (o CAPM usa 3%).
- **Summary:** o usuário reorganizou a aba à mão. Não mexer, nem no erro de B2. Ao gerar de novo, passar o arquivo dele como 7º argumento de `projetar.py`; a aba é copiada exatamente como está (`estilo.copiar_aba`). Ela lê `Valuation!C31:C35` e linhas fixas do FSM: não mudar a posição dessas linhas.

## Ke implícito no método da T&F + menos abas (16/12/2026)
- **Ke implícito = método do modelo da T&F (regra do usuário para todo modelo):** célula digitada `Valuation!C52` (nome `Ke.Impl`), achada por Atingir Meta para o preço justo = preço de hoje. O gerador já grava o valor resolvido; se mudar premissa, o check vira Error e é só refazer o Atingir Meta (Definir célula = diferença, Para valor 0, Alternando = Ke implícito). Substituiu a tabela de iterações.
- Summary: "Ke implícito" logo abaixo de "Ke (CAPM)" (só o bloco B:C desceu uma linha; feito por `summary_usuario` ao copiar a Summary do usuário).
- Abas: BBA entrou na Macro (números do BBA como inputs azuis); Como ler + Information + O que revisar + Roteiro viraram `Organization` (legenda + mapa + avisos) e `Revisão` (premissas por impacto + roteiro com checklist). 15 → 11 abas.
- (16/12, revisão do usuário) Ke implícito = uma célula só (`Valuation!C47`, nome `Ke.Impl`, na caixa de checagens), sem "preço com Ke implícito", "diferença" nem "prêmio implícito" (redundante; o modelo da T&F não tem). Recalcular com a macro `Ke_Seek` (`docs/modelagem/macros/Ke_Seek.bas`, instalada na Pasta Pessoal de Macros; o modelo fica .xlsx).
- Sem emojis em nenhuma célula (viravam bolinhas no Excel): confiança por extenso; `estilo.sem_emoji` limpa a pasta inteira.

## Robustez estatística das regressões e estética (16/12/2026)
- Correlações, seção de robustez: cada regressão passa por testes simples (módulo `vellus/modelagem/estatistica.py`, só numpy):
  erro-padrão robusto (Newey-West) e IC 95%, regressão em variações (correlação espúria), sem a observação mais influente
  (distância de Cook), tirando um ponto por vez e 1ª × 2ª metade.
- Resultado: capital de giro × CDI é robusta (usada); crédito SFN × PIB é frágil (elasticidade 1,8 em 2008–16 e 0,6 em
  2017–25; IC 0,19 a 2,30); spread × CDI e custo × desemprego não têm relação confiável e o modelo já não as usa.
- A incerteza das duas regressões usadas entra na Revisão (impacto no preço-alvo): crédito do SFN ±5 p.p./ano →
  ±R$ 1,72; capital de giro ±0,44 p.p. → ±R$ 0,45. O IC é o da reta no ponto em que o modelo a usa (média 2027–30).
- Estética: faixas de seção no laranja do modelo com letra branca (nada de cinza com preto); tabelas com cabeçalho laranja.
  Conferir com print antes de entregar.

## Arquivo do usuário é a versão mestre (16/12/2026)
- O usuário editou o modelo à mão (ordem das abas, títulos, aba VERIFICAR, Summary nova). Daqui em diante, mudanças
  são feitas **no arquivo dele**, nunca regerando do zero com `projetar.py` (que apagaria as edições). Pendência:
  trazer o gerador para o formato do arquivo dele, se ele quiser regerar no futuro.
- Correlações simplificada a pedido dele: só r, R², p-valor, n e conclusão. Macro (crédito do sistema) e Build Up
  (capital de giro) usam PREVISÃO/FORECAST sobre os dados — mesmo número de antes, sem intercepto à mostra.
  O bloco de robustez (Newey-West etc.) saiu; o módulo `vellus/modelagem/estatistica.py` continua no repositório.
