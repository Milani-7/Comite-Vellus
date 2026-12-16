# Padrão dos modelos (estilo e estrutura)

Extraído do modelo de referência do usuário (o arquivo original não fica no repositório).
Todo modelo gerado pelo Comitê Vellus segue este padrão. Mudanças pedidas pelo usuário estão marcadas com **(mudança)**.

## 0. Regras do usuário (valem para todo modelo)
- **Cores da empresa**: cabeçalhos, barras de seção e abas usam a identidade visual da companhia modelada
  (ex.: azul-marinho no BTG), nunca o verde do modelo de referência. Só a legenda de células (azul/amarelo,
  verde de link, vermelho de check) é fixa. Em código: `estilo.usar_cores(escuro, claro, destaque)`.
- **Cenários só onde importam**: mais cenários = mais distância do resultado. Toda premissa candidata a cenário é
  testada trocando só ela para Upside/Downside; se mexer menos de ~5% no preço-alvo, vira premissa única.
  Registrar o teste na nota da premissa.
- **Toda linha tem histórico**: nenhuma linha projetada aparece só de 2026 em diante. Cada linha da Build Up e da
  FSM mostra os anos históricos (valor e variação/proporção: YoY, % da carteira, % da receita…) ao lado da projeção,
  para o usuário comparar. Quando o dado não é divulgado, calcular/calibrar a partir do que existe e dizer na nota.
- **Premissa com lógica, nunca média histórica**: proibido projetar repetindo média ou variação ano a ano do passado.
  Cada linha tem um motor econômico explicável — ex.: varejo = lojas × receita por loja (ticket); banco = mercado
  (BCB) × participação, spread e perda por produto, pessoas × custo por pessoa; energia = contrato a contrato.
  A nota responde: "qual a conta, e o que justifica esse número daqui a 10 anos?". Se não dá para explicar, a
  premissa está errada. Para premissas de longo prazo, definir o nível maduro (com motivo) e o prazo de convergência.
- **Layout do Histórico (revisão do usuário no ITUB4, dez/26)**:
  - Ordem das abas: `Organization` (legenda) primeiro, depois `Como ler`, `Information` e as abas de dados.
  - Janela histórica de **5 anos + UDM** (ex.: 2021–2025 + UDM 3T26), não 8 anos.
  - Cada linha de valor vem seguida da sua linha de análise (`YoY Growth` ou `% do produto bancário`/`% da receita`)
    e de **uma linha em branco** antes do próximo bloco. Toda despesa e todo custo têm a linha "% da receita".
  - Totais `(=)` em negrito, com fonte Display; subtotais logo depois dos seus componentes.
  - **A DRE é montada pelos drivers, já no histórico**: a linha da DRE é fórmula do motor que vai projetá-la
    (margem com clientes = saldo médio × NIM; margem com o mercado = PL médio × taxa; serviços = soma das linhas;
    seguros = base × (1 + crescimento)). Os drivers ficam numa seção "Drivers de receita" abaixo da DRE.
  - Custo do crédito aberto em PDD, impairment, descontos concedidos e recuperações; despesas abertas em
    não-juros, tributárias e comercialização; seção "Indicadores" (PPOP, eficiência, alíquota efetiva etc.).
  - Os números reportados (RI) ficam num bloco **"Dados reportados (inputs manuais)" no fim da aba**, agrupado, e
    um bloco de diferença "DRE calculada − reportado" com check < R$ 1 mi. Inputs em azul, links em verde.
  - Blocos de apoio (ex.: Balanço gerencial e retorno) ficam agrupados/recolhidos (outline) para a DRE caber na tela.
- **Ke pelo CAPM é o principal**: o preço-alvo usa sempre Ke = Rf (NTN-B + IPCA) + β × prêmio de risco. O Ke/TIR
  implícito no preço de mercado é só checagem de referência, nunca a base do valuation.
- **Ke implícito (TIR implícita): sempre na metodologia do modelo da T&F (TFCO4) do usuário.** Uma única célula
  digitada (azul, nome definido `Ke.Impl`), achada por **Atingir Meta** para o valuation dar exatamente o preço de
  hoje (na T&F: `Range("T.Price").GoalSeek Goal:=Range("C.Price"), ChangingCell:=Range("Ke")`), recalculada por uma
  macro `Ke_Seek` (`docs/modelagem/macros/Ke_Seek.bas`, instalada uma vez na Pasta de Trabalho Pessoal de Macros do
  usuário, vale para todos os modelos; os modelos continuam `.xlsx`). Instalar: Exibir → Macros → Gravar Macro →
  Armazenar em "Pasta de Trabalho Pessoal de Macros" → OK → Parar Gravação; Alt+F11 → em PERSONAL.XLSB, Arquivo →
  Importar Arquivo → `Ke_Seek.bas` → salvar; atalho em Alt+F8 → Ke_Seek → Opções (ex.: Ctrl+Shift+K). Sem linhas extras (nada de "preço com o Ke implícito", "diferença" ou "prêmio implícito" — é
  redundante). Na `Summary`, "Ke implícito" fica logo abaixo de "Ke (CAPM)".
