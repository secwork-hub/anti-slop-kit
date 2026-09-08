# Postmortem : incident #INC-2024-447

## Résumé

Le 2024-03-12, un épuisement du pool de connexions sur la réplique de user-db a provoqué des taux d'erreur élevés sur le point de terminaison /api/users. L'incident a duré 35 minutes (de 14:23:01 à 14:58:00 UTC) et a affecté 312 utilisateurs avec 1247 requêtes échouées.

## Détection

- **2024-03-12 14:23:01 UTC :** La surveillance a détecté 3 erreurs 5xx consécutives sur /api/users
- **2024-03-12 14:23:15 UTC :** PagerDuty a alerté l'ingénieur d'astreinte
- **2024-03-12 14:25:00 UTC :** L'ingénieur d'astreinte a confirmé l'alerte

## Réponse

- **2024-03-12 14:32:44 UTC :** Le taux d'erreur est monté à 847 requêtes/minute (référence : 12 requêtes/minute)
- **2024-03-12 14:45:00 UTC :** Cause racine identifiée : épuisement du pool de connexions sur la réplique de user-db

## Atténuation

- **2024-03-12 14:47:00 UTC :** Mesure d'atténuation déployée : redémarrer les pods de la réplique de user-db (4 instances)
- **2024-03-12 14:52:00 UTC :** 2 pods récupérés, le taux d'erreur est descendu à 312 requêtes/minute
- **2024-03-12 14:58:00 UTC :** Les 4 pods récupérés, le taux d'erreur est revenu à la référence (12 requêtes/minute)
- **2024-03-12 15:30:00 UTC :** Incident marqué comme résolu

## Impact

- **2024-03-12 16:00:00 UTC :** Rapport d'impact client généré
- **Requêtes échouées :** 1247
- **Utilisateurs affectés :** 312

## Actions de suivi

- **2024-03-13 10:00:00 UTC :** Réunion de postmortem planifiée
- **2024-03-13 14:00:00 UTC :** Correction de la cause racine fusionnée dans la branche principale

## Leçons apprises

1. L'épuisement du pool de connexions sur la réplique de user-db était la cause racine
2. Redémarrer les pods était une mesure d'atténuation efficace (les 4 ont récupéré en 11 minutes)
3. La surveillance a détecté le problème en 14 secondes après la première erreur
4. La résolution complète a été atteinte en 35 minutes après la détection
