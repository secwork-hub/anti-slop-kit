# Zahlungsgateway-API: Leitfaden zur Client-Implementierung

Dieses Dokument beschreibt die drei Hauptendpunkte der API, die du für die Integration mit unserem Zahlungsgateway verwendest.

## Zahlungen erstellen

Verwende `POST /v1/charges`, um eine neue Zahlung zu erstellen.

**Wichtig:** Du kannst bis zu 100 Anfragen pro Minute stellen. Wenn du dieses Limit überschreitest, erhältst du den Fehler 429.

**Erforderliche Header:**
- `X-API-Key`: Dein API-Schlüssel
- `Idempotency-Key`: Ein eindeutiger Schlüssel zur Vermeidung doppelter Zahlungen
- `Content-Type: application/json`

**Antwortcodes:**
- `201`: Zahlung erfolgreich erstellt
- `400`: Deine Anfrage war ungültig (überprüfe die Parameter)
- `402`: Zahlung fehlgeschlagen (z. B. unzureichendes Guthaben)
- `429`: Ratenlimit überschritten (warte und versuche es erneut)

## Zahlungsdetails abrufen

Verwende `GET /v1/charges/{id}`, um die Details einer vorhandenen Zahlung abzurufen.

**Ratenlimit:** 500 Anfragen pro Minute.

**Erforderliche Header:**
- `X-API-Key`: Dein API-Schlüssel

**Antwortcodes:**
- `200`: Zahlung gefunden
- `404`: Zahlung nicht gefunden (überprüfe die ID)

## Rückerstattungen erstellen

Verwende `POST /v1/refunds`, um eine frühere Zahlung zu erstatten.

**Wichtig:** Du kannst bis zu 50 Anfragen pro Minute stellen.

**Erforderliche Header:**
- `X-API-Key`: Dein API-Schlüssel
- `Idempotency-Key`: Ein eindeutiger Schlüssel zur Vermeidung doppelter Rückerstattungen

**Antwortcodes:**
- `201`: Rückerstattung erfolgreich erstellt
- `400`: Deine Anfrage war ungültig
