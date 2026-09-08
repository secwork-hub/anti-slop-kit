# Vorfallsbericht: Vorfall #INC-2024-447

## Zusammenfassung

Am 2024-03-12 verursachte eine Erschöpfung des Verbindungspools auf der Replik der user-db erhöhte Fehlerraten auf dem Endpunkt /api/users. Der Vorfall dauerte 35 Minuten (von 14:23:01 bis 14:58:00 UTC) und betraf 312 Nutzer mit 1247 fehlgeschlagenen Anfragen.

## Erkennung

- **2024-03-12 14:23:01 UTC:** Die Überwachung erkannte 3 aufeinanderfolgende 5xx-Fehler auf /api/users
- **2024-03-12 14:23:15 UTC:** PagerDuty benachrichtigte den Bereitschaftsingenieur
- **2024-03-12 14:25:00 UTC:** Der Bereitschaftsingenieur bestätigte den Alarm

## Reaktion

- **2024-03-12 14:32:44 UTC:** Die Fehlerrate stieg auf 847 Anfragen/Minute (Baseline: 12 Anfragen/Minute)
- **2024-03-12 14:45:00 UTC:** Ursache identifiziert: Erschöpfung des Verbindungspools auf der Replik der user-db

## Abwehrmaßnahme

- **2024-03-12 14:47:00 UTC:** Abwehrmaßnahme bereitgestellt: Neustart der Pods der user-db (4 Instanzen)
- **2024-03-12 14:52:00 UTC:** 2 Pods wiederhergestellt, die Fehlerrate sank auf 312 Anfragen/Minute
- **2024-03-12 14:58:00 UTC:** Alle 4 Pods wiederhergestellt, die Fehlerrate kehrte zur Baseline zurück (12 Anfragen/Minute)
- **2024-03-12 15:30:00 UTC:** Vorfall als gelöst markiert

## Wirkung

- **2024-03-12 16:00:00 UTC:** Bericht zur Kundenwirkung erstellt
- **Fehlgeschlagene Anfragen:** 1247
- **Betroffene Nutzer:** 312

## Folgemaßnahmen

- **2024-03-13 10:00:00 UTC:** Nachbesprechung des Vorfalls angesetzt
- **2024-03-13 14:00:00 UTC:** Korrektur der Ursache in den Hauptbranch übernommen

## Lehren

1. Die Erschöpfung des Verbindungspools auf der Replik der user-db war die Ursache
2. Der Neustart der Pods war eine wirksame Abwehrmaßnahme (alle 4 erholten sich in 11 Minuten)
3. Die Überwachung erkannte das Problem in 14 Sekunden nach dem ersten Fehler
4. Die vollständige Lösung wurde in 35 Minuten nach der Erkennung erreicht
