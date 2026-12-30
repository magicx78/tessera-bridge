# Claude sessions

> Needs the **Tessera Claude** integration in Home Assistant and the **tessera-bridge** mod in Claude Code (Desktop app or terminal). Both are in the same repository as this plugin.

Every running Claude Code session on the screen: which ones work, wait for an answer or for an approval, how full their context is, and the account's 5-hour and weekly limits. When Claude asks a question with choices, the screen shows it and a tap answers it — in the right session, also one that is not selected on the PC. Several sessions may ask at once; each question stays until it is answered, on the screen or on the PC.

## What it adds

- **Claude sessions** (tile, 1x1 to 3x3): the sessions and their states, the open questions as a badge, the limits on the last line (from 2 rows up). A tap opens the sessions card.
- **Claude active** (tile, 1x1 to 2x3, or the whole page; option **Instrument look** for a face that stays dark in both looks): whether Claude works, since when and in how many sessions; red as a whole while a question waits, and a tap opens it. Option **Animation**: a small picture that works, sleeps and waits with you — *Building a mosaic*, *Mosaic muncher*, *Claude spark* or *None*. On a wide tile it takes the right half; the number and the session names stay at the left.
- **Claude limits** (tile, 1x1 to 3x2): the 5-hour and the weekly limit as bars, each with a mark where an even pace would stand and when it starts anew; amber from 70 %, red from 90 %. A window of one model that Claude Code reports (a Fable or Opus week, say) comes as a further bar. Option **Window**: *Both* (default), *5 hours* or *Week* — with one window the tile looks like a meter tile: the percent big, the bar at the bottom, "reset in ..." in the corner. Two 1x1 tiles side by side show both windows large.
- **Claude in the background** (tile, 1x1 to 3x3, or the whole page; option **Instrument look**): what runs in the background of the sessions (shells, agents, monitors, workflows), newest first, with its start time and, where a task says how far it is, its percent and a bar. An agent shows its name and what it does; other tasks turn amber from one hour, red from four. A tap opens the background card. Reads `sensor.claude_background`.
- **Claude roadmap** (tile, 1x1 to 3x3): how far each project is by its `docs/roadmap.json`: how many stages are done, a bar, the stage at work and the ones that come next, as the owl-leitstand mod shows it on the PC. In one cell, the percent of the project at work. A project shows while one of its sessions reports.
- **The background card**: every background task with its session, since when, its progress ("2 of 5 steps · 40%") and the note it gave last. With the owl-leitstand mod the agents are the ones its cards show on the PC, with their state; those that ended stay for up to 30 minutes.
- **The sessions card**: every session with its computer, context and what it waits for, a page at a time. A tap on a session with a question opens that question. With the **owl-leitstand** mod (a choice, below), each session also shows its Hausmeister's finding (*stuck*, *can be archived*, *checked*) and which session started it (*from router*).
- **The question card**: the question, its options as keys (several parts one after another; a multi-select with a Send key), and **On the PC** to leave it to the computer. The answer is confirmed by Home Assistant: exactly one answer counts, whoever was first.
- **A popup** when a new question arrives (a tap opens it) and when a session waits for a permission on the PC (which is answered there). Each has a switch under Settings, and the switches take effect at once: off closes an open popup of that kind. The row **Announce** chooses what Home Assistant plays for a new question or hint: *Speech*, *Tone* or *Nothing*.
- **A top bar item** with the number of open questions.

## Set up

1. In Home Assistant, install the Tessera Claude integration (HACS, custom repository `https://github.com/magicx78/tessera-bridge`, or copy `custom_components/tessera_claude` into `/config/custom_components/`), restart, add it under Settings → Integrations. A sound player, chime and speech engine there are optional (Chime TTS).
2. In Claude Code, install the tessera-bridge mod (`/plugin marketplace add magicx78/tessera-bridge`, then `/plugin install tessera-bridge@tessera-bridge`) and set the Home Assistant URL and a long-lived access token in its options. Every session that loads the mod reports itself. The token:
   - Best make it for a Home Assistant user of its own that is **not an administrator** (Settings → People → Users → Add user, leave *Administrator* off): a token can do everything its user can. If you filled **Allowed users** in the integration's options, add that user there.
   - Log in as that user, open the profile (your name at the bottom left) → **Security** → **Long-lived access tokens** → **Create token**, and copy it: Home Assistant shows it once.
   - The token is kept in the mod's options, on each PC you set it up on. Make one token per PC; when a PC goes, delete its token on the same page.
