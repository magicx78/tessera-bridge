# Claude-Sessions

> Braucht die Integration **Tessera Claude** in Home Assistant und den Mod **tessera-bridge** in Claude Code (Desktop-App oder Terminal). Beide liegen im selben Repository wie dieses Plugin.

Alle laufenden Claude-Code-Sessions auf dem Screen: welche arbeiten, auf eine Antwort oder eine Freigabe warten, wie voll ihr Kontext ist, und die 5-Stunden- und Wochen-Limits des Kontos. Stellt Claude eine Auswahlfrage, zeigt der Screen sie, und ein Tipp beantwortet sie – in der richtigen Session, auch wenn sie am PC gerade nicht ausgewählt ist. Mehrere Sessions dürfen gleichzeitig fragen; jede Frage bleibt, bis sie beantwortet ist, am Screen oder am PC.

## Was es mitbringt

- **Claude-Sessions** (Kachel, 1×1 bis 3×3): die Sessions mit Zustand, die offenen Fragen als Badge, ab zwei Zeilen Höhe die Limits in der letzten Zeile. Ein Tipp öffnet die Sessions-Karte.
- **Claude aktiv** (Kachel, 1×1 bis 2×3 oder die ganze Seite; Option **Instrument-Look** für einen Grund, der in beiden Looks dunkel bleibt): ob Claude arbeitet, seit wann und in wie vielen Sessions; wartet eine Frage, ist die ganze Kachel rot, und ein Tipp öffnet sie. Option **Animation**: ein kleines Bild, das arbeitet, schläft und auf dich wartet – *Mosaik bauen*, *Mosaik-Fresser*, *Claude-Funke* oder *Keine*. Auf einer breiten Kachel nimmt sie die rechte Hälfte ein; Zahl und Session-Namen bleiben links.
- **Claude-Limits** (Kachel, 1×1 bis 3×2): 5-Stunden- und Wochenlimit als Balken, jeweils mit Tempo-Marke (wo ein gleichmäßiger Verbrauch stünde) und Reset; ab 70 % gelb, ab 90 % rot. Meldet Claude Code ein Fenster für ein Modell (etwa eine Fable- oder Opus-Woche), kommt es als eigener Balken dazu. Option **Fenster**: *Beide* (Standard), *5 Stunden* oder *Woche* – mit einem Fenster sieht die Kachel aus wie eine Messwert-Kachel: die Prozentzahl groß, der Balken unten, „Reset in …“ in der Ecke. Zwei 1×1-Kacheln nebeneinander zeigen beide Fenster groß.
- **Claude im Hintergrund** (Kachel, 1×1 bis 3×3 oder die ganze Seite; Option **Instrument-Look**): was im Hintergrund der Sessions läuft (Shell, Agent, Monitor, Workflow), das Neueste zuerst, mit Startzeit und, wo eine Aufgabe ihren Fortschritt meldet, Prozent und Balken. Ein Agent steht mit Name und Aufgabe da; andere Aufgaben werden ab einer Stunde gelb, ab vier rot. Ein Tipp öffnet die Hintergrund-Karte. Liest `sensor.claude_background`.
- **Claude-Fahrplan** (Kachel, 1×1 bis 3×3): wie weit jedes Projekt nach seiner `docs/roadmap.json` ist: fertige Etappen, Balken, die laufende Etappe und die nächsten, wie im Mod owl-leitstand am PC. In einer Zelle der Prozentwert des Projekts, an dem gearbeitet wird. Ein Projekt steht da, solange eine seiner Sessions meldet.
- **Die Hintergrund-Karte**: jede Hintergrund-Aufgabe mit Session, seit wann, Fortschritt („2 von 5 Schritten · 40 %“) und der Notiz, die sie zuletzt gab. Mit dem Mod owl-leitstand sind es dieselben Agenten wie auf seinen Karten am PC, mit Zustand; beendete bleiben bis zu 30 Minuten stehen.
- **Die Sessions-Karte**: jede Session mit Rechner, Kontext und dem, worauf sie wartet, seitenweise. Ein Tipp auf eine Session mit Frage öffnet die Frage. Mit dem Mod **owl-leitstand** (zur Wahl, siehe unten) zeigt jede Session dazu den Befund des Hausmeisters (*hängt*, *kann ins Archiv*, *geprüft*) und welche Session sie gestartet hat (*von router*).
- **Die Frage-Karte**: die Frage, ihre Optionen als Tasten (mehrere Teile nacheinander; Mehrfachauswahl mit Senden-Taste) und **Am PC**, um sie dem Rechner zu überlassen. Home Assistant bestätigt die Antwort: genau eine zählt, wer auch immer zuerst war.
- **Ein Popup** bei einer neuen Frage (Tipp öffnet sie) und wenn eine Session am PC auf eine Freigabe wartet (dort wird sie beantwortet). Beides mit Schalter unter Einstellungen; die Schalter wirken sofort: aus schließt ein offenes Popup dieser Art. Die Zeile **Ansage** wählt, was Home Assistant bei einer neuen Frage oder einem Hinweis abspielt: *Sprachausgabe*, *Signalton* oder *nichts*.
- **Ein Element für die obere Leiste** mit der Zahl offener Fragen.

