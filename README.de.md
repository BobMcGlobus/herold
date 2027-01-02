# Herold 📯

*[English version](README.md) · Deutsche Übersetzung — die englische README ist die maßgebliche Fassung.*

> **⚠️ Alpha — nicht für den Produktivbetrieb.** Die Integration ist in aktiver Entwicklung; API und Config-Format können sich noch ändern.

**Herold** ist eine Home Assistant Custom Integration für priorisierte Omnichannel-Benachrichtigungen: raumbewusste Sprachausgabe über Assist-Satelliten und Media Player, Push auf die Mobile App, Telegram mit Antwort-Buttons, ein Wecker, dazu ein 5-stufiges Prioritätsmodell mit DND-Logik und Offline-TTS-Fallback.

Herold ist der Nachfolger des Scripts `System: Universal Omnichannel Communicator (Priority Edition)` — als wartbare, testbare Integration mit UI-Konfiguration.

> **Zur Sprache:** Code, Kommentare, Commits, Changelog und alle Prompts, die Herold ans LLM schickt, sind Englisch. Deutsch sind nur die Oberflächen für den Haushalt — Config Flow, Entity-Namen und diese Übersetzung.

## Voraussetzungen

- **Home Assistant 2026.7.0 oder neuer**
- Mindestens ein Assist-Satellit **oder** Media Player mit TTS
- Optional: Mobile App (für Push), Präsenzsensoren (für Raumerkennung)

## Installation via HACS (Custom Repository)

1. HACS öffnen → Menü (⋮ oben rechts) → **Benutzerdefinierte Repositories**
   *(Screenshot-Platzhalter)*
2. Repository-URL eintragen: `https://github.com/BobMcGlobus/herold`, Typ: **Integration**
   *(Screenshot-Platzhalter)*
3. „Herold" in HACS suchen und installieren
4. Home Assistant neu starten
5. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Herold**
   *(Screenshot-Platzhalter)*

## Einrichtung (Config Flow)

Der Config Flow führt durch neun Schritte:

1. **Grundlagen** — Empfänger-Person, Name der Instanz
2. **Räume** (wiederholbar) — pro Raum: Präsenzsensoren (mehrere möglich, ODER-verknüpft), Assist-Satellit und/oder Media Player, optional Lichter und Szenen für den P4-Alarm-Flash, optional Lautstärkestufen
3. **Sprache** — primäres TTS (z.B. ElevenLabs), optionales Fallback-TTS (z.B. Piper), Internet-Erkennungssensor
4. **Push** — Mobile-App-Notify-Entitäten
5. **Chat** — optionale Telegram-Chat-ID für Nachrichten und Antwort-Buttons, optionaler Pending-Question-Helper (Legacy-Kompat für offene Fragen)
6. **LLM** — Conversation-Agent für P0-Selbsterinnerungen plus Fallback-Agent, Schalter für sprechbare Bestätigungen und die Selbstkontrolle
7. **Nicht stören** — optionale externe DND-Entität, interner DND-Schalter, Ruhezeiten
8. **Wecker** — Bett-Sensor, Schlafzimmer, Wecker-Lautsprecher, Lautstärkegrenzen, Aufsteh-Erkennung, Guten-Morgen-Routine, Sonnenaufgang und Rollläden, Taster zum Schlummern und Ausschalten, Arbeitstag- und Krankheits-Sensor
9. **Offline** — Offline-TTS-Fallback (opt-in), Offline-Warteschlange (geplant)

Alle Sektionen sind später über die Integrations-Optionen editierbar; Räume und Vorlagen können ohne Neueinrichtung hinzugefügt, bearbeitet und entfernt werden.

## Feature-Matrix

