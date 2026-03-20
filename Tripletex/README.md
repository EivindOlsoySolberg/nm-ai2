# Tripletex Agent

AI-agent for Tripletex-konkurransen med modulr arkitektur, LLM-basert planlegging og en kontrollert execution engine.

## Arkitektur

Koden er delt i klare lag:

- `app/domain/`: domeneobjekter og feilklasser
- `app/files/`: decoding av base64, PDF-tekstuttrekk og image-vedlegg
- `app/llm/`: strukturert OpenAI-planlegger via Responses API
- `app/planning/`: planbygging og deterministisk fallback
- `app/validation/`: validering av plan og selektiv verifisering
- `app/api/`: Tripletex-klient med auth, retry og feilparsing
- `app/execution/`: execution engine som bruker ids fra tidligere steg
- `app/application/`: orkestrering fra request til ferdig solve
- `app/main.py`: FastAPI-endepunkt

Flyt:

1. `/solve` mottar prompt, filer og Tripletex-credentials
2. filer dekodes og tekstuttrekk/vision-input klargjores
3. LLM lager en strukturert execution plan
4. fallback-planlegger tar over hvis LLM ikke er tilgjengelig
5. planen valideres
6. execution engine kjorer plansteg med Tripletex-klienten
7. responsen returnerer alltid `{"status":"completed"}`

## Modellvalg

Standardmodellen er `gpt-5.4`, konfigurert via `OPENAI_MODEL`.

Begrunnelse:

- GPT-5-serien er OpenAIs anbefalte modellfamilie for avanserte agentiske arbeidsflyter og strukturert output
- Responses API med `json_schema` gir streng, maskinlesbar planoutput
- image-input kan sendes inn direkte i samme planning request for vedlegg som er bilder

Kilder:

- OpenAI Structured Outputs: https://platform.openai.com/docs/guides/structured-outputs
- OpenAI API reference for JSON schema output: https://platform.openai.com/docs/api-reference/chat/create-chat-completion

## Kom i gang

```powershell
cd C:\Users\47984\nm-ai2\Tripletex
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .[dev]
pytest
uvicorn app.main:app --reload
```

## Miljovariabler

Eksempel finnes i `.env.example`.

```text
TRIPLETEX_AGENT_API_KEY=
TRIPLETEX_VERIFY_TLS=true
OPENAI_API_KEY=
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-5.4
OPENAI_TIMEOUT_SECONDS=45
TRIPLETEX_TIMEOUT_SECONDS=20
TRIPLETEX_MAX_RETRIES=1
```

## Stottede task-monstrer

Den nye kjernen dekker eksplisitt:

- create employee
- update employee
- create customer
- update customer
- create product
- create project
- create department
- create order
- create invoice
- create payment via voucher workflow
- create travel expense
- update travel expense
- delete travel expense
- delete voucher

For en mer presis status over hva som er `Supported`, `Partial` og `Unsupported`, se [COVERAGE.md](C:\Users\47984\nm-ai2\Tripletex\COVERAGE.md).

Planlaget stotter ogsa multi-step linking, for eksempel:

- `ensure customer`
- `ensure product`
- `create order`
- `create invoice`

## Filer og vedlegg

Vedlegg behandles slik:

- `text/*`: tekst leses direkte
- `application/pdf`: tekst trekkes ut med `pypdf`
- `image/*`: sendes videre som data URL til LLM-planleggeren

Dette gir en enkel, utvidbar bane for PDF og bildeforstaelse uten aa blande parsing og execution.

## Testing

Testene dekker ende-til-ende-flyter med mocket Tripletex transport:

- employee
- invoice
- payment
- project

Kjor:

```powershell
pytest
```

Na-varende lokal teststatus er `50 passed`.

## Lokale fixture-kall

Eksempel mot lokal server:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/solve `
  -ContentType 'application/json' `
  -InFile .\fixtures\sample_request.json
```

## Postman

Ja, endpointene kan testes med Postman. Jeg bruker vanligvis `pytest`, `httpx` og små smoke-skript her fordi de er enklere å automatisere i terminal, men jeg la også inn en Postman collection du kan importere:

- `postman/tripletex-agent.postman_collection.json`
- `postman/tripletex-agent.local.postman_environment.json`

Collectionen inneholder:

- `GET /health`
- `POST /solve`

Den har også innebygde Postman-tester som verifiserer:

- at `GET /health` svarer `200` og returnerer `{"status":"ok"}`
- at `POST /solve` svarer `200` og returnerer nøyaktig `{"status":"completed"}`

Sett disse variablene i Postman-environmentet:

- `base_url`
- `agent_api_key`
- `tripletex_base_url`
- `tripletex_session_token`

Hvis du vil teste lokalt, peker `base_url` som standard til `http://127.0.0.1:8000`.

## Viktige designvalg

- prompten kalles aldri direkte mot Tripletex API
- LLM lager kun plan, ikke HTTP-kall
- executor bruker ids fra tidligere responses for aa unnga ekstra GETs
- delete-operasjoner er idempotente nok til aa unnga unodige 4xx
- verifisering er minimal som standard, men kan slas pa per steg eller per plan
- fallback-planleggeren gir grunnleggende robusthet hvis LLM eller API-nokkel mangler
