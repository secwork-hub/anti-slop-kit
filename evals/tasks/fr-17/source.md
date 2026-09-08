# Plan de migration de la base de données (v2 -> v3)

## Étape 1 : 2024-11-15 02:00 UTC - Activer le mode de maintenance
- Durée : 5 minutes
- Dépendance : aucune
- Réversion : désactiver le mode de maintenance en 60 secondes

## Étape 2 : 2024-11-15 02:05 UTC - Prendre un instantané de la base de données de production
- Durée : 45 minutes
- Dépendance : Étape 1 terminée
- Réversion : supprimer l'instantané (prend 2 minutes)

## Étape 3 : 2024-11-15 02:50 UTC - Exécuter la migration du schéma
- Durée : 180 minutes
- Dépendance : Étape 2 terminée
- Réversion : restaurer l'instantané (prend 50 minutes, doit se terminer en 2 heures)

## Étape 4 : 2024-11-15 05:50 UTC - Déployer la nouvelle version de l'API
- Durée : 10 minutes
- Dépendance : Étape 3 terminée
- Réversion : annuler le déploiement (prend 3 minutes)

## Étape 5 : 2024-11-15 06:00 UTC - Exécuter la suite de validation des données
- Durée : 30 minutes
- Dépendance : Étape 4 terminée
- Réversion : aucune (déclenche la réversion de l'Étape 3 en cas d'échec)

## Étape 6 : 2024-11-15 06:30 UTC - Désactiver le mode de maintenance
- Durée : 1 minute
- Dépendance : Étape 5 terminée

## Étape 7 : 2024-11-15 06:31 UTC - Notifier les parties prenantes
- Durée : 2 minutes
- Dépendance : Étape 6 terminée

## Étape 8 : 2024-11-15 06:33 UTC - Surveiller les taux d'erreur pendant 4 heures
- Durée : 240 minutes
- Dépendance : Étape 7 terminée
- Réversion : si le taux d'erreur > 1% dans la première heure, déclencher la réversion de l'Étape 3
