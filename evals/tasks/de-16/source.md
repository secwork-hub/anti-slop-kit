# Schnittstellenvertrag des Zahlungsgateways

## Endpunkt 1: POST /v1/charges
- Ratenlimit: 100 Anfragen pro 60 Sekunden.
- Erforderliche Header: `X-API-Key`, `Idempotency-Key`, `Content-Type: application/json`.
- Statuscodes: 201 (Erstellt), 400 (Ungültige Anfrage), 402 (Zahlung fehlgeschlagen), 429 (Ratenlimit überschritten).

## Endpunkt 2: GET /v1/charges/{id}
- Ratenlimit: 500 Anfragen pro 60 Sekunden.
- Erforderliche Header: `X-API-Key`.
- Statuscodes: 200 (OK), 404 (Nicht gefunden).

## Endpunkt 3: POST /v1/refunds
- Ratenlimit: 50 Anfragen pro 60 Sekunden.
- Erforderliche Header: `X-API-Key`, `Idempotency-Key`.
- Statuscodes: 201 (Erstellt), 400 (Ungültige Anfrage).