## Einrichten

1. In Home Assistant die Integration Tessera Claude installieren (HACS, eigenes Repository `https://github.com/magicx78/tessera-bridge`, oder `custom_components/tessera_claude` nach `/config/custom_components/` kopieren), neu starten, unter Einstellungen → Integrationen hinzufügen. Player, Gong und Sprachausgabe dort sind optional (Chime TTS).
2. In Claude Code den Mod tessera-bridge installieren (`/plugin marketplace add magicx78/tessera-bridge`, dann `/plugin install tessera-bridge@tessera-bridge`) und in dessen Optionen die Home-Assistant-URL und ein langlebiges Zugriffstoken setzen. Jede Session, die den Mod lädt, meldet sich selbst. Das Token:
   - Am besten für einen eigenen Home-Assistant-Benutzer **ohne Administratorrechte** anlegen (Einstellungen → Personen → Benutzer → Benutzer hinzufügen, *Administrator* aus lassen): ein Token darf alles, was sein Benutzer darf. Sind in den Optionen der Integration **Erlaubte Nutzer** eingetragen, diesen Benutzer dort ergänzen.
   - Als dieser Benutzer anmelden, das Profil öffnen (dein Name unten links) → **Sicherheit** → **Langlebige Zugriffstoken** → **Token erstellen**, und kopieren: Home Assistant zeigt es nur einmal.
   - Das Token liegt in den Optionen des Mods, auf jedem PC, den du einrichtest. Nimm ein Token je PC; fällt ein PC weg, lösche sein Token auf derselben Seite.
3. Dieses Plugin in Tessera zu einem Screen hinzufügen: Plugins → **Mit Link hinzufügen** → `https://github.com/magicx78/tessera-bridge/tree/main/tessera-plugin/claude_sessions`. Als Sessions-Sensor `sensor.claude_sessions` wählen. Der Screen wird einmal gebaut.
4. Im Layout die gewünschten Kacheln platzieren (Gruppe Plugins): **Claude-Sessions**, **Claude aktiv**, **Claude-Limits** mit `sensor.claude_sessions`, **Claude im Hintergrund** mit `sensor.claude_background`, **Claude-Fahrplan** mit `sensor.claude_roadmap`; optional **Claude-Fragen** in einer oberen Leiste. Die Animation von **Claude aktiv** und das Fenster von **Claude-Limits** wählst du in den Einstellungen der Kachel.
5. Einstellungen → Plugins → Claude-Sessions: ob eine neue Frage oder eine wartende Freigabe ein Popup öffnet, und was angesagt wird (**Ansage**: Sprachausgabe, Signalton oder nichts; braucht die Integration 0.2.5).
6. Für Fortschritt im Hintergrund die Integration 0.2.5 und den Mod 0.2.4; für Agenten wie am PC die Integration 0.3.0, den Mod 0.3.0 mit Option **owl-leitstand** und owl-leitstand 0.7.0. Für den Fahrplan die Integration 0.4.0, den Mod 0.4.0 mit derselben Option und owl-leitstand 0.8.0.
7. Nur wenn du in Claude Code auch den Mod **owl-leitstand** nutzt: in Claude Code `/plugin` → Installed → tessera-bridge, die Option **owl-leitstand** auf `on` stellen (auf jedem Rechner, der den Leitstand hat), dann `/reload-plugins`. Die Sessions-Karte zeigt dann je Session den Befund und wer sie gestartet hat. Braucht die Integration 0.2.9 und den Mod 0.2.11. Bleibt sie auf `off` (Standard), liest der Mod nichts vom Leitstand, und die Karte sieht aus wie bisher.

