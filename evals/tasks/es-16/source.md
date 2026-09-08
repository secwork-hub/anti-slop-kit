# Contrato de la API de la Pasarela de Pagos

## Punto final 1: POST /v1/charges
- Límite de frecuencia: 100 solicitudes por 60 segundos.
- Encabezados obligatorios: `X-API-Key`, `Idempotency-Key`, `Content-Type: application/json`.
- Códigos de estado: 201 (Creado), 400 (Solicitud no válida), 402 (Pago fallido), 429 (Límite de frecuencia excedido).

## Punto final 2: GET /v1/charges/{id}
- Límite de frecuencia: 500 solicitudes por 60 segundos.
- Encabezados obligatorios: `X-API-Key`.
- Códigos de estado: 200 (OK), 404 (No encontrado).

## Punto final 3: POST /v1/refunds
- Límite de frecuencia: 50 solicitudes por 60 segundos.
- Encabezados obligatorios: `X-API-Key`, `Idempotency-Key`.
- Códigos de estado: 201 (Creado), 400 (Solicitud no válida).
