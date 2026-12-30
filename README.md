<div align="center">

# tessera-bridge

**Alle laufenden Claude-Code-Sessions auf den Tessera-Touchscreens in Home Assistant – und Claudes Fragen direkt am Screen beantworten.**

![Mod](https://img.shields.io/badge/Mod-0.4.1-7c3aed)
![Integration](https://img.shields.io/badge/Integration-0.5.2-41bdf5)
![Tessera--Plugin](https://img.shields.io/badge/Tessera--Plugin-0.1.16-f59e0b)
![HACS](https://img.shields.io/badge/HACS-Custom-41bdf5)
![Lizenz](https://img.shields.io/badge/Lizenz-MIT-green)

<img src="tessera-plugin/claude_sessions/store.png" alt="Die Kacheln des Plugins auf einem Tessera-Screen" width="640">

</div>

---

## Was es kann

- 🖥️ **Jede Session im Blick** – arbeitet sie, wartet sie auf eine Antwort oder auf eine Freigabe, wie voll ist ihr Kontext? Von einem oder mehreren Rechnern, auch Sessions im Hintergrund der Desktop-App.
- 👆 **Fragen am Screen beantworten** – stellt Claude eine Auswahlfrage (AskUserQuestion), erscheint sie als Popup. Ein Tipp beantwortet sie in der richtigen Session. Das klappt mit mehreren Teilen, mit Mehrfachauswahl und mit **Am PC**, wenn der Rechner übernehmen soll.
- 🏁 **Genau eine Antwort zählt** – PC und Screen, zwei Screens oder ein Doppeltipp: Home Assistant entscheidet, wer zuerst war. Die anderen Dialoge schließen sich von selbst.
- 🔔 **Freigabe-Hinweise** – wartet eine Session am PC auf eine Freigabe, zeigt der Screen einen Hinweis. Antworten musst du am PC.
- 📊 **Limits des Kontos** – 5-Stunden- und Wochen-Limit mit Reset-Zeit, als Sensoren und auf einer eigenen Kachel mit Balken und Tempo-Marke. Die Option „Fenster“ zeigt beide Fenster, nur 5 Stunden oder nur die Woche.
- ⏱️ **Aktivität** – ob Claude gerade arbeitet, seit wann und in wie vielen Sessions. Wartet eine Frage, wird die ganze Kachel rot. Dazu eine kleine Animation zur Wahl (Mosaik bauen, Mosaik-Fresser, Claude-Funke oder keine), die arbeitet, schläft und wartet.
- 🧵 **Hintergrund-Aufgaben** – Shells, Agents, Monitore und Workflows, die im Hintergrund laufen, mit ihrer Startzeit. Unter jeder Aufgabe steht ein Balken, der kürzer wird, je mehr erledigt ist (die Schritte meldet der Agent selbst). Ein Tipp öffnet eine Karte mit Schritt und Notiz.
- 🔊 **Ansage wählbar** – auf Wunsch spielt Chime TTS einen Gong und liest die Frage vor (Sprachausgabe), spielt nur den Gong (Signalton) oder schweigt (nichts). Am Screen und in Home Assistant einstellbar.

## Die drei Teile

```mermaid
flowchart LR
  subgraph PC["💻 PC (ein oder mehrere)"]
    A["Claude Code<br/>Session A"] --- M1["Mod<br/>tessera-bridge"]
    B["Claude Code<br/>Session B"] --- M2["Mod<br/>tessera-bridge"]
  end
  subgraph HA["🏠 Home Assistant"]
    I["Integration<br/>tessera_claude"]
  end
  subgraph T["📟 Tessera-Screens"]
    P["Plugin<br/>claude_sessions"]
  end
  M1 -- "HTTP-API<br/>Zustand, Fragen, Limits" --> I
  M2 --> I
  I -- "Sensoren, Events" --> P
  P -- "Dienst answer" --> I
```

| Teil | Ordner | Aufgabe |
|---|---|---|
| **Mod** `tessera-bridge` | `hooks/`, `.claude-plugin/` | Ein Claude-Code-Mod für die Desktop-App (Code-Tab) oder das Terminal. Jede Session, die ihn lädt, meldet sich unter eigener ID bei Home Assistant: Zustand, Kontext, Limits, offene Fragen (mit IDs für jeden Teil und jede Option) und Hintergrund-Aufgaben. Antwortet ein Screen, gibt der Mod die Antwort an das Modell weiter. Antwortet der PC, meldet er das an Home Assistant. |
| **Integration** `tessera_claude` | `custom_components/tessera_claude/` | Das Register in Home Assistant für Sessions, Fragen, Limits und Hintergrund-Aufgaben. Sie entscheidet, wer zuerst geantwortet hat, stellt Sensoren und Dienste mit Antwort bereit, feuert Events für Automationen und spielt Gong und Sprachausgabe ab. |
| **Tessera-Plugin** `claude_sessions` | `tessera-plugin/claude_sessions/` | Ein normales Tessera-Plugin mit drei Kacheln, Sessions-Karte, Frage-Karte, Popup und einem Element für die obere Leiste. |

Mehrere Sessions dürfen gleichzeitig fragen, auch von verschiedenen Rechnern. Gleiche Titel oder Optionen kommen sich nicht in die Quere, weil nichts über den Text zugeordnet wird.

## Am Screen

| Kachel | Größen | Zeigt |
|---|---|---|
| **Claude-Sessions** | 1×1 bis 3×3 | Die Sessions mit ihrem Zustand und die offenen Fragen als Badge. Ab zwei Zeilen Höhe stehen die Limits in der letzten Zeile. Ein Tipp öffnet die Sessions-Karte. |
| **Claude aktiv** | 1×1 bis 2×3, ganze Seite | Ob Claude arbeitet, seit wann und in wie vielen Sessions. Wartet eine Frage, ist die Kachel rot; ein Tipp öffnet die Frage. Option „Animation“: Mosaik bauen, Mosaik-Fresser, Claude-Funke oder keine. Auf einer breiten Kachel nimmt die Animation die rechte Hälfte. Als ganze Seite (ab Plugin 0.1.16, braucht Tessera 0.4.98) größere Schrift, alle Sessions mit Kontext und die Limits in der letzten Zeile. Option „Instrument-Look“: dunkler Grund in hellem und dunklem Look. |
| **Claude-Limits** | 1×1 bis 3×2 | 5-Stunden- und Wochenlimit als Balken, mit Tempo-Marke (wo ein gleichmäßiger Verbrauch stünde) und Reset. Meldet Claude Code ein Modellfenster (z. B. Fable), kommt es als eigener Balken dazu. Option „Fenster“: beide, 5 Stunden oder Woche. Ein einzelnes Fenster sieht aus wie eine native Meter-Kachel, mit Reset-Countdown oben rechts. So ersetzen zwei 1×1-Kacheln die beiden nativen Kacheln samt „Reset in“. |
| **Claude im Hintergrund** | 1×1 bis 3×3, ganze Seite | Was im Hintergrund läuft (Shell, Agent, Monitor, Workflow), das Neueste zuerst, jeweils mit Startzeit und ab zwei Spalten mit Laufzeit. Meldet eine Aufgabe ihren Fortschritt, stehen dort Prozent und ein Balken, sonst kein Balken. Ein Agent steht mit Name und Aufgabe da. Andere Aufgaben werden ab 1 Stunde gelb, ab 4 Stunden rot. Ein Tipp öffnet die Karte „Claude im Hintergrund“ mit „2 von 5 Schritten · 40 % · Notiz“ oder „kein Fortschritt gemeldet“. Auf 1×1 nur die Anzahl und „seit“ der ältesten Aufgabe. Als ganze Seite je Aufgabe eine zweite Zeile mit Session und Fortschritt. Option „Instrument-Look“ wie bei „Claude aktiv“. |
| **Claude-Fahrplan** | `sensor.claude_roadmap` |

Dazu kommen:

- **Sessions-Karte** – jede Session mit Rechner, Kontext und dem, worauf sie wartet, seitenweise. Mit dem Mod **owl-leitstand** (zur Wahl, siehe „Mit owl-leitstand“) dazu der Befund des Hausmeisters und wer die Session gestartet hat.
- **Frage-Karte** – die Optionen als Tasten. Mehrere Teile kommen nacheinander, bei Mehrfachauswahl gibt es eine Senden-Taste, dazu **Am PC**.
- **Popup** bei einer neuen Frage oder einer wartenden Freigabe. Beides lässt sich in den Plugin-Einstellungen abschalten, die Schalter „Frage als Popup“ und „Freigabe als Popup“ wirken sofort, auch wenn du sie in Home Assistant umlegst.
- **Einstellungszeile „Ansage“** – Sprachausgabe, Signalton oder nichts. Es ist derselbe Wert wie die Option der Integration.
- **Claude-Fragen** für die obere Leiste: die Zahl der offenen Fragen.

## Einrichten

### 1. Home Assistant: die Integration

HACS → Integrationen → benutzerdefiniertes Repository `https://github.com/magicx78/tessera-bridge` (Kategorie Integration) hinzufügen. Alternativ `custom_components/tessera_claude` nach `/config/custom_components/` kopieren.

Home Assistant neu starten. Dann unter Einstellungen → Geräte & Dienste → Integration hinzufügen → **Tessera Claude** auswählen.

Alle Felder im Formular sind optional:

- ein `media_player` für Gong und Sprachausgabe (dafür muss Chime TTS installiert sein)
- der Gong
- eine `tts`-Entität
- die Sprache
- die Ansage: Sprachausgabe, Signalton oder nichts
- ob eine Freigabe angesagt wird

Später lässt sich das alles unter **Optionen** ändern.

Unter **Optionen** gibt es ab Integration 0.2.8 außerdem **Erlaubte Nutzer** (`allowed_users`). Bleibt die Liste leer, darf jeder HA-Nutzer die Dienste und die HTTP-API aufrufen, wie bisher. Steht dort jemand, dürfen nur diese Nutzer und Administratoren. Aufrufe ohne Nutzer (Automationen, Skripte, Geräte-Aktionen) dürfen dann ab Integration 0.2.9 nur noch lesen: `answer` und `set_notify` werden abgewiesen. Bei leerer Liste ändert sich nichts. Jeder Aufrufer wird einmal ins Log geschrieben („Caller of tessera_claude: …“), so lassen sich die Nutzer des Screens und des Mods ablesen, bevor man die Liste füllt. Steht für die Antworten des Screens dort nur „Call without a user“, würde eine gefüllte Liste sie abweisen. Wer abgewiesen wird, steht einmal als Warnung im Log.

Ab Integration 0.5.0 und Plugin 0.1.18 gibt es dort auch **Bildschirme, die antworten dürfen** (`answer_displays`). Bleibt die Liste leer, darf jeder Screen Claudes Fragen beantworten, wie bisher. Steht dort ein Screen (mit seinem ESPHome-Gerätenamen; die Screens, die sich seit dem Start gemeldet haben, werden angeboten), dürfen nur die gelisteten antworten. Alle anderen zeigen die Frage und ihre Optionen weiter an, mit „Antwort nur am PC“ statt der Senden-Taste, und Home Assistant weist ihre Antwort ab. Am Screen selbst lässt sich das nicht umstellen. Ein Screen mit Plugin 0.1.17 oder älter nennt keinen Namen und darf bei gefüllter Liste nicht antworten.

Ab Integration 0.2.9 schreibt der Recorder `last_active`, `active_since` und `event_rev` von `sensor.claude_sessions` nicht mehr mit (der Screen liest sie weiter live). Eine Meldung des Mods trägt höchstens acht Fragen und acht Limit-Fenster. Ab Integration 0.5.2 ändert eine Meldung ohne Neuigkeit keinen Sensor mehr. Vorher legte Home Assistant für jede Meldung jeder Session eine Zeile in der Datenbank an.

Danach in deinem Home-Assistant-Profil unter **Sicherheit** ein langlebiges Zugriffstoken für den Mod anlegen.

### 2. Claude Code: der Mod

In einer Claude-Code-Session (Desktop-App mit Code-Tab oder Terminal, ab v2.1.287):

```
/plugin marketplace add magicx78/tessera-bridge
/plugin install tessera-bridge@tessera-bridge
```

Danach die Optionen setzen, unter `/plugin` → Installed → tessera-bridge:

| Option | Bedeutung | Standard |
|---|---|---|
| `haUrl` | Adresse von Home Assistant, so wie dieser Rechner sie erreicht, ohne `/` am Ende | `http://homeassistant.local:8123` |
| `haToken` | das langlebige Token. Ist es leer, bleibt der Mod aus. | – |
| `instanceName` | Name dieses Rechners in der Sessions-Liste | leer |
| `sessionName` | Name für die Sessions dieser Installation. Bleibt er leer, wird der Projektordner genommen. | leer |
| `permissionHints` | `on`: wartende Freigaben werden am Screen als Hinweis gezeigt | `on` |
| `hintDelay` | So viele Sekunden muss eine Freigabe-Anfrage am PC offen sein, bevor der Hinweis kommt. | `8` |
| `leitstand` | `on`: du hast auch den Mod **owl-leitstand**. Sein Stand (wer welche Session gestartet hat, die Befunde des Hausmeisters, die Agenten, der Fahrplan) geht mit nach Home Assistant und auf die Sessions-Karte. `off`: davon wird nichts gelesen oder gesendet. | `off` |

In offenen Sessions danach `/reload-plugins` ausführen oder neue Sessions starten. Hintergrund-Aufgaben melden nur Sessions, die mit Mod 0.2.2 oder neuer gestartet wurden. Den Fortschritt eines Agents melden nur Sessions ab Mod 0.2.4; er kommt aus den Schritt-Werkzeugen `mcp__clawd-hq__step` und `mcp__savvy-progress__step`, die der Agent in seiner Schleife aufruft. Ab Mod 0.2.5 liest der Mod sie aus der Antwort des Modells, denn mit Mod 0.2.4 kamen sie in einer echten Session nie an. Er zählt außerdem die übrigen Werkzeug-Aufrufe eines Agents (`bg_calls` ab Integration 0.2.6), auch wenn der Agent keine Schritte meldet. Ab Mod 0.2.9 bewegt ein Schritt den Balken erst, wenn das Schritt-Werkzeug ihn angenommen hat; einen abgelehnten Schritt (etwa eine Notiz über 80 Zeichen) zeigt der Balken nicht mehr. Ab Mod 0.2.10 ändert sich für die Anzeige nichts: nur die Typsicherheit des Codes und ein stabiler Test. Ab Mod 0.2.11 gibt es die Option `leitstand` (siehe „Mit owl-leitstand“). Ab Mod 0.3.1 geht eine Änderung, die kommt, während ein Bericht unterwegs ist, beim nächsten Takt hinaus statt erst mit dem Herzschlag, und ein langsames Home Assistant bekommt keinen Stapel Berichte mehr. Ein Schritt über den Plan hinaus, den Clawd HQ annimmt, füllt den Balken ganz, und lange Titel werden nie mitten in einem Emoji gekürzt. Ein Agent, der auf seine eigene Hintergrund-Arbeit wartet, bleibt samt seinen Shells in der Liste, auch wenn der nächste Stop der Haupt-Session oder die Agent-Liste ihn nicht mehr nennt.

Willst du nur für eine Session einen Checkout laden, geht das mit `claude --plugin-dir /pfad/zu/tessera-bridge`.

### 3. Tessera: das Plugin

Plugins → **Mit Link hinzufügen** → `https://github.com/magicx78/tessera-bridge/tree/main/tessera-plugin/claude_sessions`. Alternativ den Ordner als Testordner nach `/config/tessera-plugins/claude_sessions/` kopieren.

Das Plugin einem Screen hinzufügen. Fragt Tessera nach dem Sessions-Sensor, `sensor.claude_sessions` wählen. Der Screen wird danach einmal gebaut.

Im Layout die Kacheln platzieren, sie stehen in der Gruppe Plugins:

| Kachel | Sensor |
|---|---|
| **Claude-Sessions** | `sensor.claude_sessions` |
| **Claude aktiv** | `sensor.claude_sessions` |
| **Claude-Limits** | `sensor.claude_sessions` |
| **Claude im Hintergrund** | `sensor.claude_background` |

Mehr steht in [`tessera-plugin/claude_sessions/README.de.md`](tessera-plugin/claude_sessions/README.de.md).

## In Home Assistant

### Sensoren

| Entität | Inhalt |
|---|---|
| `sensor.claude_sessions` | Anzahl der Sessions, die gerade melden. Die Attribute enthalten die Listen für den Screen: Namen, Zustände, Kontext, Fragen, Aktivität und Limits. `notify` ist die gewählte Ansage (`speech`, `tone`, `none`). |
| `sensor.claude_questions` | offene Fragen |
| `sensor.claude_limit_5h` | 5-Stunden-Limit in % |
| `sensor.claude_limit_week` | Wochen-Limit in % |
| `sensor.claude_5h_reset` | Zeit bis zum Reset des 5-Stunden-Fensters, z. B. „1h 09m“ |
| `sensor.claude_limits` | weitere Limit-Arten, falls das Konto welche meldet |
| `sensor.claude_background` | Anzahl der Hintergrund-Aufgaben. Die Attribute `bg_titles`, `bg_kinds`, `bg_sess`, `bg_at`, `bg_hm`, `bg_done` (-1: unbekannt) und `bg_total` (0: unbekannt) enthalten die Einzelheiten, das Neueste zuerst. |
| `sensor.claude_roadmap` | Anzahl der Projekte mit Fahrplan, höchstens 6 (ab Integration 0.4.0, nur mit dem Mod owl-leitstand). Die Attribute `rm_names`, `rm_done`, `rm_total`, `rm_run` (wie viele der Etappen gerade laufen) und `rm_s1` bis `rm_s5` (die nächsten Etappen, laufende zuerst) enthalten die Einzelheiten. |

### Dienste und Events

- **Dienste** (mit Antwort): `tessera_claude.get_overview`, `tessera_claude.get_question`, `tessera_claude.get_hint`, `tessera_claude.get_background`, `tessera_claude.set_notify` (`mode`: `speech`, `tone` oder `none`) und `tessera_claude.answer`. Das Plugin ruft sie über die Tessera-App auf.
- **Events** für eigene Automationen, etwa einen eigenen Gong oder eine Push-Nachricht: `tessera_claude_question` bei einer neuen Frage, `tessera_claude_hint` bei einer wartenden Freigabe.

## So reist eine Frage

```mermaid
sequenceDiagram
  participant C as Claude (Session A)
  participant M as Mod
  participant H as Home Assistant
  participant S as Tessera-Screen
  C->>M: AskUserQuestion
  M->>H: Frage melden (IDs für Teile und Optionen)
  H-->>S: event auf sensor.claude_sessions
  S->>S: Popup, Badge, Gong
  S->>H: tessera_claude.answer (Handle, Revision, Options-IDs)
  H-->>S: accepted (genau eine Antwort)
  M->>H: Abfrage alle 1,5 s
  H-->>M: Antwort
  M->>C: Antwort ans Modell, der Dialog in der App schließt
```

War der PC schneller, meldet der Mod das bei der Integration an. Kam der Screen dort noch früher an, bekommt das Modell die Antwort vom Screen.

## Mit owl-leitstand

Wer neben tessera-bridge auch den Mod [owl-leitstand](https://github.com/magicx78/owl-leitstand) nutzt (Planung und Sitzungsverwaltung in der Desktop-App), kann dessen Stand auf den Screens sehen. Das ist eine Wahl, die Option `leitstand` des Mods (ab Mod 0.2.11), Standard `off`:

- **`off`** – alles wie bisher. Der Mod liest nichts vom Leitstand, ein Bericht an Home Assistant sieht aus wie vorher.
- **`on`** – vor jedem Bericht liest der Mod den Stand des Leitstands (nur lesen, der Leitstand bleibt unverändert) und schickt ihn mit: je Sitzung der Desktop-App Titel, Ordner, wer sie gestartet hat und der Befund (geprüft, hängt, kann ins Archiv). Ohne installierten Leitstand gibt es nichts zu lesen, und der Bericht bleibt wie vorher.

Ab Mod 0.3.0, Integration 0.3.0 und owl-leitstand 0.7.0 kommt dazu:

- **Nur ein Gerät klingelt.** Kann Tessera eine Frage oder Freigabe ansagen, bleibt der PC still. Er klingelt nur, wenn kein Lautsprecher eingestellt oder erreichbar ist, die Ansage auf „nichts“ steht, Home Assistant nicht antwortet oder die Ansage ausbleibt. Das gilt auch mit `leitstand` auf `off`.
- **Nur Hauptsitzungen klingeln.** Eine Unter-Sitzung zeigt ihre Frage auf den Screens, angesagt wird sie nicht. Dafür muss `leitstand` auf `on` stehen, sonst kennt die Integration die Unter-Sitzungen nicht.
- **Agenten wie am PC.** Die Karte „Claude im Hintergrund“ zeigt die Agenten der Leitstand-Karten mit denselben Angaben; beendete bleiben bis zu 30 Minuten stehen (Plugin 0.1.15).

Ab Mod 0.4.0, Integration 0.4.0 und owl-leitstand 0.8.0 kommt dazu:

- **Der Fahrplan.** Hat ein Projekt eine Datei `docs/roadmap.json`, zeigt die Kachel „Claude-Fahrplan“ (Plugin 0.1.17) denselben Stand wie die Karte am PC: wie viele Etappen fertig sind, welche läuft und welche folgen. Ein Projekt steht dort, solange eine seiner Sessions meldet. Der Name des Fahrplans und bis zu fünf Etappen gehen dafür an Home Assistant.

Die eigene Sitzung nennt dem Leitstand inzwischen die App selbst. Wo das noch fehlt, ordnet die Integration (ab 0.2.9) jeder Session ihre Zeile selbst zu. Eine Zeile über die eigene Sitzung kennt ein Leitstand nicht, die App nennt die eigene Sitzung nie. Darum steht die eigene Zeile einer Session in den Listen der anderen Sessions desselben Rechners: Es ist die eine Zeile in ihrem Ordner, die die anderen nennen und ihre eigene Liste nicht. Hat die Session selbst Unter-Sitzungen gestartet, nennen diese sie als Haupt-Sitzung, das gilt dann zuerst. Gezählt werden dabei nur Listen von Sessions, die gerade melden, und nur, wenn alle mindestens so frischen Listen die Zeile nennen: Eine ältere Liste kann noch eine Sitzung nennen, die inzwischen archiviert ist. Ist es nicht eindeutig (zwei Sessions im selben Ordner, die keine andere Liste trennt, oder zwei Sessions, die dieselbe Zeile für sich halten), zeigt die Karte für diese Session nichts statt etwas Falsches.

Auf der Sessions-Karte steht dann in der zweiten Zeile vorne der Befund („hängt“ in voller Schrift, „kann ins Archiv“, „geprüft“) und hinten „von <Haupt-Session>“. Die Sensoren bleiben, wie sie sind; die Kacheln ändern sich nicht. Archiviert wird weiter nur im Leitstand.

## Gut zu wissen

- **Freitext** tippt man nicht am Screen. Bei so einer Frage zeigt der Screen nur die Auswahl, und **Am PC** gibt sie an den Rechner ab.
- **Freigaben** wie „Darf ich diesen Befehl ausführen?“ werden nie am Screen beantwortet. Das Popup ist nur ein Hinweis.
- **Auto-Modus und „Berechtigungen umgehen“:** Im Auto-Modus beantwortet der Klassifizierer die meisten Anfragen selbst; ein Hinweis kommt erst, wenn er eine Anfrage an dich weitergibt. Mit umgangenen Berechtigungen fragt niemand, also gibt es keinen Hinweis, und eine Auswahlfrage, die die App nach ein paar Sekunden selbst beantwortet, wird nicht angesagt. Bleibt sie länger als zehn Sekunden offen, kommt sie auf den Screen.
- **Sessionname:** Bleibt `sessionName` leer, heißt die Session wie ihr Projektordner, auch wenn die Desktop-App sie in einem Ersatzordner gestartet und erst danach ins Projekt gesetzt hat.
- **„getrennt“** steht bei einer Session, deren Mod nicht mehr meldet, etwa weil der PC schläft oder das Netz weg ist. Nach zehn Minuten verschwindet sie.
- **Limits** gehören dem Konto. Sie gelten für alle Sessions gleich und werden nie zusammengezählt. Es zählt der Wert der Session, die zuletzt gemessen hat.
- **Textlängen** sind durch den Transport begrenzt: höchstens sechs Zeilen mit je 48 Bytes. Lange Optionsbeschreibungen werden gekürzt.

## Umstieg auf 0.2.5

Die Option „Frage vorlesen“ ist jetzt die Ansage (Sprachausgabe, Signalton oder nichts). Die Integration wandelt den Eintrag beim Start um. Danach kann eine ältere Integration den Eintrag nicht mehr lesen. Das Plugin 0.1.10 braucht Integration 0.2.5 für die Zeile „Ansage“ und die Karte, und Mod 0.2.4 für echten Fortschritt.

## Umstieg von Version 0.1

- Der Helfer `input_text.claude_screen_answer`, die Automation `esphome.screen_alert` und die Alerts auf den Screens werden nicht mehr gebraucht. Du kannst sie löschen.
- `sensor.claude_limit_5h`, `sensor.claude_limit_week` und `sensor.claude_5h_reset` behalten ID und Bedeutung. Sie gehören jetzt der Integration.
- `sensor.claude_context` gibt es nicht mehr. Der Kontext jeder Session steht in `sensor.claude_sessions`.
- Die Sound-Optionen sind vom Mod in die Integration gewandert. Der Mod liest nur noch `haUrl`, `haToken`, `instanceName`, `sessionName`, `permissionHints` und `hintDelay`.

## Entwicklung

| Teil | Prüfen |
|---|---|
| Mod | `claude plugin validate .` und `claude plugin test .` (`tests/tessera-bridge.test.ts`, ohne Session und ohne Netz) |
| Integration | `python3 -m pytest tests/test_registry.py` für die Regeln des Registers. Mit `pytest-homeassistant-custom-component` zusätzlich `python3 -m pytest tests/test_integration.py`. |
| Beide Mods | `python3 tools/together/run.py [pfad/zu/owl-leitstand]`: der Stand des Leitstands geht durch Mod und Register und wieder zurück, ohne Home Assistant |
| Plugin | aus einem Checkout von `MaxGramser/tessera-plugins`: `python3 tools/check.py <repo>/tessera-plugin/claude_sessions`, dazu `tools/preview.py … --strict` und `tools/store_image.py …` |

Das ganze Protokoll steht in [`docs/PROTOCOL.md`](docs/PROTOCOL.md).

## Lizenz

[MIT](LICENSE) © magicx78