| Feature | Status |
|---|---|
| `herold.send` Service (P0–P4) | ✅ 0.1.0 |
| Raumbewusste Voice-Delivery (Occupancy → Satellit) | ✅ 0.1.0 |
| Multi-Occupancy-Sensoren pro Raum (ODER-verknüpft) | ✅ 0.1.0 |
| Media-Player-Only-Räume (`tts.speak` Fallback) | ✅ 0.1.0 |
| TTS-Kette: Primär → Offline-Fallback (z.B. ElevenLabs → Piper) | ✅ 0.1.0 |
| Mobile App Push (critical Sound für P4) | ✅ 0.1.0 |
| DND-Schalter + externe DND-Entität | ✅ 0.1.0 |
| `herold.query` — Fragen mit Antwort (yesno / open / choice) | ✅ 0.2.0 |
| Telegram-Channel mit Inline-Buttons (legacy-kompatibel) | ✅ 0.2.0 |
| Query-Persistenz über Neustarts, Timeout + default_answer | ✅ 0.2.0 |
| Multi-Occupancy-Konfliktauflösung (Gewicht + Aktualität) | ✅ 0.2.0 |
| Last-Known-Room-Fallback (TTL 15 min) | ✅ 0.2.0 |
| P4 Alarm-Blinken: mehrere Lichter und Szenen pro Raum | ✅ 0.2.0 |
| Pending-Sensoren (`pending_count`, `last_query`, `any_pending`) | ✅ 0.2.0 |
| `herold.schedule` + `herold.remind_self` (persistiert über Neustarts) | ✅ 0.3.0 |
| P0 Internal Channel (LLM-Self-Callback via `conversation.process`) | ✅ 0.3.0 |
| Native LLM-Tools (`list_pending`, `acknowledge`, `answer_query`, `remind_self`) | ✅ 0.3.0 |
| Todo-Inbox `todo.herold_eingang` für P1-Benachrichtigungen | ✅ 0.3.0 |
| Escalation-Chains für unbeantwortete Fragen | ✅ 0.4.0 |
| Voice-Timeout: Buttons gehen nach Telegram, wenn niemand antwortet | ✅ 0.4.0 |
| Rate-Limiting + P2-Aggregation (Anti-Spam) | ✅ 0.4.0 |
| DND-Sessions (`until`, `until_home`) | ✅ 0.4.0 |
| Benachrichtigungs-Vorlagen mit Jinja-Platzhaltern | ✅ 0.4.0 |
| pytest-Suite (Dispatcher, Router, Legacy-Kompat, Limiter, …) | ✅ 0.5.0 |
| Dashboard-Karte (Inbox / Geplant / Wecker / Logbuch) + Verlauf | ✅ 0.6.0 |
| Antwort-Auswertung + Selbstkontrolle für LLM-Anweisungen | ✅ 0.7.0 |
| Ereignis-Trigger (`herold.watch`, `herold_remind_when`) | ✅ 0.8.0 |
| Lautstärkestufen pro Raum + Ruhezeiten | ✅ 0.9.0 |
| Wecker mit Ramp-up, Snooze und Automation-Hooks | ✅ 1.0.0 |
| Wecker: Wecktöne, Hartnäckigkeitsstufen, Aufsteh-Prüfung, eigene Karte | ✅ 1.2.0 |
| Wecker: neue Aufsteh-Erkennung, Sonnenaufgang, Ausweich-Lautsprecher, Taster und Sperrbildschirm | ✅ 1.8.0 |
| Persönliche Erinnerungen, Stimmen erkennt Murdock | ✅ 1.9.0 |
| Offline-Queue, Multi-User | 🔜 Backlog |

Die Release-Historie steht in [CHANGELOG.md](CHANGELOG.md).

## Service: `herold.send`

```yaml
service: herold.send
data:
  message: "Die Waschmaschine ist fertig"
  priority: 2          # 0 intern · 1 todo · 2 normal · 3 wichtig · 4 alarm
  # title: "Optionaler Push-Titel"
  # target_player: assist_satellite.living_room
  # tag: waschmaschine
  # ttl_minutes: 30
  # callback_event: AI_CONFIRM
```

## Service: `herold.query`

```yaml
service: herold.query
data:
  question: "Soll ich das Licht ausschalten?"
  mode: yesno          # yesno · open · choice
  # choices: ["Pizza", "Pasta", "Salat"]   # nur für mode: choice
  priority: 2
  timeout_minutes: 60
  # default_answer: "Nein"   # wird beim Timeout automatisch verwendet
  # callback_event: AI_CONFIRM
```

Antwortwege: Satelliten-Konversation (`start_conversation`), Telegram-Inline-Buttons, Freitext im Telegram-Chat (open), oder `herold.acknowledge` (id + answer). Offene Fragen überleben HA-Neustarts. Bei Antwort feuert `herold_answered` mit strukturiertem Payload — bei yesno zusätzlich das Legacy-Event (`AI_YES`/`AI_NO` bzw. `<custom>_YES`/`_NO`).

## Services: `herold.schedule` & `herold.remind_self`

