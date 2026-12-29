# PoC — webhook → LLM real → persistência (E2E)

- **Hipótese:** um POST de webhook pode ser classificado por um LLM real e
  persistido em CSV, de ponta a ponta, com 1 comando.
- **Critério de aceite:** 3 POSTs reais com resposta 200 e linhas gravadas em
  `resultados.csv`.
- **Execução real (2026-12-29, OpenRouter):**
  - `meu pedido atrasou 5 dias...` → `urgente` (confiança 0.92)
  - `qual o horário de funcionamento?` → `normal` (0.95)
  - `PROMOÇÃO IMPERDÍVEL...` → `spam` (0.98)
  - 3/3 POSTs retornaram 200; CSV com 3 linhas; ~19 s de execução total.
- **Evidência reproduzível:** `python run.py` (requer `OPENROUTER_API_KEY`).
- **Limitação:** persiste em CSV; não valida assinatura de webhook (usar
  `webhook-hmac-validator`).
- **Próximo passo (MVP):** validar assinatura, evitar duplicidade por chave
  (`integracao-resiliente`) e expor painel de consulta.
