# Comitê Vellus — robô de análise de ações

Roda sozinho na nuvem (GitHub), de segunda a sexta às 19h, e te manda no **Telegram**:

- 💼 **Carteira:** valor, variação do dia, retorno desde a compra e **cota contra o CDI** desde o início
- 🚨 **Alertas:** quedas fortes, ou uma ação sua indo para SAIR ou para veto
- 🎯 **Oportunidades:** ações em COMPRAR (🆕 nas que entraram hoje)
- 🔄 **Mudanças** de classificação desde o dia anterior
- 📰 **Eventos na CVM:** fatos relevantes e resultados trimestrais recém-divulgados
- 🆕 **Empresas novas** no setor, descobertas no cadastro da CVM
- 🧪 **Backtest** de 5 anos (todo dia 1º)
- 🩺 **Saúde do robô:** o que falhou e quais indicadores ficaram sem dado
- 📎 Excel completo anexado

**Nada é digitado à mão.** Empresas, demonstrações financeiras, médias históricas, Basileia, recuperação judicial, eventos e preços são buscados sozinhos. Suas compras e vendas você informa por mensagem no Telegram. O robô só analisa: não envia ordens e não acessa sua corretora.

---

## Ativação (uma vez só, ~20 minutos)

### 1. Robô do Telegram
1. No Telegram, abra o **@BotFather**, mande `/newbot`, escolha um nome e um usuário terminado em "bot".
2. Guarde o **token** que ele devolve (algo como `123456:ABC-DEF...`).
3. Abra o seu robô e mande "oi". Sem essa primeira mensagem, ele não consegue te escrever.
4. Abra o **@userinfobot**, mande `/start` e anote o número em **Id**: é o seu **chat ID**.

### 2. Repositório no GitHub
1. Em github.com, crie um repositório **privado** (New repository → Private). Ele precisa ser privado porque guarda a sua carteira.
2. Clique em **uploading an existing file** e arraste **todo o conteúdo** desta pasta, incluindo a pasta oculta `.github`. Para ver pastas ocultas: no Windows, menu Exibir → Itens ocultos; no Mac, Cmd+Shift+Ponto.
3. Clique em **Commit changes**.

### 3. Senhas e permissões
1. **Settings → Secrets and variables → Actions → New repository secret.** Crie dois segredos:
   - `TELEGRAM_TOKEN` (o token do BotFather)
   - `TELEGRAM_CHAT_ID` (o seu Id)
2. **Settings → Actions → General → Workflow permissions:** marque **Read and write permissions** e salve. Sem isso, o robô não consegue guardar o histórico nem a sua carteira.

### 4. Primeira execução
1. Aba **Actions → Comitê Vellus diário → Run workflow**, marque **backtest** e clique em Run.
2. A primeira execução leva de 15 a 30 minutos, porque baixa 6 anos de demonstrações da CVM. As seguintes levam poucos minutos, porque só baixam o que mudou.
3. A mensagem chega no Telegram. Leia primeiro a seção **🩺 Saúde do robô**.

Pronto. A partir daí tudo é automático.

---

## Uso no dia a dia (pelo Telegram)

| Comando | O que faz |
|---|---|
| `/compra ITUB4 10 37,50` | registra a compra, com a data de hoje |
| `/compra ITUB4 10 37,50 27/10/2026` | registra com outra data |
| `/venda ITUB4 5 41,00` | registra a venda (não deixa vender o que você não tem) |
| `/carteira` | mostra posições e preço médio |
| `/desfazer` | apaga a última transação |
| `/ajuda` | lista os comandos |

Os comandos são lidos **de hora em hora, das 8h às 20h**. A confirmação chega em até 1 hora.

---

## Como o comitê decide

Cada setor tem **8 indicadores**, divididos em 3 pilares:

| Pilar | Bancos | Tecnologia |
|---|---|---|
| Qualidade | ROE 12m, tendência do ROE, eficiência | Crescimento da receita, margem EBITDA, tendência da margem, ROIC |
| Solidez | Basileia, Capital Principal, tendência do custo do crédito | Dív. líq./EBITDA, cobertura de juros, conversão de caixa |
| Preço | P/VP vs média de 5 anos, dividend yield | EV/EBITDA vs média de 5 anos |

- **Pontuação híbrida:** cada indicador vale 0 a 2 pontos, pela média de duas réguas: a absoluta (`config.yaml`) e a posição da empresa entre os pares do setor. Assim o comitê não trava em anos ruins para o setor inteiro.
- **Nota de 0 a 10:**
  - **7 ou mais:** COMPRAR
  - **4 a 6,9:** MANTER
  - **abaixo de 4:** SAIR/EVITAR
- **Vetos:** COMPRAR exige pilar Solidez com pelo menos 50% dos pontos e liquidez de pelo menos R$ 1 milhão por dia. Sem isso, a ação vira "MANTER (VETO ...)".
- **SAIR (ALERTA)** sobrepõe a nota quando aparece:
  - recuperação judicial no cadastro da CVM;
  - prejuízo no trimestre;
  - Basileia abaixo de 11,5% ou custo do crédito subindo há 2 trimestres (bancos);
  - cobertura de juros abaixo de 1,5x, dívida/EBITDA acima de 3x ou queima de caixa (tecnologia).

"COMPRAR" significa "vale escrever a tese". A decisão é sua.

## De onde vêm os dados

| Dado | Fonte (gratuita, oficial) |
|---|---|
| Lista de empresas, setor, situação, recuperação judicial | CVM: cadastro de companhias abertas |
| Ticker de cada empresa | CVM: formulário FCA |
| Receita, EBIT, lucro, dívida, caixa, PL, fluxo de caixa (6 anos) | CVM: ITR e DFP |
| Médias de 5 anos de P/VP e EV/EBITDA | Calculadas com fundamentos da CVM e preços históricos |
| Basileia e Capital Principal | Banco Central: IF.data |
| CDI | Banco Central: SGS |
| Preços, volume e dividendos | Yahoo Finance |
| Fatos relevantes e resultados novos | CVM: IPE e ITR/DFP |

Quando uma fonte falha, o robô usa a última cópia salva, segue com o resto e avisa na **🩺 Saúde do robô**. Se a execução inteira quebrar, chega um "❌" no Telegram com o link do erro.

## Ajustes

- **Regras do comitê:** `config.yaml` (limites, vetos, modo de pontuação, alertas).
- **Lista inicial de empresas:** `universo.csv`. Empresas novas da CVM entram sozinhas.
- **Pausar:** em Actions, abra o workflow, clique em ⋯ e escolha **Disable workflow**.
- **Excel de dias anteriores:** em Actions, abra a execução do dia e veja Artifacts (guardados por 90 dias).

## Limitações honestas
- **Backtest:** usa as empresas de hoje. Quem saiu da bolsa não entra, e isso deixa o resultado um pouco otimista.
- **Contas de bancos na CVM** (eficiência, custo do crédito) são lidas pela descrição da conta. Se um banco usar um nome diferente, o indicador aparece como sem dado na aba Saúde. Me mande o Excel que eu ajusto.

## Teste local (opcional)
```
pip install -r requirements.txt
python testes.py                  # testes com arquivos no formato oficial
python comite.py --demo --backtest # robô inteiro com dados fictícios
```
