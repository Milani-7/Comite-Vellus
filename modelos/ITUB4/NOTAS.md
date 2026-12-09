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
