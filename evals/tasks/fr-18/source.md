# Chronologie de l'incident #INC-2024-447

- 2024-03-12 14:23:01 UTC : La surveillance détecte 3 erreurs 5xx consécutives sur /api/users
- 2024-03-12 14:23:15 UTC : PagerDuty alerte l'ingénieur d'astreinte
- 2024-03-12 14:25:00 UTC : L'ingénieur d'astreinte confirme l'alerte
- 2024-03-12 14:32:44 UTC : Le taux d'erreur monte à 847 requêtes/minute (référence : 12 requêtes/minute)
- 2024-03-12 14:45:00 UTC : Cause racine identifiée : épuisement du pool de connexions sur la réplique de user-db
- 2024-03-12 14:47:00 UTC : Mesure d'atténuation déployée : redémarrer les pods de la réplique de user-db (4 instances)
- 2024-03-12 14:52:00 UTC : 2 pods récupérés, le taux d'erreur descend à 312 requêtes/minute
- 2024-03-12 14:58:00 UTC : Les 4 pods récupérés, le taux d'erreur revient à la référence (12 requêtes/minute)
- 2024-03-12 15:30:00 UTC : Incident marqué comme résolu
- 2024-03-12 16:00:00 UTC : Rapport d'impact client généré : 1247 requêtes échouées, 312 utilisateurs affectés
- 2024-03-13 10:00:00 UTC : Réunion de postmortem planifiée
- 2024-03-13 14:00:00 UTC : Correction de la cause racine fusionnée dans la branche principale
