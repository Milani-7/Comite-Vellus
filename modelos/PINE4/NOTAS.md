# PINE4 — Banco Pine · notas do modelo

Gerado por `modelos/PINE4/gerar_modelo.py` (dados até o 3T26; preço R$10,53 em 04/12/2026).

## Resultado (06/12/2026)
- Preço-alvo 12m: Base R$20,82 (+98%) · Upside R$37,62 · Downside R$5,20. Preço justo R$18,73.
- Ke 16,75% (NTN-B + IPCA + beta 1,0 × 3% + prêmio de tamanho 2%). Ke implícito no preço: 23,2%.
- Mercado precifica que a NIM/ROE atuais (~40%) não duram; o modelo assume convergência para ROE ~22% em 2035 e 20% na perpetuidade.

## Premissas principais
- Carteira +28% (2027) caindo a 9%; NIM 12,5% → 10%; custo de crédito 6,0% → 5,0% da carteira média.
- Payout 35% → 55%; Nível I mínimo 9,5% (check Ok em todos os anos); securitizações não modeladas (upside).

## Teste de cenários (troca uma premissa por vez, faixa Upside−Downside / alvo)
NIM 58% · custo de crédito 40% · carteira 35% · ROE LP 33% → todos > 5%, todos com cenário.
Sem cenário: despesas, IR, payout, g (impacto < R$1/ação).

## Correções do usuário
- (herdadas) cores da empresa (bordô); cenários só onde o teste mostra impacto > ~5%.

## Pendências
- Transcrição da teleconferência do 3T26 (não está na base).
- Validar prêmio de tamanho de 2% e beta 1,0 (beta medido é baixo por iliquidez).
