---
name: modelar
description: Monta ou revisa o modelo de projeção e valuation (Excel) de uma empresa escolhida pelo usuário, no padrão de formatação dele. Use quando o usuário pedir "modela TICKER", "faz o modelo da ...", "revisa o modelo da ... com o novo trimestre" ou "muda a premissa X do modelo de ...".
---

# Modelar uma empresa

Argumento: ticker (ex.: `ITUB4`) e, opcionalmente, o que fazer (novo modelo, revisão com trimestre novo, mudar premissa).

## Antes de começar
1. Ler `docs/modelagem/PADRAO_MODELO.md` (formatação e estrutura obrigatórias) e o guia do setor em `docs/modelagem/` (bancos ou transmissão), se existir.
2. Ver se já existe `modelos/<TICKER>/`: se sim, é **revisão** — ler `modelos/<TICKER>/NOTAS.md` (premissas e correções que o usuário já fez; respeitar sempre) e só mudar o necessário.

## Base de documentos
3. Montar/atualizar `modelos/<TICKER>/docs/` com os documentos da CVM (ITR/DFP com notas explicativas, releases, apresentações, fatos relevantes, formulário de referência) dos últimos 5 anos, em texto pesquisável. Teleconferências: tentar o site de RI; se não houver, pedir ao usuário que anexe.
4. Consultar a base sempre citando documento + trimestre + página.

## Modelo
5. Histórico (uma aba `Histórico`) + FSM (histórico + projeção; ~5 anos para empresa madura, 10 só se ainda muda de patamar) + Build Up (ou `Contratos` em transmissão) + valuation do setor.
6. Cores = identidade visual da empresa (`estilo.usar_cores`). Cenários Base/Upside/Downside só nas premissas que, testadas uma a uma, mudam o preço-alvo em mais de ~5%; as demais são premissa única.
7. Toda premissa em azul/amarelo com fonte e confiança por extenso (alta/média/baixa, sem emoji) na coluna "Fonte / nota". Fórmulas vivas, checks fechando.
7b. **Regras fixas do usuário (seção 0 do PADRAO_MODELO.md)**: toda linha com histórico e variações ao lado da projeção; nenhuma premissa por média/variação histórica — cada uma com motor econômico e nível maduro justificado na nota; aba `Summary` primeiro, no formato da Ascenty, com indicadores do setor. Layout do Histórico conforme a revisão do usuário no ITUB4 (seção 0, "Layout do Histórico"): Organization primeiro, 5 anos + UDM, linha de análise + linha em branco, DRE montada pelos drivers, inputs reportados no fim com check.
8. Abas de texto só `Organization` (legenda + mapa das abas) e `Revisão` (premissas por impacto no preço-alvo + roteiro com checklist). Ke implícito sempre por Atingir Meta, no método da T&F (seção 0 do PADRAO_MODELO.md); macro = Itaú BBA sem cenários.
9. Checagens: balanço fecha, caixa fecha, ROE/TIR coerentes com o histórico e com a NTN-B, comparação com consenso quando houver.

## Entrega
9. Salvar `modelos/<TICKER>/<TICKER>_modelo_<AAAA-MM-DD>.xlsx` e atualizar `NOTAS.md` (premissas principais, correções do usuário, pendências).
10. Responder ao usuário em português: preço-alvo por cenário, upside, as 5 premissas que mais importam e o que ele deve revisar. Enviar o Excel com SendUserFile.
11. Correções do usuário ("usa 3,5% de custo de crédito") vão para `NOTAS.md` para valerem nas próximas revisões.
