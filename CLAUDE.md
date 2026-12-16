# Comitê Vellus — contexto para o Claude

Lido automaticamente em toda sessão do Claude Code neste repositório. O usuário não precisa repetir o contexto.

## O projeto
- Sistema automático (GitHub Actions, grátis) que ranqueia bancos e transmissoras da B3, monitora a carteira do usuário e entrega tudo pelo Telegram + Excel. Detalhes: `README.md` e `docs/ARQUITETURA.md`.
- Comitê diário em dias úteis (~20h47), vigia de 30 em 30 min, relatório de sábado. Workflows em `.github/workflows/vellus-*.yml`; rodam a partir do `main`.

## Regras fixas
- Falar com o usuário em português do Brasil, sem jargão desnecessário; ele está aprendendo modelagem de bancos e energia, então explique conceitos.
- Repositório **público**: nunca gravar a carteira, tickers da carteira ou qualquer dado pessoal em texto puro (a carteira é cifrada; ver `vellus/carteira/cofre.py`). Não subir arquivos que o usuário mandar (ex.: modelos dele) — extrair só o que for preciso.
- Nada pago: sem APIs pagas, sem LLM pago dentro dos workflows, só fontes gratuitas (CVM, B3, BCB, Tesouro, ANEEL/ONS).
- Desenvolver no branch de trabalho da sessão e levar ao `main` quando o usuário autorizar.
- Antes de commitar: `uv run ruff check`, `uv run mypy vellus`, `uv run pytest -q`.

## Pedidos frequentes
- **"Modela XXXX4" / "revisa o modelo da XXXX4"** → usar a skill `/modelar` (`.claude/skills/modelar/SKILL.md`). O usuário escolhe as empresas; nunca modelar por conta própria. Seguir sempre a seção 0 de `docs/modelagem/PADRAO_MODELO.md` (cores da empresa, cenários só onde importam, toda linha com histórico, premissa com lógica e não média, aba Summary).
- **Ke implícito** em qualquer modelo: sempre pelo método da T&F (célula digitada achada por Atingir Meta para o valuation = preço de hoje; ver seção 0 de `docs/modelagem/PADRAO_MODELO.md`). Macro: Itaú BBA, sem cenários.
- **Mudar indicador, peso, setor** → `config/*.yaml` (explicar o efeito no ranking).
- **"Não recebi a mensagem"** → ver a última execução em Actions (`gh api repos/milani-7/comite-vellus/actions/runs`) e a linha "Telegram: mensagem enviada…" do log.
