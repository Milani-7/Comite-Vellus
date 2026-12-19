# Backtest point-in-time do Comitê Vellus

06/2019 a 04/2021 · top 6 com pesos iguais, rebalanceamento mensal, custo de 0.10% por lado · treino até 07/2020, teste depois. Pesos do YAML, sem ajuste no teste.

## Treino

| | Top K | Universo | CDI líquido | Ibovespa |
|---|---|---|---|---|
| Retorno ao ano | +9,0% | +13,3% | +3,8% | +1,8% |
| Acumulado | +9,8% | +14,5% | +4,1% | +1,9% |
| Volatilidade | +29,2% | +29,3% | +0,3% | +36,8% |
| Pior queda | -26,9% | -26,9% | +0,0% | -37,0% |
| Sharpe vs CDI | 0,32 | 0,45 | — | — |

Meses em que o top bateu o universo: 7,7%

## Teste

| | Top K | Universo | CDI líquido | Ibovespa |
|---|---|---|---|---|
| Retorno ao ano | +30,7% | +21,0% | +1,8% | +27,8% |
| Acumulado | +25,0% | +17,2% | +1,5% | +22,6% |
| Volatilidade | +27,5% | +28,7% | +0,1% | +24,2% |
| Pior queda | -10,5% | -13,0% | +0,0% | -7,8% |
| Sharpe vs CDI | 1,04 | 0,73 | — | — |

Meses em que o top bateu o universo: 70,0%

## Tudo

| | Top K | Universo | CDI líquido | Ibovespa |
|---|---|---|---|---|
| Retorno ao ano | +18,0% | +16,6% | +2,9% | +12,4% |
| Acumulado | +37,3% | +34,2% | +5,6% | +25,0% |
| Volatilidade | +27,9% | +28,4% | +0,4% | +31,4% |
| Pior queda | -26,9% | -26,9% | +0,0% | -37,0% |
| Sharpe vs CDI | 0,63 | 0,59 | — | — |

Meses em que o top bateu o universo: 34,8%

## Veredito (período de teste)

Top K +30,7% ao ano vs universo +21,0% e CDI líquido +1,8%. A pontuação AGREGOU valor no teste.

## Pilares: correlação da nota com o retorno do mês seguinte (IC)

| Fator | IC treino | IC teste | Sugestão |
|---|---|---|---|
| nota | -0,230 | -0,040 | candidato a retirar ou reduzir peso |
| nota_dividendo | +0,039 | +0,025 | manter |
| nota_eventos | +0,056 | +0,048 | manter |
| nota_momento | -0,183 | -0,121 | candidato a retirar ou reduzir peso |
| nota_qualidade | -0,165 | -0,028 | candidato a retirar ou reduzir peso |
| nota_risco | -0,133 | -0,125 | candidato a retirar ou reduzir peso |
| nota_valor | -0,133 | -0,003 | candidato a retirar ou reduzir peso |

IC > 0: nota maior → retorno maior no mês seguinte. Sugestões são para você decidir; o robô não muda pesos sozinho (evita sobreajuste).

## Limitações

- Universo histórico = empresas que o robô conhece hoje, incluindo deslistadas/ilíquidas; empresas que saíram da bolsa há muitos anos e não estão no cadastro atual podem faltar.
- IF.data sem data de publicação: usa a data-base + atraso do YAML (premissa).
- Proventos e preços da B3; custos aproximados.
