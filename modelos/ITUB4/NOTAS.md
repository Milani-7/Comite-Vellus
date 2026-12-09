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
