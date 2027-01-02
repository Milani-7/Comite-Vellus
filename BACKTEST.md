# Backtest point-in-time do Comitê Vellus

06/2019 a 04/2025 · top 6 com pesos iguais, rebalanceamento mensal, custo de 0.10% por lado · treino até 12/2022, teste depois. Pesos do YAML, sem ajuste no teste.

## Treino

| | Top K | Universo | CDI líquido | Ibovespa |
|---|---|---|---|---|
| Retorno ao ano | +12,4% | +8,4% | +5,3% | +2,5% |
| Acumulado | +50,6% | +32,8% | +20,0% | +9,0% |
| Volatilidade | +23,4% | +24,5% | +1,0% | +26,5% |
| Pior queda | -26,9% | -26,9% | +0,0% | -37,0% |
| Sharpe vs CDI | 0,40 | 0,24 | — | — |

Meses em que o top bateu o universo: 50,0%

## Teste

| | Top K | Universo | CDI líquido | Ibovespa |
|---|---|---|---|---|
| Retorno ao ano | +18,4% | +18,6% | +10,2% | +9,5% |
| Acumulado | +50,4% | +51,0% | +26,5% | +24,5% |
| Volatilidade | +17,5% | +17,6% | +0,3% | +16,1% |
| Pior queda | -13,2% | -13,8% | +0,0% | -11,6% |
| Sharpe vs CDI | 0,50 | 0,50 | — | — |

Meses em que o top bateu o universo: 48,3%

## Tudo

| | Top K | Universo | CDI líquido | Ibovespa |
|---|---|---|---|---|
| Retorno ao ano | +14,8% | +12,5% | +7,3% | +5,3% |
| Acumulado | +126,6% | +100,5% | +51,8% | +35,7% |
| Volatilidade | +21,1% | +21,8% | +1,0% | +22,7% |
| Pior queda | -26,9% | -26,9% | +0,0% | -37,0% |
| Sharpe vs CDI | 0,43 | 0,33 | — | — |

Meses em que o top bateu o universo: 49,3%

## Veredito (período de teste)

Top K +18,4% ao ano vs universo +18,6% e CDI líquido +10,2%. A pontuação NÃO agregou valor no teste (perdeu do universo).

## Pilares: correlação da nota com o retorno do mês seguinte (IC)

| Fator | IC treino | IC teste | Sugestão |
|---|---|---|---|
| nota | -0,082 | +0,037 | observar |
| nota_dividendo | +0,012 | +0,038 | manter |
| nota_eventos | +0,043 | -0,087 | rever o peso (sinal inverteu no teste) |
| nota_momento | -0,049 | +0,030 | observar |
| nota_qualidade | -0,064 | -0,012 | candidato a retirar ou reduzir peso |
| nota_risco | -0,108 | -0,007 | candidato a retirar ou reduzir peso |
| nota_valor | -0,027 | +0,010 | observar |

IC > 0: nota maior → retorno maior no mês seguinte. Sugestões são para você decidir; o robô não muda pesos sozinho (evita sobreajuste).

## Limitações

- Universo histórico = empresas que o robô conhece hoje, incluindo deslistadas/ilíquidas; empresas que saíram da bolsa há muitos anos e não estão no cadastro atual podem faltar.
- IF.data sem data de publicação: usa a data-base + atraso do YAML (premissa).
- Proventos e preços da B3; custos aproximados.
