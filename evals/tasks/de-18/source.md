# Zeitleiste des Vorfalls #INC-2024-447

- 2024-03-12 14:23:01 UTC: Die Überwachung erkennt 3 aufeinanderfolgende 5xx-Fehler auf /api/users
- 2024-03-12 14:23:15 UTC: PagerDuty benachrichtigt den Bereitschaftsingenieur
- 2024-03-12 14:25:00 UTC: Der Bereitschaftsingenieur bestätigt den Alarm
- 2024-03-12 14:32:44 UTC: Die Fehlerrate steigt auf 847 Anfragen/Minute (Baseline: 12 Anfragen/Minute)
- 2024-03-12 14:45:00 UTC: Ursache identifiziert: Erschöpfung des Verbindungspools auf der Replik der user-db
- 2024-03-12 14:47:00 UTC: Abwehrmaßnahme bereitgestellt: Neustart der Pods der user-db (4 Instanzen)
- 2024-03-12 14:52:00 UTC: 2 Pods wiederhergestellt, die Fehlerrate sinkt auf 312 Anfragen/Minute
- 2024-03-12 14:58:00 UTC: Alle 4 Pods wiederhergestellt, die Fehlerrate kehrt zur Baseline zurück (12 Anfragen/Minute)
- 2024-03-12 15:30:00 UTC: Vorfall als gelöst markiert
- 2024-03-12 16:00:00 UTC: Bericht zur Kundenwirkung erstellt: 1247 fehlgeschlagene Anfragen, 312 betroffene Nutzer
- 2024-03-13 10:00:00 UTC: Nachbesprechung des Vorfalls angesetzt
- 2024-03-13 14:00:00 UTC: Korrektur der Ursache in den Hauptbranch übernommen