- **Sem emojis no Excel** (🟢🟡🔴⚠️ viram bolinhas coloridas). Confiança da premissa por extenso na nota:
  "Confiança alta/média/baixa: …".
- **Conferir a estética com print antes de entregar** (LibreOffice → PDF → PNG de cada aba): texto legível sobre o fundo
  (faixa escura = letra branca), cabeçalhos sem corte, tabelas alinhadas. Nada de cinza com letra preta. Título de seção sem número ("3. Receita…" não; só "Receita…").
- **Correlações simples e legíveis**: para cada relação, só r (CORREL), R², p-valor, n e conclusão
  ("Significativa" se p < 0,05), tudo em fórmula viva. Nada de intercepto/inclinação à mostra nem bateria de testes:
  a projeção usa PREVISÃO (FORECAST) direto sobre os dados. Só vira premissa a correlação significativa.
- **Macro = Itaú BBA, sem contestar e sem cenários** (o mercado inteiro usa). Cenário macro só se o BBA publicar
  cenários. Os números do BBA entram direto na aba `Macro` (inputs azuis); anos depois do último do BBA repetem o último.
- **Horizonte explícito conforme a maturidade**: empresa madura (ex.: Itaú) ~5 anos, até o retorno estabilizar e a
  macro do BBA acabar; depois perpetuidade. 10 anos só se a empresa ainda estiver mudando de patamar.
- **Poucas abas de texto**: `Organization` (legenda + mapa das abas + avisos de leitura) e `Revisão` (premissas por
  impacto no preço-alvo + roteiro passo a passo com checklist). Nada de `Como ler`, `Information`, `O que revisar`,
  `Roteiro` separadas.
- **Aba `Summary`** (primeira aba), no formato do modelo da Ascenty do usuário: à esquerda, bloco "Última
  atualização" + empresa + preço-alvo, preço, upside, Ke, valor de mercado e o resumo do valuation; à direita,
  tabelas por ano (histórico + projeção, cabeçalho na cor da empresa) com Key Financials, Balanço, Retorno e
  eficiência, Múltiplos e **indicadores específicos do setor** (bancos: NIM, custo de crédito, NIM ajustada,
  Nível I, participação de mercado, inadimplência; energia: RAP, EBITDA regulatório, alavancagem etc.). Tudo link.

## 1. Legenda de células (aba `Organization`, primeira do arquivo)

| Tipo | Fonte | Preenchimento | Borda | Uso |
|---|---|---|---|---|
| Fórmula / padrão | preta, normal | — | — | qualquer conta |
| Soma / total | preta, **negrito** | — | — (totais de bloco: borda em cima e embaixo) | `=SUM(...)`, subtotais `(=)` |
| Input manual | **azul** `0000FF` | — | — | dado histórico digitado (não vem de outra aba) |
| Premissa de projeção | **azul** `0000FF` | amarelo claro `FFFFCC` | fina em cima e embaixo | toda premissa nas colunas projetadas |
| Check do modelo | **vermelha** `FF0000` | — | — | `Ok`/`Error`, `In Balance`/`Error` |
| Vem de outra aba | **verde** `008000` | — | — | `='Histórico'!G7`, links entre abas |

## 2. Tipografia e números
- Fonte **Aptos Display 11** em tudo (como no modelo-exemplo do usuário, TFCO4); linhas de % em itálico e recuadas.
- Sem linhas de grade em nenhuma aba; zoom ~85%.
- Números: `#,##0_);\(#,##0\);\–_);\–_)` (negativo entre parênteses, zero vira traço). Percentuais `0%` ou `0.0%`.
- Unidade no cabeçalho: "in BRL thousands" (R$ mil).

## 3. Cabeçalhos e seções
- Linha 3 = anos. Histórico: cor escura da empresa, texto branco negrito. Projeção: tom claro da empresa (formato `General"e"` → 2026e).
- Coluna A estreita com `x` marcando início de bloco; seção = faixa na **cor principal da empresa, o mesmo tom dos cabeçalhos** (no Itaú, o laranja) com título **branco em negrito** (nunca faixa cinza com letra preta: fica ilegível), e as linhas da seção **agrupadas** (+/−) para recolher.
- Cada bloco termina com uma **linha grossa** embaixo da última linha (separa os blocos da DRE).
- Premissa: fonte azul, fundo `FFFFCC`, **caixinha de fio fino** (hair) nos quatro lados.
- Valuation e Summary em **caixas**: título centralizado na faixa escura da empresa, contorno fino, linhas de total em negrito entre fios; sensibilidades em caixa com o caso-base em amarelo. Nada de tabela solta na grade.
- Checks: texto `Ok` verde / `Error` branco em vermelho (formatação condicional), sem preencher a célula de verde.
- Coluna B larga (~39) com os nomes das linhas; colunas de ano ~10.
- Painéis congelados abaixo do cabeçalho e à direita dos nomes.
- Linhas de total começam com `(=)`, `(+)`, `(-)`, `(+/-)`; abaixo de cada total uma linha em itálico de `YoY Growth`, `% of Sales` ou `% Margin`.
- Cores das guias: tons da empresa.

