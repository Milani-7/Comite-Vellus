# BPAC11 — BTG Pactual · notas do modelo

**Gerar de novo:** `uv run python modelos/BPAC11/gerar_modelo.py` (baixa nada; usa o armazém e `docs/`).
**Base de documentos:** `uv run python -m vellus.modelagem.documentos BPAC11` (releases, fatos relevantes, apresentações da CVM → `docs/`, fora do git).

## Versão atual (06/12/2026, dados até o 3T26)
- Método: lucro residual (PL + VP do lucro acima de Ke × PL), 2027–2035 explícito + perpetuidade.
- Resultado (Base): preço justo R$43,66 · preço-alvo dez/27 R$48,97 · preço R$56,95 (04/12/2026) → −14%.
  Upside R$56,36 (−1%) · Downside R$41,21 (−28%). Ke implícito no preço: 14,3% (usamos 16,4%).
- 2025 é pro forma com Banco PAN consolidado (release 4T25); 2026E = 9M26 + 4T26 estimado.

## Premissas principais (Base)
| Premissa | Valor | Confiança |
|---|---|---|
| Ke | NTN-B 2035 7,53% + IPCA LP 3,9% → Rf 11,75% + beta 1,53 (Blume de 1,79) × prêmio 3% = 16,4% | 🔴 |
| ROE de longo prazo | 20% (hoje ~27%; projeção cai a ~23% em 2035) | 🔴 |
| Carteira Corporate | +18% em 2027 → 8% em 2035; margem = 2026E | 🟡 |
| Carteira Consumer | +20% em 2027 → 8% em 2035; margem = 2026E | 🟡 |
| Wealth / Asset / IB | +18% / +12% / +25% em 2027, desacelerando | 🟡/🟡/🔴 |
| S&T | % do PL inicial (nível 2026E) | 🟡 |
| Interest & Others | PL inicial × CDI (Focus) × fator 2026E | 🟡 |
| Despesas | % da receita no nível 2026E; ágio constante até 2030, metade depois | 🟡/🔴 |
| IR efetivo | 20% | 🟡 |
| Payout | 25% (2026) subindo a 60% (2034+) para o capital não acumular | 🟡 |

## Correções do usuário (respeitar sempre)
- Usar as cores do BTG (azul-marinho), não o verde do modelo de referência.
- Cenários só onde pesam: testado trocando um de cada vez (variação do preço-alvo Upside↔Downside):
  ROE LP 24%, carteira Corporate 7%, Consumer 4,6%, Wealth 3,8%, IB 1,6%. Mantidos só ROE LP e Corporate.

## Pendências
- Ágio: cronograma de amortização não público.
- RWA não divulgado em detalhe: Basileia projetada é aproximação (PL/carteira).
- Sem consenso de mercado gratuito.
- Teleconferências não estão na base (só releases CVM).
- Check de 2021 (lucro gerencial × contábil 13%) fica em Error de propósito — explicado na nota.
