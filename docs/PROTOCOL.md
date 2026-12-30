# Architecture and protocol

Three parts, one responsibility each:

```
Claude Code session A ─┐ (mod: tessera-bridge, one instance per session)
Claude Code session B ─┤ POST /api/tessera_claude/v1/{report,claim,end}   long-lived token
Claude Code session C ─┘            │
                                    ▼
                   Home Assistant: custom_components/tessera_claude
                   registry (sessions, questions, limits, single winner)
                   sensor.claude_sessions …, services get_overview / get_question / get_hint / answer
                                    │  entity attributes (Tessera app → tile)      ▲ tessera::send (call_service, return_response)
                                    ▼                                               │
                   Tessera screen: plugin claude_sessions (tile, cards, popup, top bar item)
```

- **The mod** sees exactly one session (in bypassPermissions a question the app answers by itself within 10 s is never reported): the engine runs one session per process (`$.session.id()`; after `/clear`
  or a resume it goes on under another id), and its hooks run in every session that loads the plugin, whether that
  session is selected in the Desktop app or not. There is no API to see other sessions from a mod, so every session
  reports itself and nothing else. Nothing in the mod is shared with another session: the state is keyed by session
  id, and a new id starts a new bridge.
- **The integration** is the registry and the one place that decides who answered a question. It is in-memory: a
  restart of Home Assistant forgets everything, and the bridges' next reports (within 1.5 s while a question is
  open, 15 s otherwise) rebuild it. Handles the display uses carry a token of the registry's life, so an answer from
  before a restart fits nothing after it.
- **The plugin** draws and answers. It talks to Home Assistant only: the sensor's attributes come with the tile, and
  the services through `tessera::send` (the Tessera app calls them with `return_response` and hands back the answer,
  bounded: texts 48 bytes, about 3 KB in all).

## Identity

| Thing | Id | Who makes it |
|---|---|---|
| Installation of the mod (a computer) | `instance`: 8 random characters, kept in the mod's `$.store` | the mod, once |
| Session | `<instance>.<session id>` | the mod (`$.session.id()`) |
| Question | the AskUserQuestion call's `tool_use_id`, plus a `nonce` per registration | the mod |
| Part of a question, option | `p0`…`p3`, `o0`…`o3` | the mod |
| Handle of a session, of a question | `s<token><n>`, `q<token><n>` (`sab3`, `qab7`): short, never reused | the integration |

Texts (titles, labels, question texts, session names) are for showing only; nothing is matched by them.

## The mod → the integration

All JSON, `POST`, `Authorization: Bearer <long-lived token>`.

### `/api/tessera_claude/v1/report`

The whole state of one session, sent on every change, every 15 s as a heartbeat, and every 1.5 s while a question of
the session is open (the reply doubles as the poll):

```json
{
  "instance": "k3j9x2ab", "session": "7c0e…", "seq": 1764612000000,
  "name": "tessera-bridge", "instance_name": "workstation", "model": "claude", "cwd": "/home/me/tessera-bridge",
  "state": "asking",                      // idle | working | asking | permission
  "detail": "",                           // the permission hint's text while state is permission
  "context": { "percent": 37, "tokens": 370000, "window": 1000000 },   // or null while unknown
  "limits": [ { "kind": "five_hour", "percent": 44, "resets_at": "2026-11-03T22:00:00Z" } ],
  "limits_age": 2,                        // seconds since this session measured its limits; null for never
  "tasks": [ { "id": "a1b2…", "kind": "agent", "title": "Review", "age": 310, "done": 2, "total": 5, "note": "tests", "calls": 14 } ],   // background tasks; done, total, note only once the task reported a step; calls for agents only
  "questions": [ { "id": "toolu_01…", "nonce": "x8z1k0p3", "parts": [
      { "id": "p0", "header": "Approach", "text": "Which way?", "multi": false,
        "options": [ { "id": "o0", "label": "A", "description": "…" }, { "id": "o1", "label": "B", "description": "" } ] } ] } ]
}
```

`leitstand` comes only from a mod with the option `leitstand` on and the owl-leitstand mod present (a Claude Code mod
that shows the Desktop app's sessions and keeps its Hausmeister's findings); otherwise the key is absent. The mod reads
the leitstand's board from that mod's state (`$.state.get` of `owl-leitstand.board`, read only) before each report:

```json
"leitstand": {
  "self": "local_9a…",                    // this session's own id in the app, from its children ("" while unknown)
  "fetched": 1764612000000,               // when the leitstand read its list, this computer's milliseconds
  "rows": [ { "id": "local_7c…", "title": "Router tests", "cwd": "/home/me/router-tests",
              "parent": "local_9a…",      // the session that started it ("" none)
              "befund": "haengt" } ]      // geprueft | haengt | archivierbar | ""
}
```

The app never lists the session that asks, so a board has every Desktop session but its own. The integration reads
only the boards of the live sessions (not lost, not ended) of one computer (`instance`), the newest board's row
standing, and finds a session's own row: `self` when its children name it; else a row whose id is the engine's session
id (or `local_` and it); else, for a live session, the one row in its `cwd` that its own board lacks and every other
live board read no earlier than its own (`fetched` >= its own) lists. A board read earlier may still list a session
archived since. A row found so stays the session's while it fits (it is in a live board, in the session's folder, not
in its own board), so the card does not flicker while the session's own board is the newest. Never from an empty board
(a terminal's leitstand sends one). A row two sessions claim is nobody's; not sure is no match. The board is bounded: at
most 40 rows, `title` 48 chars, ids 64; `cwd` goes up to 1024 chars and the integration cuts it as it cuts the session's
own (256), so the two match. A board with an error or never read is not sent. The mod reads the board in its tick,
never waiting for it before a report: a read that hangs holds up no report.

When the app itself named the session to the leitstand (its state `self`), the block also has `"known": true` and
`"parent"` (the session that started it, "" for a main one): `self` is then sure and nothing is guessed. The report of
a session another one started carries `"sub": true`.

With the option on, the session's agents are the ones the leitstand's cards show (its state `agents`): those at work in
`tasks`, with `name` and `percent` (0..100, kept at 99 at most while the agent runs) beside `done`, `total` and `note`;
those that ended in the last 30 minutes, three at most, in `ended`:
`[ { "id", "name", "title", "state": "done|failed|stopped|over", "ago": 60, "took": 540 } ]` (`took` absent when the end
was not heard). A key of its own, so an older integration does not take them for running ones. An agent the leitstand
has no card of is reported as before.

From mod 0.4.0 (integration 0.4.0, owl-leitstand 0.8.0) a report also has the project's roadmap, when the leitstand's
card shows one (its state `fahrplan`, read from the project's `docs/roadmap.json`; the bridge never opens the file):
`"roadmap": { "title", "done": 3, "total": 7, "running": ["…"], "next": ["…"] }`, at most 2 stages at work and 3 next.
It stands beside `leitstand`, not in it, and is absent without a file, with one that cannot be read, or without a stage.
Sessions of one instance whose roadmaps have the same title are one project; the one further along stands. A lost or
ended session shows none.

`tasks` lists the session's background tasks (`kind`: shell, agent, monitor, workflow; `age` in seconds, as the clocks differ). `done`, `total` and `note` come from the step tools (`mcp__clawd-hq__step`, `mcp__savvy-progress__step`) a background agent calls in its loop, matched to the task by the Agent tool's `agentId`; a task without a report carries none of them. The mod reads them from the model's response of the agent's loop (`turn.step`, its `toolUses`), not from the tool call: a step tool is answered inside its owner plugin's own `tool.call` hook, which no hook beneath it and no PostToolUse ever hears. `calls` counts the agent's tool calls that ran so far (agents only, from 0), from the `tool.call` hook once the call returned a result without error: a call the model asked for but that was refused (permission, a hook's deny) or failed is not counted, and step reports are none. What the screen can show of an agent that reports no step, for example because its type's tool list lacks the step tool. A changed count rides on the next report (the 15 s heartbeat at the latest); a step is reported at once. A background shell or monitor an agent's loop starts is that agent's: it ends with the agent, and when a session has more than 8 tasks, a task past 24 hours goes first, then the oldest shell or monitor, then the oldest of the rest. Bounds on both sides: `age` 0..86400 (a non-finite age is 0), `total` and `done` at most 10000 (`done` <= `total`), `calls` at most 1000000; the integration reads at most the first 32 entries of `tasks`. The integration cuts `note` to 40 chars and keeps at most 16 tasks per session.

Reply: `{ "ok": true, "handle": "sab3", "questions": { "toolu_01…": { "status": "open|answered|cancelled|unknown",
"by": "display|pc", "answer": { "p0": ["o1"] }, "nonce": "…", "handle": "qab7" } } }`. A report with a `seq` lower than
the last one seen changes nothing (`"stale": true`) but is still answered as a poll; the mod's `seq` is at least its
computer's clock in milliseconds, so a session resumed under the same id goes on above its last one. A question the session no longer
lists is cancelled; one listed with another nonce is a new registration (new handle), the old one over.

#### Who rings

One device rings for a question or a permission prompt, Tessera first, and only for a main session. Every reply to a
report has `"rings": { "question", "hint" }` (whether the house can be heard: a player that is available, `notify` not
`none`, Chime TTS installed; for `hint` also the option for hints) and `"announced"` (whether this very report made it
announce something). The mod keeps `{ question, hint, at, announcedAt, hintDelayMs }` in its state as `ring`
(`tessera-bridge.ring`), `at` and `announcedAt` on this computer's clock; after a failed report `question` and `hint` are
false. owl-leitstand (0.7.0) reads it when something is asked: it stays silent once `announcedAt` is past the moment of
the question, and rings on the PC when `ring` says no, is older than 45 s, or no announcement came (14 s for a question,
`hintDelayMs` + 6 s for a permission prompt). A report with `sub: true` raises its events on the bus (`sub: true` in
them) and is never announced. With an older mod or integration on either side, both ring as before.

### `/api/tessera_claude/v1/claim`

The PC answered or dismissed the question: `{ "instance", "session", "id", "nonce", "by": "pc", "outcome":
"answered|cancelled" }`. Reply `{ "accepted": true }` when the PC's answer stands, or `{ "accepted": false, "status":
"answered", "by": "display", "answer": {…} }` when a display was first: then the mod returns the display's answer to
the model, so exactly one answer takes effect. Unknown question (a restart in between): accepted.

### `/api/tessera_claude/v1/end`

`{ "instance", "session", "reason" }`: the session shows as ended for a minute, its questions are cancelled, then
it goes.

## The display → the integration

Services with a response; the plugin names them under `permissions.ha_commands`.

| Service | Data | Response |
|---|---|---|
| `tessera_claude.get_overview` | – | `{ "sessions": [ { "h", "name", "pc", "state": "idle|work|ask|perm|lost|end", "ctx", "asks", "q", "detail", "fb", "up" } ], "limits": { "at", "kinds": { "five_hour": { "percent", "resets_at" }, … } } }`; `fb` (the owl-leitstand's finding: `ok`, `stuck`, `done`) and `up` (who started the session: its name in the list, else its title in the app, ≤24 chars) only where the leitstand says something of that session |
| `tessera_claude.get_question` | `{ "question": "qab7", "display": "kitchen" }` | `{ "h", "rev", "status", "session", "name", "answerable", "parts": [ { "id", "header", "text", "lines": ["…≤46 bytes"], "multi", "options": [ { "id", "label", "description" } ] } ] }` |
| `tessera_claude.get_hint` | `{ "session": "sab5" }` | `{ "h", "name", "state", "detail" }` |
| `tessera_claude.answer` | `{ "question": "qab7", "rev": 41, "answers": { "p0": ["o1"], "p1": ["o0", "o2"] }, "display": "kitchen" }` | `{ "accepted": true }` or `{ "accepted": false, "reason": "answered|stale|cancelled|ended|unknown|bad_answer|view_only", "by": "display|pc" }` |
| `tessera_claude.get_background` | – | `{ "tasks": [ { "title", "kind", "session", "at", "hm", "done", "total", "note", "calls", "name", "pct" } ] }`, newest first, then the agents that ended (`"state"`, `"took"` in seconds, -1 unknown), at most 10 rows and 2900 bytes; `name` and `pct` only when known; `done` -1 and `total` 0 while unknown, `note` `""` for none, `calls` -1 while unknown |
| `tessera_claude.set_notify` | `{ "mode": "speech|tone|none" }` | `{ "notify": "speech|tone|none" }` (stored in the entry's options, the same value as the options form) |

An answer is checked before it counts: every part answered, one option for a single choice, only option ids that
exist, the `rev` the display saw, the question still open and its session alive. The first valid answer wins; every
later one (a second display, a double tap, the PC) is refused with the reason.

`display` is the name the screen gives itself: its ESPHome device name (plugin 0.1.18). The option `answer_displays`
of the integration (0.5.0) lists the screens that may answer, compared trimmed and in lower case. Empty, every screen
answers. Set, `get_question` says `"answerable": false` to a screen that is not listed (or names nobody) and `answer`
refuses it with `view_only`, before the question is looked at. The name is the screen's own word: the list keeps a
screen in a shared room from answering, it does not prove who called (that is `allowed_users`).

## Sensors

| Entity | State | Attributes |
|---|---|---|
| `sensor.claude_sessions` | sessions alive | `rev` (from 0.5.2 it moves with news and at least once a minute while sessions report, before with every report; no tile may list it, see below), `event` (`question:qab7` / `hint:sab5`, changes with every new one), `event_rev`, `open`, and parallel lists of at most 12 sessions, asking ones first: `h`, `names` (≤24 chars), `states`, `ctx` (-1 unknown), `asks`, `q` (the first open question's handle, `""` for none); `active` (sessions working, asking or waiting for approval; a lost one is not), `active_since` (epoch since which the oldest of them is active without a break, 0 for none), `last_active` (epoch of the last activity, 0 for none; from 0.5.1 a session at work counts with its start, so it stands still between two reports); the limits `l5h`, `l5h_at` (epoch), `lwk`, `lwk_at`, `lx_names`, `lx`; `notify` (`speech`, `tone` or `none`, the announce mode) |
| `sensor.claude_background` | background tasks | parallel lists, newest first, at most 10: `bg_titles`, `bg_kinds`, `bg_sess`, `bg_at` (epoch), `bg_hm` (local `HH:MM`), `bg_done` (-1 unknown), `bg_total` (0 unknown), `bg_calls` (an agent's tool calls, -1 unknown), `bg_names` (an agent's name, `""` for none), `bg_pct` (-1 unknown) |
| `sensor.claude_roadmap` | projects with a roadmap | parallel lists, at most 6 projects, those at work first: `rm_names`, `rm_done`, `rm_total`, `rm_run` (how many of the stages below are at work), `rm_s1` … `rm_s5` (the stages ahead, those at work first, `""` for none, cut to 36 chars). Unrecorded |
| `sensor.claude_questions` | open questions | `questions` (handle, session, text), `event`, `event_rev` |
| `sensor.claude_limit_5h`, `sensor.claude_limit_week` | percent used, `unknown` until reported | `resets_at`, `resets_in` |
| `sensor.claude_5h_reset` | `1h 09m` | `resets_at` |
| `sensor.claude_limits` | other windows | one attribute per kind (a model's weekly window) |

Tessera sends a tile again when an attribute in its `attributes` list (tessera-plugin.yaml) changed, each time as an
action call that Home Assistant's recorder keeps. So a tile lists nothing that moves with every report; `rev` reaches the
screen on its own (plugin.yaml), for the cards and the popup.

The recorder also writes a row for every state that differs, even when only an unrecorded attribute did. So no sensor has an
attribute that moves by itself: a report that says nothing new changes no state (0.5.2).

The limits are the account's, from the computer that reported last; never summed over sessions. A session's context
is its own, in the lists; there is no single `sensor.claude_context` any more (it could only ever show one session).

## Events on the bus

`tessera_claude_question` (`handle`, `session`, `text`, `sub`) once per new question and `tessera_claude_hint` (`handle`,
`session`, `detail`, `sub`) once per new permission hint, for automations of your own (a notification, a light). With a
player in the integration's options the same moments follow the `notify` mode: `speech` plays a chime and the spoken
text through Chime TTS, `tone` the chime alone, `none` nothing (the events fire in every mode).

## States of a session

| State | From |
|---|---|
| `idle` | between turns |
| `working` | `turn.start` until `turn.complete` |
| `asking` | an AskUserQuestion call is open |
| `permission` | a permission prompt to the person stayed open longer than the hint delay (default 8 s); `detail` says which call. An ask the classifier answers (auto mode) or nobody is asked about (bypassPermissions, dontAsk) never is one: the mod reads the mode from the classic hooks and, in auto mode, waits for the PermissionRequest that hands a call to the person |
| `lost` | no report for 45 s (the PC sleeps, the network is away); forgotten after 10 min |
| `ended` | `session.end`; gone after a minute |

A session's `turn.complete`, abort or end settles only that session's questions and hints.

## Limits of the transport, and what is done about them

- A text in a service's answer is cut to 48 bytes by the Tessera app: a question travels as `lines` of ≤ 46 bytes
  (at most 6, the last ending in …), option labels and descriptions are bounded at the integration (descriptions
  40 chars), session names at 24.
- A tile's data is about 2.6 KB: the sensor's lists carry at most 12 sessions; the overview service (no such
  limit, about 3 KB) carries them all and the cards page through them.
- An answer the display sends is at most 512 bytes: handles and option ids only, never texts.
- Free text ("Other") cannot be typed on the screen: **On the PC** leaves the question to the dialog there, which
  stays open the whole time anyway.
- A permission prompt is never answered on the screen; the mod only reports it.