## Gut zu wissen

- Freitext wird am Screen nicht getippt: so eine Frage zeigt nur ihre Auswahl, **Am PC** überlässt sie dem Rechner.
- Eine Freigabe-Anfrage („darf ich diesen Befehl ausführen?“) wird nie am Screen beantwortet: das Popup ist ein Hinweis.
- „getrennt“ steht bei einer Session, deren Bridge nicht mehr meldet (PC schläft, Netz weg); nach zehn Minuten verschwindet sie.
- Die Limits gehören dem Konto: für jede Session dieselben, nie aufsummiert. Ein Modellfenster erscheint erst, wenn Claude Code eines meldet; bis dahin zeigt die Limits-Kachel den 5-Stunden- und den Wochenbalken.
- Die Animation macht einen Schritt pro Sekunde mit der Uhr der Kachel: dafür läuft kein eigener Timer auf dem Screen.
- Texte am Screen sind durch den Transport begrenzt: eine Frage reist in Zeilen zu höchstens 48 Bytes, höchstens sechs; eine lange Optionsbeschreibung wird gekürzt.

## Erprobte Boards

- Waveshare ESP32-P4-Module-DEV-KIT mit 7"-DSI-Touchdisplay, 800x480.

Alle anderen Boards: nur als Bilder der Vorschau, nicht auf einem echten Screen.

## Datenschutz

Nichts verlässt dein Zuhause: der Screen spricht nur mit Home Assistant, und der Mod auf deinen Rechnern auch. Das Plugin nutzt keinen Webdienst. Was Claude auf deinem PC tut, wird aber im Haus sichtbar. Darum solltest du wissen, was du einrichtest:

- **Was der Mod an Home Assistant schickt:** Name und vollen Pfad des Projektordners, den Namen des Rechners (Option **Computer name**, falls ausgefüllt), das Modell, den Kontext und die Limits des Kontos; Claudes Fragen mit allen Optionen; die Titel der Hintergrund-Aufgaben (bei einer Shell ohne Beschreibung ihren gekürzten Befehl) und die Notizen eines Agents; und bei einer wartenden Freigabe die **Befehlszeile, den Dateipfad oder die URL**, um die es geht. Mit der Option **owl-leitstand** auch Titel und Ordner der anderen Sitzungen der Desktop-App sowie Name, Aufgabe und Ausgang der Agenten dieser Sitzung und der Titel und bis zu fünf Etappen aus der `docs/roadmap.json` des Projekts.
- **Wohin dieser Text geht:** die Zeile einer Freigabe steht auf jedem Screen mit diesem Plugin. Sie und der Text einer Frage gehen außerdem auf den Event-Bus von Home Assistant (`tessera_claude_hint`, `tessera_claude_question`), Session-Namen und Aufgabentitel stehen in den Attributen der Sensoren. Die Datenbank von Home Assistant speichert das alles wie jedes andere Ereignis und jeden anderen Zustand. **Ein Befehl kann ein Passwort oder einen Schlüssel enthalten**, und dann steht auch das in der Datenbank.
- **Weniger schicken:** die Option **Permission hints** des Mods auf `off` stellen, dann wird keine Zeile einer Freigabe geschickt. Sollen die Ereignisse nicht in die Datenbank, die beiden Namen in der `configuration.yaml` unter `recorder:` → `exclude:` → `event_types:` eintragen.
- **Wer einen Screen berühren kann, kann Claudes Fragen beantworten**, und die Session arbeitet mit dieser Antwort weiter. Für einen Screen in einem gemeinsam genutzten Raum trägst du in Home Assistant ein, welche Screens antworten dürfen: **Einstellungen → Geräte & Dienste → Tessera Claude → Konfigurieren → Bildschirme, die antworten dürfen** (Integration 0.5.0, Plugin 0.1.18). Ein Screen, der nicht in der Liste steht, zeigt die Frage weiter an, mit „Antwort nur am PC“ statt der Senden-Taste, und Home Assistant weist seine Antwort ab; am Screen lässt sich das nicht umstellen. Freigaben werden nie am Screen beantwortet.
