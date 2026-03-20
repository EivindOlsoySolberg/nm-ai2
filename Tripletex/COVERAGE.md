# Tripletex Coverage Matrix

Dette dokumentet viser hva agenten faktisk stotter na, hva som er delvis stottet, og hva som med vilje er avvist i fallback-planleggeren.

Statusnivaer:

- `Supported`: dekket av planner + execution + tester
- `Partial`: noe stotte finnes, men ekte Tripletex-regler eller variasjoner er fortsatt usikre
- `Unsupported`: fallback-planleggeren avviser dette med vilje for a unnga feil API-kall

## Supported

| Task family | Status | Notes |
| --- | --- | --- |
| Create employee | Supported | Testet ende-til-ende lokalt |
| Update employee | Supported | Fallback + validator + execution stotter dette |
| Create customer | Supported | Org.nr-stotte finnes |
| Update customer | Supported | Lookup med org.nr og feltoppdatering |
| Create product | Supported | Enkel create-flow |
| Create project | Supported | Sikret customer-linking og manager-precheck |
| Create department | Supported | Enkel create-flow |
| Create order | Supported | Ensure customer + ensure product + create order |
| Create invoice | Supported | Ensure customer + ensure product + order + invoice |
| Create payment | Supported | Mappes til voucher-workflow |
| Create travel expense | Supported | Enkel create-flow |
| Update travel expense | Supported | Oppslag + update |
| Delete travel expense | Supported | Oppslag/id-basert delete |
| Delete voucher | Supported | Oppslag/id-basert delete |

## Partial

| Task family | Status | Notes |
| --- | --- | --- |
| Project manager assignment | Partial | Precheck finnes, men ekte konto-tilgang varierer |
| Multilingual prompts | Partial | Mange ordlister fungerer, men full dekning over 7 sprak er ikke bevist |
| Attachment-driven tasks | Partial | PDF/image pipeline finnes, men ekte konkurransevedlegg er ikke bredt testet |
| Payment/voucher variations | Partial | Grunnflyt finnes, men flere regnskapsvarianter kan mangle |
| LLM planning path | Partial | Infrastruktur finnes, men fallback er fortsatt den mest beviste banen |

## Unsupported

Disse er forelopig markert som `unsupported` i fallback-planleggeren for a unnga at agenten later som den kan noe execution-laget ikke stotter trygt.

| Task family | Status | Why |
| --- | --- | --- |
| Delete employee | Unsupported | Ikke bekreftet som trygg/supported API-flyt |
| Delete customer | Unsupported | Ikke bekreftet som trygg/supported API-flyt |
| Update product | Unsupported | Ikke bekreftet som trygg/supported API-flyt |
| Update project | Unsupported | Ikke bekreftet som trygg/supported API-flyt |
| Delete project | Unsupported | Ikke bekreftet som trygg/supported API-flyt |
| Update department | Unsupported | Ikke bekreftet som trygg/supported API-flyt |
| Delete order | Unsupported | Ikke bekreftet som trygg/supported API-flyt |
| Delete invoice | Unsupported | Ikke bekreftet som trygg/supported API-flyt |

## Testing Confidence

Na-varende lokal teststatus:

- planner/fallback: godt dekket
- validator: godt dekket
- `/solve` endpoint: godt dekket for success og error handling
- execution med mock transport: godt dekket for kjerneflyter
- ekte Tripletex sandbox/proxy: delvis testet, ikke full matrise

## Recommended Next Priorities

1. Bekreft hvilke update/delete-endepunkter som faktisk fungerer i ekte Tripletex sandbox før de gjeninnfores.
2. Utvid ekte sandbox-tester for customer, invoice, payment og project-varianter.
3. Bygg en enkel task-suite med representative prompts pa flere sprak.
4. Stram inn unsafe retry for write-operasjoner hvis vi ser duplikat-risiko i ekte miljo.
5. Legg til eksplisitte workflows for correction/reversal-oppgaver etter at API-kontraktene er bekreftet.