3. Add this plugin to a screen in Tessera: Plugins → **Add with a link** → `https://github.com/magicx78/tessera-bridge/tree/main/tessera-plugin/claude_sessions`. When asked for the sessions sensor, choose `sensor.claude_sessions`. The screen builds once.
4. In Layout, place the tiles you want (Plugins group): **Claude sessions**, **Claude active**, **Claude limits** with `sensor.claude_sessions`, **Claude in the background** with `sensor.claude_background`, **Claude roadmap** with `sensor.claude_roadmap`; optionally the **Claude questions** item in a top bar. The animation of **Claude active** and the window of **Claude limits** are chosen in the tile's settings.
5. Settings → Plugins → Claude sessions: whether a new question or a waiting permission opens a popup, and what is announced (**Announce**: Speech, Tone or Nothing; needs the integration 0.2.5).
6. For progress in the background, the integration 0.2.5 and the mod 0.2.4; for agents as on the PC, the integration 0.3.0, the mod 0.3.0 with its option **owl-leitstand** on, and owl-leitstand 0.7.0. For the roadmap, the integration 0.4.0, the mod 0.4.0 with the same option on, and owl-leitstand 0.8.0.
7. Only if you also use the **owl-leitstand** mod in Claude Code: in Claude Code, `/plugin` → Installed → tessera-bridge, set the option **owl-leitstand** to `on` (on every computer that has the leitstand), then `/reload-plugins`. The sessions card then shows each session's finding and who started it. Needs the integration 0.2.9 and the mod 0.2.11. Left `off` (the default), nothing of the leitstand is read and the card looks as before.

## Good to know

- Free text is not typed on the screen: such a question shows its choices only, and **On the PC** leaves it there.
- A permission prompt ("may I run this command?") is never answered on the screen: the popup is a hint.
- The screen shows "lost" for a session whose bridge stopped reporting (the PC sleeps, the network is away); it goes after ten minutes.
- The account's limits are the account's: the same for every session, never added up. A model window shows only once Claude Code reports one; until then the limits tile shows the 5-hour and the weekly bar.
- The animation moves one step a second with the tile's clock: no timer runs on the screen for it.
- Texts on the screen are bounded by the transport: a question travels as lines of up to 48 bytes, at most six lines; a long option description is cut.

## Boards tried

- Waveshare ESP32-P4-Module-DEV-KIT with a 7" 800x480 DSI touch screen.

Every other board: only as pictures of the bench, not on a real screen.

## Privacy

Nothing leaves your home: the screen talks to Home Assistant only, and the mod on your computers talks to Home Assistant only. The plugin uses no web service. But what Claude does on your PC becomes visible in the house, so know what you set up:

- **What the mod sends to Home Assistant:** the project folder's name and its full path, the computer's name (the option **Computer name**, if you fill it), the model, the context and the account's limits; Claude's questions with all their options; the titles of background tasks (a shell without a description: its shortened command) and an agent's progress notes; and for a permission prompt that waits, the **command line, file path or URL** it is about. With the option **owl-leitstand** on, also the titles and folders of the other sessions in the Desktop app, the names, tasks and outcome of this session's agents, and the title and up to five stages of the project's `docs/roadmap.json`.
- **Where that text goes:** a permission prompt's line shows on every screen with this plugin. It and the text of a question also go on Home Assistant's event bus (`tessera_claude_hint`, `tessera_claude_question`), and session names and task titles are attributes of the sensors. Home Assistant's database keeps all of these like any other event and state. **A command can hold a password or a key**, and then that is in the database too.
- **To send less:** set the mod's option **Permission hints** to `off`, and no line of a permission prompt is sent. To keep the events out of the database, name the two events under `recorder:` → `exclude:` → `event_types:` in Home Assistant's `configuration.yaml`.
- **Anyone who can touch a screen can answer Claude's questions**, and the session goes on with that answer. For a screen in a shared room, name the screens that may answer in Home Assistant: **Settings → Devices & Services → Tessera Claude → Configure → Screens that may answer** (integration 0.5.0, plugin 0.1.18). A screen that is not listed still shows the question, with "Answer on the PC" in place of the send key, and Home Assistant refuses its answer; this cannot be changed on the screen. Permission prompts are never answered on the screen.
