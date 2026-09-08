# Migrationsplan der Datenbank (v2 -> v3)

## Schritt 1: 2024-11-15 02:00 UTC - Wartungsmodus aktivieren
- Dauer: 5 Minuten
- Abhängigkeit: keine
- Rücksetzung: Wartungsmodus in 60 Sekunden deaktivieren

## Schritt 2: 2024-11-15 02:05 UTC - Schnappschuss der Produktionsdatenbank erstellen
- Dauer: 45 Minuten
- Abhängigkeit: Schritt 1 abgeschlossen
- Rücksetzung: Schnappschuss löschen (dauert 2 Minuten)

## Schritt 3: 2024-11-15 02:50 UTC - Schemamigration ausführen
- Dauer: 180 Minuten
- Abhängigkeit: Schritt 2 abgeschlossen
- Rücksetzung: Schnappschuss wiederherstellen (dauert 50 Minuten, muss in 2 Stunden abgeschlossen sein)

## Schritt 4: 2024-11-15 05:50 UTC - Neue Version der API bereitstellen
- Dauer: 10 Minuten
- Abhängigkeit: Schritt 3 abgeschlossen
- Rücksetzung: Bereitstellung zurücknehmen (dauert 3 Minuten)

## Schritt 5: 2024-11-15 06:00 UTC - Validierungssuite der Daten ausführen
- Dauer: 30 Minuten
- Abhängigkeit: Schritt 4 abgeschlossen
- Rücksetzung: keine (löst die Rücksetzung von Schritt 3 aus, falls sie fehlschlägt)

## Schritt 6: 2024-11-15 06:30 UTC - Wartungsmodus deaktivieren
- Dauer: 1 Minute
- Abhängigkeit: Schritt 5 abgeschlossen

## Schritt 7: 2024-11-15 06:31 UTC - Interessengruppen benachrichtigen
- Dauer: 2 Minuten
- Abhängigkeit: Schritt 6 abgeschlossen

## Schritt 8: 2024-11-15 06:33 UTC - Fehlerraten 4 Stunden lang überwachen
- Dauer: 240 Minuten
- Abhängigkeit: Schritt 7 abgeschlossen
- Rücksetzung: falls die Fehlerrate in der ersten Stunde > 1% liegt, die Rücksetzung von Schritt 3 auslösen
