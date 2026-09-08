# API de la passerelle de paiement : guide d'implémentation du client

Ce document décrit les trois points de terminaison principaux de l'API que tu utiliseras pour t'intégrer à notre passerelle de paiement.

## Créer des paiements

Utilise `POST /v1/charges` pour créer un nouveau paiement.

**Important :** Tu peux effectuer jusqu'à 100 requêtes par minute. Si tu dépasses cette limite, tu recevras une erreur 429.

**En-têtes obligatoires :**
- `X-API-Key` : Ta clé d'API
- `Idempotency-Key` : Une clé unique pour éviter les paiements en double
- `Content-Type: application/json`

**Codes de réponse :**
- `201` : Paiement créé avec succès
- `400` : Ta requête n'était pas valide (vérifie les paramètres)
- `402` : Paiement échoué (p. ex., fonds insuffisants)
- `429` : Limite de débit dépassée (attends et réessaie)

## Obtenir les détails d'un paiement

Utilise `GET /v1/charges/{id}` pour obtenir les détails d'un paiement existant.

**Limite de débit :** 500 requêtes par minute.

**En-têtes obligatoires :**
- `X-API-Key` : Ta clé d'API

**Codes de réponse :**
- `200` : Paiement trouvé
- `404` : Paiement non trouvé (vérifie l'ID)

## Créer des remboursements

Utilise `POST /v1/refunds` pour rembourser un paiement antérieur.

**Important :** Tu peux effectuer jusqu'à 50 requêtes par minute.

**En-têtes obligatoires :**
- `X-API-Key` : Ta clé d'API
- `Idempotency-Key` : Une clé unique pour éviter les remboursements en double

**Codes de réponse :**
- `201` : Remboursement créé avec succès
- `400` : Ta requête n'était pas valide
