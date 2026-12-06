# PINE4 — Banco Pine · notas do modelo

Gerado por `modelos/PINE4/gerar_modelo.py` (dados até o 3T26; preço R$10,53 em 04/12/2026).

## Resultado (v2, 06/12/2026)
- Preço-alvo 12m (g = 3%, escolha do usuário): ver analise.json e aba O que revisar.
- Ke 16,75%; Ke implícito no preço: 32,5% (o mercado não acredita que a rentabilidade dure).
- ROE na perpetuidade = ROE 2035 do modelo (34,8%) — ponto mais frágil: supõe que o spread maduro do privado (20%) se mantém.

## Lógica (v2 — refeito após correção do usuário)
- Carteira = mercado de consignado do BCB (SGS 20576/20577/20578) × participação do Pine; atacado = IPCA + PIB.
- MFB e perdas por produto (atacado calibrado em 2022, público/INSS em 2024, privado = resíduo 2026E); privado converge
  ao nível maduro em 5 anos.
- Pessoal = colaboradores (carteira ÷ produtividade) × custo por pessoa (IPCA + 1% real); adm = % carteira convergindo a 0,75%.
- IR = 45% − JCP (TJLP × PL) − outros benefícios calibrados; dividendos = capital acima da meta de Nível I 10,5%.

## Teste de cenários (faixa Upside−Downside / alvo)
Spread privado 60% · perda privado 40% · participação privado 32% · mercado privado 28% → todos com cenário.

## Correções do usuário (valem sempre)
- Cores da empresa (bordô); cenários só onde importam.
- Toda linha com histórico; nenhuma premissa por média histórica — cada uma com motor econômico; aba Summary (formato Ascenty).
- PINE4: g na perpetuidade = 3% nominal (usuário, para testar a tese de forma conservadora). Padrão geral: modelo nominal.

## Pendências
- Spread/perda reais do privado (teleconferência do 3T26); natureza das "outras despesas" de 2026.
- Prêmio de tamanho 2% e beta 1,0.