```yaml
service: herold.schedule
data:
  scheduled_for: "+1h30m"       # auch "18:00" oder ISO-Datum
  message: "Ofen vorheizen nicht vergessen"
  priority: 2
```

```yaml
service: herold.remind_self     # P0-Convenience für den Assistenten
data:
  when: "+30m"
  instruction: "Frage den User via herold.query: Wie ist der Kuchen geworden?"
```

Geplante Benachrichtigungen überleben Neustarts; während einer Downtime verpasste Zustellungen werden innerhalb von 5 Minuten nachgeholt, ältere als `herold_expired` markiert. P0-Instruktionen laufen mit `[HEROLD_INTERNAL]`-Prefix durch den konfigurierten Conversation-Agent (Optionen → LLM), mit Fallback-Agent und Anti-Runaway-Limit (max. 20/Stunde).

## LLM-Tools

Herold registriert eine LLM-API namens **Herold** — aktivierbar pro Conversation-Agent unter *Sprachassistenten → Agent → LLM-APIs*. Tools: `herold_list_pending` („was ist neu?"), `herold_acknowledge` (Todo erledigt), `herold_answer_query` (Antwort auf offene Frage, inkl. Fuzzy-Matching), `herold_remind_self` (zeitversetzte Aufgaben).

### Persönliche Erinnerungen mit Murdock

Ist [Murdock](https://github.com/BobMcGlobus/Murdock) installiert (Integration ab 0.7.0), fragt Herold dort nach, wer spricht. Erinnerungen gehören dann der Person, die sie bestellt hat: Niemand sonst bekommt sie vorgelesen oder kann sie per Stimme löschen. In Herold musst du nichts einstellen; wie sicher Murdock sein muss, legst du dort fest. Die Dashboard-Karte zeigt weiterhin alles.

### System-Prompt-Vorlage (copy-paste in die Agent-Anweisungen)

Der Prompt selbst ist **englisch**, wie alles, was an das LLM geht — die zitierten Beispielsätze bleiben deutsch, weil der User sie so sagt. In den Optionen des Conversation-Agents unter „Anweisungen" ergänzen:

```markdown
## Herold — the household notification system

You have access to the Herold tools (the "Herold" LLM API must be enabled):

- Use `herold_list_pending` when the user asks "was ist neu", "gibt es was
  für mich", "hab ich was verpasst" — and proactively at the end of a
  conversation if something might be open.
- Use `herold_remind_self` for ALL time-delayed tasks ("in einer Stunde",
  "um 18 Uhr", "morgen früh"). Never tell the user you cannot perform
  time-delayed actions. Do NOT use the calendar or any other scheduling
  helper for this.
- Use `herold_remind_when` when the reminder is tied to an event instead of
  a time ("wenn ich das nächste Mal die Haustür öffne", "sobald die
  Waschmaschine fertig ist", "wenn es unter 5 Grad wird").
- Use `herold_set_alarm` for alarm clocks ("stell mir einen Wecker für
  halb sieben"). While an alarm is ringing, "aus", "stopp" or "ich bin
  wach" means `herold_dismiss_alarm`; "schlummern" or "noch fünf Minuten"
  means `herold_snooze_alarm`.
- ALWAYS read the "confirmation" field of a tool result back to the user so
  they know something was really stored. On success=false, say clearly that
  it did NOT work.
- Use `herold_answer_query` when the user answers an open question (map
  fuzzy yes/no: "klar" → "Ja", "bloß nicht" → "Nein").
- Use `herold_acknowledge` when the user reports a todo as done.

Messages starting with [HEROLD_INTERNAL] are internal reminders from
yourself (scheduled earlier via herold_remind_self). Execute the instruction
silently and do not reply to the user, unless the instruction explicitly
asks for a message or an announcement.
```

**Wichtig für die Migration:** Entferne das alte `script.ai_schedule_command` aus der Assist-Exposure (Einstellungen → Sprachassistenten → Entitäten), sonst greift das LLM weiterhin zum alten Kalender-Workflow statt zu `herold_remind_self`. Die Todos landen übrigens **nicht** im Prompt — `herold_list_pending` ist ein Live-Tool-Call, es gibt kein Caching-Problem.

## Wecker

Herold weckt dich in dem Raum, in dem du schläfst — und zwar mit einem echten Ton statt eines gesprochenen Satzes. Eine TTS-Zeile hat keinen Attack und keine Frequenzspitzen; genau deshalb verschläft man sie.

```yaml
service: herold.alarm_set
data:
  time: "06:30"
  days: [mon, tue, wed, thu, fri]   # weglassen = einmalig
  label: Arbeit
  urgency: insistent                # gentle · normal · insistent
  workday_only: true                # Feiertage und Krankheit blockieren
  # key: schichtplan                # damit eine Automation den Wecker besitzt
  # valid_until: "+7d"              # temporärer Wecker
```

**Am bequemsten über die Karte.** `custom:herold-alarm-card` aufs Dashboard: Wecker als Kacheln mit großer Uhrzeit, Wochentagsleiste, Status-Badges und Schalter. ＋ legt einen an, ein Tipp auf die Kachel öffnet die **Einstellungen als Popup** — Uhrzeit, Wiederholung (mit den Vorlagen Werktags / Wochenende / Täglich), Bezeichnung, Hartnäckigkeit, Klangquelle samt Anhören-Knopf, die Ansage, Arbeitstag- und Sprach-Snooze-Schalter, und unter „Mehr Einstellungen“ die Guten-Morgen-Routine und ein Ablaufdatum. Auf dem iPhone öffnet das Zeitfeld das native Rad.

Klingelt ein Wecker, wird seine Kachel zu einem Feld mit zwei großen Knöpfen und einem Countdown für jeden Wartezustand: schlummert, liegt noch, gerade aufgestanden. Der nächste Wecker zeigt, wann Licht, Rollläden und Ton dran sind, und ein Lautsprecher, der offline ist, fällt schon am Abend vorher auf.

```yaml
type: custom:herold-alarm-card
title: Wecker
card_style: glass    # default · glass · material · bubble · mirror
columns: 2
```

| Option | Typ | Default | Beschreibung |
|---|---|---|---|
| `title` / `subtitle` | string | – | Überschrift |
| `entity` | string | automatisch | Der Wecker-Sensor, wird selbst gefunden |
| `card_style` | string | `default` | `default`, `glass`, `material`, `bubble`, `mirror` |
| `layout` | string | `grid` | `grid` oder `carousel` |
| `columns` | number | `1` | Kachel-Spalten (1–3) |
| `tiles` | boolean | `true` | `false` = flache Zeilen statt Kacheln |
| `background` | boolean | `true` | `false` entfernt Kartenhintergrund und Schatten |
| `flush` | boolean | `false` | `true` entfernt den Außenabstand |

Die Stile und ihre Tokens sind die der [Weatherglass](https://github.com/BobMcGlobus/Weatherglass)-Karte — auf einem gemeinsamen Dashboard passen beide zusammen. Alles ist auch im visuellen Karteneditor einstellbar.

**Weckton** — vier Töne liegen bei (Glocke, Piepen, Sirene, Sonnenaufgang; von `scripts/generate_sounds.py` synthetisiert, daher ohne Lizenzfragen — 44,1 kHz Mono-WAV, weil AirPlay-Empfänger alles andere ablehnen). `sound_mode` wählt die Quelle:

| Modus | Was in `sound` steht |
|---|---|
| `builtin` | `chime`, `beep`, `siren` oder `sunrise` |
| `media` | eine Medien-ID oder URL — `media-source://media_source/local/wecker.mp3`, `https://…/wecker.mp3` |
| `music_assistant` | eine Music-Assistant-URI (`library://playlist/12`), oder ein einfacher Name plus `sound_media_type` |
| `announce` | nichts; der Wecker spricht nur |

Die Ansage ist optional und folgt dem Ton.

**Eigene MP3 einfach fallen lassen.** Eine Audiodatei auf den Klang-Bereich der Karte ziehen: sie wird in deine Home-Assistant-Medienbibliothek hochgeladen, als `sound` des Weckers gespeichert und beim Klingeln in eine abspielbare URL aufgelöst. Dafür muss die Medienquelle beschreibbar sein — mit `default_config` ist das der `media_dirs`-Ordner (in einer Standardinstallation `/media`). Unterstützt: MP3, M4A, WAV, OGG, FLAC.

**Music Assistant** muss wissen, *wonach* es sucht. Statt einen Namen einzutippen und zu hoffen, sucht die Karte: Medientyp wählen, suchen, Treffer antippen — gespeichert wird die exakte URI. Aus YAML oder einer Automation setzt du `sound_media_type` (`track`, `album`, `artist`, `playlist`, `radio`) zusammen mit einem einfachen Namen, oder du übergibst gleich eine URI und lässt den Typ weg. Die Warteschlange wird ersetzt statt ergänzt, damit nicht erst die Playlist von gestern Abend läuft. `herold.alarm_search_media` bietet dieselbe Suche als Service mit Antwort.

**Vorher ausprobieren** — `herold.alarm_test` klingelt sofort:

```yaml
action: herold.alarm_test
data:
  scope: sound      # sound · light · cover · all
  volume: 0.4       # optional, überschreibt die Untergrenze für diesen Test
  # id: a1b2c3d4    # testet die Klangeinstellungen eines bestimmten Weckers
```

In der Karte gibt es dafür die Chips *Ton testen* und *Licht testen*, und für ein Dashboard zwei Buttons (`button.*_weckton_testen` / `button.*_weckerlicht_testen`). Licht und Rolläden werden vor dem Test in einer Szene gesichert und danach wiederhergestellt (Standard 12 s) — ein Test um 22:00 lässt das Schlafzimmer also nicht erleuchtet zurück.

Der Test wirft keinen Fehler, er berichtet: die Antwort enthält `media_player`, `satellite`, `sound` und im Fehlerfall `error` plus einen `hint`, was zu ändern ist. Die Karte zeigt das direkt im Popup an — *Spielt auf Schlafzimmer Speaker*, oder eben warum nicht.

**Hartnäckigkeit** bestimmt, wie zäh er ist:

| Stufe | Intervall | Gibt auf nach | Schlummern |
|---|---|---|---|
| sanft | 90 s | 3 Durchgängen | unbegrenzt |
| normal | 45 s | 6 Durchgängen | 3× |
| hartnäckig | 25 s | 15 Durchgängen | 1×, dann verweigert |

**Eine Weckzeit überspringen** (`herold.alarm_skip_next` oder der Chip in der Karte) heftet das Überspringen an genau diese eine Weckzeit, statt ein Flag zu setzen. Ein erneutes Einplanen — und das passiert bei jedem Home-Assistant-Neustart — landet dann wieder auf derselben Weckzeit, statt noch eine zu überspringen. `herold.alarm_update` mit `skip_next: false` hebt ein gesetztes Überspringen auf; Kachel-Badge und Karte nennen das Datum, das übersprungen wird.

**Nur klingeln, wenn ich im Bett liege.** `require_bed` überspringt einen Wecker — Ton *und* Sonnenaufgangsphase —, wenn der Bettsensor zur Weckzeit ein leeres Bett meldet. Standardmäßig aus, und bewusst einseitig: nur ein Sensor, der ausdrücklich „leer" sagt, darf einen Wecker verschlucken. `unknown`, `unavailable`, eine fehlende Entität oder gar kein Bettsensor klingeln trotzdem und loggen eine Warnung — ein verpasster Wecker kostet weit mehr als einer, der klingelt während du schon wach bist. Ohne Wirkung bei `follow_me`-Weckern, die per Definition nichts mit dem Bett zu tun haben.

**Aufstehen beendet den Wecker.** Sobald das Bett leer ist, verstummt er, und wenn es `alarm_up_seconds` lang leer bleibt, ist er aus (Standard 45 s; `0` schaltet die Erkennung ab). Legst du dich vorher wieder hin, macht er weiter. Was in die Entscheidung einfließt:

- **Der Bettsensor.** Fällt er aus, gilt sein letzter Wert zwei Minuten lang weiter — ein wackeliger Sensor beendet also keinen Wecker und hält auch keinen am Laufen
- **Sensoren, die beweisen, dass du auf bist** (optional): Anwesenheit in Bad, Flur oder Küche beendet den Wecker ohne Wartezeit — außer das Bett ist noch belegt, denn dann läuft vielleicht jemand anderes herum
- **Schon auf?** Hast du das Bett kurz vor der Weckzeit verlassen, klingelt er einmal zur Erinnerung und gibt dann Ruhe

**Ausschalten im Liegen gilt als Reflex** und pausiert den Wecker nur für `alarm_verify_seconds`. „Trotzdem aus“ in der Karte (oder `force: true` bei `herold.alarm_dismiss`) beendet ihn trotzdem — für den Tag, an dem der Sensor danebenliegt. Die ganze Prüfung lässt sich in den Optionen abschalten.

**Wieder hinlegen.** Trägst du bei „Erneut klingeln, wenn du dich wieder hinlegst“ Minuten ein, kommt ein Wecker zurück, für den du schon aufgestanden warst. Standardmäßig aus.

**Schlummern per Sprache** stellt eine echte Frage. Mit `voice_snooze` nutzt der Satellit `assist_satellite.ask_question` und hört auf die Antwort: „schlummern" / „snooze" / „noch fünf Minuten" verschiebt, „aus" / „ich bin wach" / „stopp" beendet. Braucht ein Home Assistant mit `assist_satellite.ask_question`; ohne das loggt der Wecker eine Warnung und klingelt normal weiter.

**Songs werden gespielt, nicht neu gestartet.** Mit `sound_mode: media` oder `music_assistant` startet der Wecker den Titel einmal, spätere Durchgänge drehen nur lauter — ein erneutes `play_media` alle 45 Sekunden würde den Song neu starten oder zum nächsten springen. Die Lautstärke wird für die gesamte Weckdauer gehalten statt zwischen den Durchgängen zurückgesetzt, und Ausschalten oder Schlummern stoppt die Wiedergabe.

**Die Lautstärke** bleibt zwischen einer einstellbaren Unter- und Obergrenze (Optionen → Wecker). Der erste Durchgang startet an der Untergrenze und klettert Richtung Obergrenze, solange du nicht reagierst — ein abends leise gedrehter Lautsprecher kann den Wecker also nicht mehr schlucken. Bei den mitgelieferten Tönen erklingt der Ton in späteren Durchgängen außerdem zwei- bis dreimal.

**Wo er klingelt.** Ohne Vorgabe sucht Herold das Ziel selbst: im Bett → Schlafzimmer, schon auf → aktiver Raum, nichts belegt → Schlafzimmer. Das ist geraten und kann daneben liegen — der Media Player des aktiven Raums ist womöglich ein Fernseher. Zwei Felder pro Wecker überschreiben das:

| Feld | Wirkung |
|---|---|
| `target` | Bindet diesen Wecker an einen bestimmten `media_player` oder `assist_satellite`. Gewinnt immer |
| `follow_me` | Klingelt dort, wo du gerade bist — ohne Bettsensor, Schlafzimmer und konfigurierten Weckerlautsprecher. Für ein Nickerchen auf der Couch oder einen Timer am Schreibtisch |

Beides steht in der Karte unter *Wo klingelt er*; dort zeigt sie auch, worauf ein automatisch aufgelöster Wecker gerade zeigt. Für einen hausweiten Standard stattdessen den Weckerlautsprecher in Optionen → Wecker setzen.

Media Player mit `device_class: tv` stehen in einer eigenen Gruppe und werden markiert, wenn du sie wählst. Ein Fernseher ist ein schlechter Wecker: er schläft nachts, wacht langsam auf, und sein Streaming-Stack verweigert etliche ganz normale Audiodateien — ein Apple TV besonders.

**Kein Wecker hängt an einem einzigen Lautsprecher.** Jeder Durchgang geht eine Liste durch: der gewählte Lautsprecher, der des Raums, dann der Satellit, der neben der Ansage auch den Ton spielt. Herold geht weiter, wenn ein Gerät offline ist, die Datei verweigert, nicht antwortet oder den Ton annimmt, ohne ihn je zu spielen.

**Vor dem Ton** steigt das Licht von einem warmen Glimmen bis zur eingestellten Helligkeit (Standard 20 Minuten vorher, bis 60 %), und die Rollläden öffnen (Standard 5 Minuten vorher). `0` schaltet eine Stufe ab. Eine Lampe, die du von Hand ausmachst, bleibt aus. Die **Guten-Morgen-Routine** (Skript oder Szene) läuft, sobald du wirklich auf bist — nicht beim Schlummern und nicht nach einem Wecker, auf den niemand reagiert hat.

**Ein besserer Moment.** Mit einem Bewegungssensor im Bett und „darf bis zu … Minuten früher klingeln“ klingelt der Wecker, sobald du in diesem Zeitraum unruhig wirst. Standardmäßig aus.

**Arbeitswecker** mit `workday_only` werden übersprungen, wenn der Arbeitstag-Sensor aus oder der Krankheits-Schalter an ist. Einmalige und Feiertagswecker klingeln trotzdem — dafür stellt man sie ja.

**Schlummern und ausschalten geht von überall:** über die Karte, zwei Knopf-Entitäten (`button.*_schlummern`, `button.*_wecker_aus`), eine stille Benachrichtigung mit Knöpfen auf den Push-Handys, jeden Taster, den du in den Optionen auswählst (`button`, `event`, `input_button` oder `binary_sensor`), oder den Assistenten.

**Dienste:** `herold.alarm_snooze`, `herold.alarm_dismiss`, `herold.alarm_update`, `herold.alarm_skip_next`, `herold.alarm_cancel`. Ohne `id` beziehen sich Snooze und Dismiss auf den klingelnden Wecker; klingelt keiner, melden sie einen Fehler.

**Neustarts.** Ein Wecker, der klingelte oder schlummerte, macht nach einem Neustart weiter. Einer, der fällig wurde, während Home Assistant aus war, klingelt innerhalb von 15 Minuten nach und gilt danach als verpasst.

**Für Automationen:** `sensor.herold_naechster_wecker` (Timestamp, dazu `target` und `in_bed`), `binary_sensor.herold_wecker_klingelt`, plus die Events `herold_alarm_set`, `herold_alarm_triggered`, `herold_alarm_snoozed`, `herold_alarm_dismissed` (mit `reason`: `manual`, `got_up` oder `already_up`), `herold_alarm_skipped`, `herold_alarm_missed` (mit `reason`: `no_reaction` oder `offline`), `herold_alarm_pre`.

## Lautstärke & Ruhezeiten

Pro Raum lassen sich drei Lautstärkestufen hinterlegen (Optionen → Räume): **leise**, **normal**, **laut**. Herold setzt die passende Stufe vor der Durchsage und stellt danach die vorherige Lautstärke wieder her — erst wenn der Player wirklich fertig gesprochen hat. Stufen, die du leer lässt, ändern nichts: Ohne Konfiguration bleibt alles wie bisher.

Welche Stufe genommen wird: **P4 immer laut**, sonst **normal** — außer innerhalb der **Ruhezeiten** (Optionen → Nicht stören, z.B. 22:00–07:00), dann **leise**. Ein Alarm um drei Uhr nachts bleibt also laut, eine normale Meldung nicht.

## Erinnerungen an Ereignisse knüpfen

Neben zeitbasierten Erinnerungen kann Herold auf **Zustandsänderungen** warten — kleine Einmal-Automationen, die sich der Assistent selbst anlegt:

> „Erinnere mich daran, dem Postboten das Paket mitzugeben, wenn ich das nächste Mal die Haustür öffne."

```yaml
service: herold.watch
data:
  entity_id: binary_sensor.front_door
  to_state: "on"
  message: Denk an das Paket für den Postboten!
  priority: 3
  ttl_hours: 72        # 0 = verfällt nie
```

Auch numerisch (`above` / `below`, feuert nur beim Überschreiten, nicht dauerhaft):

```yaml
service: herold.watch
data:
  entity_id: sensor.outdoor_temperature
  below: 5
  message: Es wird frostig — denk an die Pflanzen auf dem Balkon.
```

Beobachtungen sind einmalig (danach löschen sie sich selbst), überleben Neustarts, verfallen nach der TTL und tauchen in der Karte unter „Geplant → Nach Ereignis" auf. Automationen können auf `herold_watch_triggered` triggern.

Das LLM legt sie über `herold_remind_when` an und muss die exakte Entity-ID **nicht** kennen: Die Angabe wird gegen die exponierten Entities, ihre Klarnamen und ihre Sprach-Aliase gematcht — „Klimaanlage Arbeitszimmer" findet sich also von selbst. Passt nichts, nennt die Fehlermeldung konkrete Entity-IDs, damit sich das Modell korrigieren kann statt erneut zu raten. `to_state: "on"` funktioniert in jeder Domain: Bei Entities, die nie „on" melden (climate, media_player, cover, …), übersetzt Herold das in „hat den Aus-Zustand verlassen" — also genau das, was „geht an" bedeutet.

## Dashboard-Karte

Herold bringt eine eigene Lovelace-Karte mit — sie wird von der Integration automatisch als Ressource geladen, kein manuelles Registrieren nötig. Einfach im Dashboard **Karte hinzufügen → „Herold Card"** wählen oder per YAML:

```yaml
type: custom:herold-card
title: Herold
```

Vier Tabs:

- **📥 Inbox** — offene Fragen mit Antwort-Buttons (Ja/Nein bzw. Choice-Optionen direkt klickbar) und die Todo-Liste mit Abhaken/Löschen
- **🕐 Geplant** — anstehende Zustellungen mit Countdown und Cancel-Button, getrennt nach „Nach Zeit" und „Nach Ereignis"
- **⏰ Wecker** — gestellte Wecker mit Schlummern, Beenden und Löschen
- **📜 Logbuch** — die letzten 50 Ereignisse (zugestellt, verworfen inkl. Grund, beantwortet, eskaliert, Rate-Limit, …) aus `sensor.herold_verlauf` — überlebt Neustarts

Die Entities werden automatisch erkannt; bei Bedarf per `todo_entity`, `pending_entity`, `scheduled_entity`, `history_entity`, `watches_entity` oder `alarms_entity` überschreibbar.

## Eskalation, Rate-Limiting, DND-Sessions, Vorlagen

**Escalation** (bei `herold.query`): unbeantwortete Fragen werden nach Zeitplan mit höherer Priorität erneut zugestellt:

```yaml
service: herold.query
data:
  question: "Haustür ist offen — soll ich abschließen?"
  priority: 2
  voice_timeout_seconds: 60     # keine Voice-Antwort → Buttons nach Telegram
  escalation:
    - after_minutes: 5
      raise_to_priority: 3
    - after_minutes: 15
      raise_to_priority: 4
```

**Rate-Limiting** (automatisch): P3 hat 60 s Cooldown pro Tag/Nachricht (Dedup), P2 max. 3 pro 5 Minuten — Überschuss wird gesammelt und als eine aggregierte Meldung nachgeliefert („3 Meldungen: …"). P4 ist nie limitiert. Bypass per `ignore_rate_limit: true`. Drops sind im `reason`-Attribut von `sensor.herold_letzte_zustellung` sichtbar.

**DND-Sessions:** `herold.dnd_on` mit `until: "+1h"` / `until: "15:30"` oder `until_home: true` — endet automatisch, überlebt Neustarts. `herold.dnd_off` oder der Schalter beenden die Session manuell.

**Vorlagen** (Optionen → Vorlagen): wiederverwendbare Nachrichten mit Jinja-Platzhaltern:

```yaml
service: herold.send
data:
  template: appliance_done      # Vorlage: "{{ appliance }} ist fertig"
  template_vars:
    appliance: Waschmaschine
```

### Prioritätsmodell

| Prio | Name | Verhalten |
|---|---|---|
| 0 | Intern | LLM-Self-Callback via `conversation.process`, nie user-facing |
| 1 | Todo | Landet still in `todo.herold_eingang` |
| 2 | Normal | Voice wenn zuhause, sonst Push + Telegram; blockiert bei DND |
| 3 | Wichtig | Voice + Push + Telegram, ignoriert DND |
| 4 | Alarm | Warn-Durchsage + Alarm-Blinken + Critical Push + Telegram, ignoriert DND |

## Migration vom Script

Herold ist als Drop-in-Nachfolger des Omnichannel-Communicator-Scripts konzipiert:

- **`input_boolean.do_not_disturb`** kann im DND-Schritt als *externe DND-Entität* eingetragen werden — bestehende Automationen (Goodnight, Sport-Popup) bleiben unverändert.
- **Callback-Events bleiben bit-exakt kompatibel:** `callback_event: AI_CONFIRM` (Default) erzeugt Telegram-Buttons mit den Callback-Daten `/AI_YES` / `/AI_NO` — **ohne** CONFIRM-Teil, exakt wie das Original-Script. Bestehende `telegram_callback`-Automationen laufen unverändert weiter; Herold feuert bei Antwort zusätzlich das HA-Event `AI_YES`/`AI_NO` (bzw. `<custom>_YES`/`_NO`) und `herold_answered`. Herold ruft bewusst **kein** `answer_callback_query` auf — das macht weiterhin deine bestehende Handler-Automation.
- **Offene Fragen (`mode: open`)** spiegeln die Frage weiterhin in den konfigurierten `input_text`-Helper (z.B. `input_text.pending_question`), damit die bestehende Telegram-Chat-Automation den Kontext behält.
- **Empfohlener Rollout:** Integration parallel zum Script installieren, Verhalten vergleichen, Automationen schrittweise auf `herold.send` migrieren, Script erst nach zwei stabilen Wochen löschen.

## Entwicklung

```bash
./scripts/setup-dev.sh /pfad/zu/ha-config   # symlinkt die Integration
```

Testsuite ausführen:

```bash
pip install -r requirements_test.txt && pytest tests/
```

## Lizenz

[MIT](LICENSE)
