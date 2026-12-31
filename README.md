<img src="custom_components/goodtop_switch/brand/icon.png" width="96" alt="">

# Goodtop Switch für Home Assistant

Überwacht den Switch und ändert seine VLANs direkt aus Home Assistant. Alles läuft lokal über die Weboberfläche des Switches.

Entwickelt für GT-4T2XS-120P mit Firmware V200.1.32. Andere Modelle können abweichen.

## Funktionen

- Verbindung und Geschwindigkeit je Port
- PoE-Leistung je Port und gesamt, PoE je Port schaltbar
- Datenrate und übertragene Datenmenge je Port
- Temperatur der SFP-Module
- Ungetaggtes VLAN je Port per Auswahlliste
- Aktionen: Port-VLANs setzen (auch getaggte), VLAN anlegen, VLAN löschen

## Installation

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=behrensmarius&repository=ha-goodtop-switch&category=integration)

1. Auf den Button klicken, die eigene Home-Assistant-Adresse bestätigen und die Integration in HACS herunterladen. Ohne Button: `https://github.com/behrensmarius/ha-goodtop-switch` in HACS als benutzerdefiniertes Repository vom Typ Integration hinzufügen.
2. Home Assistant neu starten.
3. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** nach „Goodtop Switch“ suchen, Adresse und Anmeldung des Switches eintragen.

## VLANs ändern

Die Auswahlliste **Port n VLAN** ändert nur das ungetaggte VLAN, getaggte bleiben erhalten. Für getaggte VLANs gibt es die Aktion `goodtop_switch.set_port_vlan`:

```yaml
action: goodtop_switch.set_port_vlan
data:
  device_id: DEINE_GERAETE_ID
  port: 3
  untagged_vlan: 10
  tagged_vlans: [20, 30]
```

Nach jeder Änderung liest die Integration den Switch neu aus und meldet einen Fehler, wenn er sie nicht übernommen hat.

> **Achtung:** Es gibt keine Sperre für Ports in Benutzung. Änderst du den Port, über den Home Assistant den Switch erreicht, kannst du dich aussperren.

Änderungen gelten sofort, überstehen einen Neustart des Switches aber erst nach dem Drücken von **Konfiguration speichern**. Hast du dich ausgesperrt, hilft also ein Neustart des Switches.

## Hinweise

- Die Laufzeit des Switches könnte nach rund 49,7 Tagen von vorn beginnen. Dann springt „Letzter Neustart“, obwohl der Switch durchgelaufen ist.
- Ein Port mit getaggten VLANs wird als Trunk eingestellt, ohne getaggte VLANs als Access-Port.
- Die Anmeldung läuft wie im Browser unverschlüsselt über HTTP. Der Switch gehört deshalb in ein vertrauenswürdiges Netz.
- Kein offizielles Produkt des Herstellers.

## Tests

`pip install pytest-homeassistant-custom-component`, danach `pytest`. Die Tests laufen gegen einen nachgebildeten Switch.
