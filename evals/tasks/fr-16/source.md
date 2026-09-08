# Contrat de l'API de la passerelle de paiement

## Point de terminaison 1 : POST /v1/charges
- Limite de débit : 100 requêtes par 60 secondes.
- En-têtes obligatoires : `X-API-Key`, `Idempotency-Key`, `Content-Type: application/json`.
- Codes de statut : 201 (Créé), 400 (Requête non valide), 402 (Paiement échoué), 429 (Limite de débit dépassée).

## Point de terminaison 2 : GET /v1/charges/{id}
- Limite de débit : 500 requêtes par 60 secondes.
- En-têtes obligatoires : `X-API-Key`.
- Codes de statut : 200 (OK), 404 (Non trouvé).

## Point de terminaison 3 : POST /v1/refunds
- Limite de débit : 50 requêtes par 60 secondes.
- En-têtes obligatoires : `X-API-Key`, `Idempotency-Key`.
- Codes de statut : 201 (Créé), 400 (Requête non valide).