## 4. Fórmulas
- Puxar dados por ano com `IFERROR(XLOOKUP(C$3, Aba!$3:$3, Aba!7:7), "-")` — nunca referência fixa de coluna entre abas.
- Contas sensíveis com `IFERROR(..., "ERRO")`.
- Premissa de projeção normalmente parte do último histórico (`=$G74`, `=G244`), escrita em azul/amarelo para ficar evidente que é escolha.
- Roll-forwards (Imobilizado, Intangível, Arrendamento, Dívida): `(=) Begining of Period` → adições/baixas/depreciação → `(=) End of Period` → `Check` contra o balanço.
- Checks com formatação condicional (verde se "Ok"/"In Balance", vermelho se "Error").
- Nomes definidos para os números centrais: `Ke`, `wacc`, `T.Price` (preço-alvo), `C.Price` (preço atual).

## 5. Cenários
- Seletor `SWITCH` na aba `Build Up`, célula D2, com validação de lista: `Base Case, Upside Case, Downside Case`.
- Só premissas que mudam o preço-alvo em mais de ~5% ganham cenário (testar uma a uma).
- Cada premissa com cenário tem três linhas (Base / Upside / Downside, rótulo na coluna F) e a linha usada é `XLOOKUP($D$2, $F$x:$F$y, H x:H y)`.

## 6. Estrutura de abas
0. `Summary` — resumo (ver seção 0).
1. `Organization` — legenda de cores.
2. `Information` — dados operacionais, notas e perguntas em aberto.
3. `Build Up` — direcionadores da receita e custos (lojas × receita por loja, take rate, etc.) com cenários; histórico em verde (link), projeção a partir das premissas.
4. `FCFF` — NOPAT → FCFF → valor presente, perpetuidade, valor da firma → equity → preço-alvo e upside; tabela de sensibilidade (Ke × crescimento) e múltiplos (EV/EBITDA, P/L, P/VP, FCFF yield, ROE, ROIC); custo de capital.
5. `FSM` — **histórico + projeção juntos** em uma aba: DRE, payout, balanço, roll-forwards (capex/D&A, intangível, arrendamento), resultado financeiro, capital de giro, fluxo de caixa; checks de balanço e caixa.
6. **(mudança)** `Histórico` — **uma única aba** com DRE, balanço e fluxo de caixa reportados (no lugar de três abas separadas), blocos um abaixo do outro, cada um com seu check.
7. Abas de apoio quando necessárias (ex.: receita por segmento, base de lojas).

## 7. O que o Comitê Vellus acrescenta (sem mudar o estilo)
- **Coluna "Fonte / nota"** logo à direita da última projeção em `Build Up`, `FSM` e `Histórico`: documento, trimestre e página de onde veio o número ou a justificativa da premissa, com grau de confiança por extenso, sem emoji: "Confiança alta" (guidance/contrato), "média" (tendência com base), "baixa" (julgamento).
- **Aba `Como ler`** (antes de `Organization`): explicação em português simples do modelo e do setor.
- **Aba `O que revisar`**: premissas ordenadas pelo impacto no preço-alvo (só as 5–10 que importam).
- Comentários nas células-chave explicando o conceito (ex.: o que é RAP, custo de crédito).
- Nenhum dado de terminal pago (Capital IQ etc.): ações, preço e valor de mercado vêm de B3/CVM e são valores, não fórmulas de plugin.

## 8. Adaptação por setor
- **Bancos**: a `FSM` vira DRE gerencial de banco (margem financeira, PDD, serviços, despesas) + balanço por carteira de crédito, captação e patrimônio + capital (Basileia/CET1); `Build Up` projeta carteira por segmento, spread e custo de crédito; `FCFF` é substituída por **`Valuation`** com lucro residual (P/VP justificado e DDM como checagem), pois fluxo de caixa livre não faz sentido para banco.
- **Transmissão**: `Build Up` vira **`Contratos`** — uma linha por concessão com RAP, índice (IPCA/IGP-M), data de reajuste, redução no 16º ano (contratos antigos), vencimento e participação; a receita do `FSM` soma os contratos. Valuation por **FCFE até o fim das concessões** (sem perpetuidade, ou com perpetuidade só para renovações explicitadas) e TIR real implícita × NTN-B.
