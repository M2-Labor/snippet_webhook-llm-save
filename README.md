# webhook-llm-save

![Banner](assets/banner.svg)

[![CI](https://github.com/M2-Labor/snippet_webhook-llm-save/actions/workflows/ci.yml/badge.svg)](https://github.com/M2-Labor/snippet_webhook-llm-save/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE) ![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![Tests](https://img.shields.io/badge/tests-6%20passed-brightgreen) ![PoC](https://img.shields.io/badge/PoC-validado-blue)

Recebe POST de webhook, classifica texto via LLM e persiste em CSV.

Fecha o ciclo: **webhook → LLM → persistência** (o que os snippets 02 e 03 fizeram separado).

## Em 30 segundos

- **Problema:** um evento externo precisa ser classificado por IA e virar dado persistido sem script manual.
- **Decisão:** receber POST de webhook, classificar via LLM e gravar CSV em um fluxo único reproduzível.
- **Prova:** demo E2E com 1 comando + testes offline do fluxo.
- **Limitação:** persiste em CSV e não valida assinatura do webhook (ver `webhook-hmac-validator`).

## Pré-requisito

Chave da OpenRouter em `OPENROUTER_API_KEY` (veja `.env.example`).

## Rodar (demo automático — 1 comando)

```bash
pip install -r requirements.txt
```

**Linux/macOS:**

```bash
export OPENROUTER_API_KEY="sk-or-v1-..."
python run.py
```

**Windows (PowerShell):**

```powershell
$env:OPENROUTER_API_KEY="sk-or-v1-..."
python run.py
```

O `run.py` cria o venv, instala dependências, sobe o servidor em background, envia 3 POSTs de teste, imprime o CSV gerado e encerra o servidor.

## Rodar (manual — 2 terminais)

```bash
# Terminal 1
python webhook_llm_save.py

# Terminal 2
curl -X POST http://localhost:8000/webhook \
  -H "Content-Type: application/json" \
  -d '{"texto": "meu pedido atrasou 5 dias"}'
```

## O que prova

- Fluxo **webhook → LLM → persistência em CSV** end-to-end
- Validação de payload: campo `texto` obrigatório → 400 se ausente/inválido
- Rejeita rota inexistente → 404
- Reusa o schema Pydantic dos snippets 03/04 (mesma validação)
- Trata `APIError` (rede, rate limit) com 500 e log
- **Automação cross-platform via `run.py`** (7 etapas: venv, install, server, wait, POSTs, CSV, stop)

## Output real

```text
[1/3] POST {"texto": "meu pedido atrasou 5 dias e ninguém responde"}
WEBHOOK PROCESSADO: {"texto": "meu pedido atrasou 5 dias e ninguém responde", "categoria": "urgente", "confianca": 0.92}
       → 200 {"texto": "meu pedido atrasou 5 dias e ninguém responde", "categoria": "urgente", "confianca": 0.92}

[2/3] POST {"texto": "qual o horário de funcionamento?"}
WEBHOOK PROCESSADO: {"texto": "qual o horário de funcionamento?", "categoria": "normal", "confianca": 0.95}
       → 200 {"texto": "qual o horário de funcionamento?", "categoria": "normal", "confianca": 0.95}

[3/3] POST {"texto": "PROMOÇÃO IMPERDÍVEL clique aqui e ganhe prêmio"}
WEBHOOK PROCESSADO: {"texto": "PROMOÇÃO IMPERDÍVEL clique aqui e ganhe prêmio", "categoria": "spam", "confianca": 0.97}
       → 200 {"texto": "PROMOÇÃO IMPERDÍVEL clique aqui e ganhe prêmio", "categoria": "spam", "confianca": 0.97}

[run] conteúdo de resultados.csv:
timestamp,texto,categoria,confianca
2026-12-27T18:07:06+00:00,meu pedido atrasou 5 dias e ninguém responde,urgente,0.92
2026-12-27T18:07:10+00:00,qual o horário de funcionamento?,normal,0.95
2026-12-27T18:07:13+00:00,PROMOÇÃO IMPERDÍVEL clique aqui e ganhe prêmio,spam,0.97

[run] servidor encerrado
```

## Análise

**Os 3 POSTs retornaram `200` com a categoria correta na primeira tentativa**: `urgente` (pedido atrasado), `normal` (dúvida de horário), `spam` (promoção suspeita). Confiança do modelo ficou entre `0.92` e `0.97` — nenhum caso ambíguo.

**O CSV foi criado com header correto** (`timestamp,texto,categoria,confianca`) e uma linha por POST, na ordem em que os requests chegaram. O `timestamp` em ISO-8601 UTC (`timespec="seconds"`) facilita parse posterior.

**O servidor foi encerrado limpo** via `terminate()` após o `wait_server()` e os POSTs. O CSV foi lido antes do shutdown, então não houve perda de dados.

**Observação sobre determinismo:** no `llm-structured-output`, `"meu pedido atrasou 5 dias"` retornou confiança `0.95` (urgente); aqui retornou `0.92` (urgente). Mesmo prompt, mesmo modelo, `temperature=0` — o provedor ainda varia. Isso reforça a limitação já documentada no `prompt-ab-test`: `temperature=0` reduz, mas não elimina variabilidade.

**O que isso mostra:** o ciclo webhook → LLM → CSV funciona de ponta a ponta, com validação de contrato (Pydantic) e tratamento de erro (`APIError` → `500`). É a base para qualquer automação real que conecte um gatilho externo a uma classificação e persistência.

## Limitação

- Servidor single-threaded (`HTTPServer` bloqueante) — 1 request por vez
- Sem retry em rate limit do LLM
- Sem idempotência — se o mesmo webhook chegar 2×, grava 2 linhas no CSV
- CSV append-only (cresce indefinidamente; em produção seria SQLite/Postgres)
- Sem validação de assinatura HMAC (webhook de pagamento precisaria — ver `webhook-hmac-validator`)
- `run.py` mata o servidor com `terminate()` — se algo falhar no meio, o CSV pode ficar parcial

## Estrutura

```text
05-webhook-llm-save/
├── webhook_llm_save.py  # servidor HTTP + LLM + persistência CSV
├── run.py               # orquestrador end-to-end (venv + server + POST + CSV)
├── requirements.txt     # openai, pydantic
├── .env.example         # OPENROUTER_API_KEY, MODELO, PORT
├── .gitignore           # .env, .venv/, resultados.csv
└── README.md
```
