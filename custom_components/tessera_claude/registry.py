"""The registry: every Claude session the bridges report, its questions, and the account's limits.

Plain Python, no Home Assistant in it, so the rules of several sessions, several displays and the race between the
PC and a display are unit-tested on their own (tests/test_registry.py). The integration wraps it: the HTTP API feeds
`report`, `claim` and `end`; the display's services call `overview`, `question`, `hint` and `answer`; the sensors
read `snapshot`.

Identity is never a text. A session is `<instance>.<session id>` (the mod's installation and the engine's session
id); a question is that key plus the call's tool_use_id, with a nonce per registration; parts and options carry the
ids the mod gave them (`p0`, `o1`). The display works with short handles the registry hands out (`s3`, `q7`): a handle
names one registration and is never reused, so an answer that arrives late, twice or from before a restart finds no
open question to land on.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import math
import secrets
import string
from typing import Any, Callable

# A session that did not report for this long is "lost" (its bridge, PC or network is away) ...
LOST_AFTER = 45.0
# ... and gone from the list after this long without a word.
FORGET_AFTER = 10 * 60.0
# The counter `rev` moves with news, and at the latest after this long while reports come: a card whose question to Home
# Assistant got lost asks again with it.
REV_REFRESH = 60.0
# An ended session stays in the list this long, as "ended".
KEEP_ENDED = 60.0
# How many sessions the sensor's lists carry (the display pages through them).
LIST_LIMIT = 12
# The longest name in the sensor's lists.
NAME_LIMIT = 24
# How many background tasks a session keeps, and the background sensor's lists carry; the longest title.
TASK_LIMIT = 16
BACKGROUND_LIMIT = 10
TITLE_LIMIT = 48
# The longest progress note of a background task.
NOTE_LIMIT = 40
TASK_KINDS = ("shell", "agent", "monitor", "workflow")
# A report's task list is read this far, however long it is.
TASK_READ_LIMIT = 32
# The longest age a task is taken with (a day, as the mod keeps a task at most), and the highest counts.
AGE_LIMIT = 24 * 3600
PROGRESS_LIMIT = 10_000
# The agents of a session that ended lately (the owl-leitstand's cards), and how long the list keeps one.
ENDED_LIMIT = 3
ENDED_KEEP = 30 * 60.0
ENDED_STATES = ("done", "failed", "stopped", "over")
CALLS_LIMIT = 1_000_000
# How many questions a session's report registers (an AskUserQuestion call is one; the mod lists the open ones), and
# how many settled ones it no longer lists stay known until the prune.
QUESTION_LIMIT = 8
QUESTION_READ_LIMIT = QUESTION_LIMIT * 4
# How many limit windows (kinds) a reading keeps, how far its list is read, and the longest kind and reset text.
LIMIT_KINDS = 8
LIMIT_READ_LIMIT = LIMIT_KINDS * 4
KIND_LIMIT = 32
RESET_LIMIT = 40

# What the owl-leitstand mod knows of the Desktop app's sessions, as a bridge reports it (`leitstand`): at most this
# many rows per report, and the findings (`befund`) of its Hausmeister as the short codes the display reads.
LEITSTAND_ROWS = 40
BEFUND_CODES = {"geprueft": "ok", "haengt": "stuck", "archivierbar": "done"}

# The roadmaps of the projects (docs/roadmap.json, as the owl-leitstand's card shows it): how many the sensor's lists
# carry, how many stages ahead each names (those at work first), and the longest stage.
ROADMAP_LIMIT = 6
ROADMAP_RUNNING = 2
ROADMAP_STAGES = 5
STAGE_LIMIT = 36

STATE_ORDER = {"asking": 0, "permission": 1, "working": 2, "idle": 3, "lost": 4, "ended": 5}
# The states in which a session does something or waits for the person: what the activity tile counts.
ACTIVE_STATES = ("working", "asking", "permission")
STATE_CODES = {"asking": "ask", "permission": "perm", "working": "work", "idle": "idle", "lost": "lost", "ended": "end"}


@dataclass
class Session:
    key: str
    handle: str
    instance: str
    session_id: str
    name: str = ""
    instance_name: str = ""
    model: str = ""
    cwd: str = ""
    state: str = "idle"
    detail: str = ""
    context: dict[str, Any] | None = None
    seq: int = 0
    last_seen: float = 0.0
    ended: bool = False
    ended_at: float = 0.0
    # The permission hint the sound announced last, so it is said once.
    announced_hint: str = ""
    # Since when the session is active without a break (0: it is not), and when it was active last (0: never).
    active_since: float = 0.0
    last_active: float = 0.0
    # What runs in its background, as it reported last: id, kind, title and the start on the registry's clock.
    tasks: list[dict[str, Any]] | None = None
    # Its agents that ended lately, newest first (`_ended_of`).
    ended_agents: list[dict[str, Any]] | None = None
    # Another session started it (its bridge says so, from the owl-leitstand): it is shown, but nobody rings for it.
    sub: bool = False
    # The roadmap of its project (`_roadmap_of`); None when its bridge sends none.
    roadmap: dict[str, Any] | None = None
    # The owl-leitstand's board as this session read it last (`_board_of`); None when its bridge sends none.
    board: dict[str, Any] | None = None
    # The row of the boards found to be this session's own, kept while it still fits (`_own_row`).
    board_row: str = ""

    def shown_state(self, now: float) -> str:
        if self.ended:
            return "ended"
        if now - self.last_seen > LOST_AFTER:
            return "lost"
        return self.state


@dataclass
class Question:
    key: str  # <session key>|<tool_use_id>
    handle: str
    session_key: str
    tool_use_id: str
    nonce: str
    parts: list[dict[str, Any]]
    rev: int
    created: float
    status: str = "open"  # open | answered | cancelled
    by: str = ""  # display | pc
    answer: dict[str, list[str]] | None = None
    answered_by_display: str = ""  # which display, as it named itself
    announced: bool = False

    def status_reply(self) -> dict[str, Any]:
        reply: dict[str, Any] = {"status": self.status, "nonce": self.nonce, "handle": self.handle}
        if self.by:
            reply["by"] = self.by
        if self.answer is not None:
            reply["answer"] = self.answer
        return reply


# What the Tessera app hands a screen of a text in an answer: 48 bytes. A question travels as lines under that.
LINE_BYTES = 46
LINE_LIMIT = 6
DESCRIPTION_LIMIT = 40


def wrap_lines(text: str, max_bytes: int = LINE_BYTES, max_lines: int = LINE_LIMIT) -> list[str]:
    """Breaks a text into lines of at most `max_bytes` of UTF-8 at the spaces, a long word in the middle; at most
    `max_lines`, the last one ending in an ellipsis when the text went on."""
    words = text.split()
    lines: list[str] = []
    line = ""
    for word in words:
        while len(word.encode("utf-8")) > max_bytes:
            cut = word
            while len(cut.encode("utf-8")) > max_bytes - 1:
                cut = cut[:-1]
            if line:
                lines.append(line)
                line = ""
            lines.append(cut)
            word = word[len(cut):]
        candidate = f"{line} {word}" if line else word
        if len(candidate.encode("utf-8")) <= max_bytes:
            line = candidate
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while len((last + "…").encode("utf-8")) > max_bytes:
            last = last[:-1]
        lines[-1] = last.rstrip() + "…"
    return lines


def _text(value: Any, limit: int | None = None) -> str:
    """A text as reported, cut to `limit` characters; anything else is "". A lone surrogate (JSON may carry an
    unpaired \\ud800) is dropped: UTF-8 cannot encode it, and the line breaking and the state writer encode every text."""
    text = value if isinstance(value, str) else ""
    if limit is not None and len(text) > limit:
        text = text[: limit - 1] + "…"
    return text.encode("utf-8", "ignore").decode("utf-8")


def _count(value: Any, limit: int) -> int | None:
    """A whole number as reported, at most `limit`: a bool or a float is none."""
    return min(value, limit) if isinstance(value, int) and not isinstance(value, bool) else None


def _age(value: Any) -> float:
    """A task's age in seconds, 0..AGE_LIMIT: one that is no finite number is 0 (an int is clamped before it becomes a
    float, which a huge one could not)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    if isinstance(value, float) and not math.isfinite(value):
        return 0.0
    return float(min(max(value, 0), AGE_LIMIT))


def _progress(raw: dict[str, Any]) -> tuple[int | None, int | None]:
    """(done, total) of a task when both are sound (total >= 1, 0 <= done <= total, each at most PROGRESS_LIMIT), else
    (None, None)."""
    done, total = _count(raw.get("done"), PROGRESS_LIMIT), _count(raw.get("total"), PROGRESS_LIMIT)
    if done is None or total is None or total < 1 or not 0 <= done <= total:
        return None, None
    return done, total


def _percent(percent: int | None, done: int | None, total: int | None) -> int | None:
    """How far a running task is, 0..99: the percent it gave, else its steps'; None when it reported neither."""
    if percent is None or percent < 0:
        if done is None or total is None:
            return None
        percent = int(done * 100 / total + 0.5)
    return min(99, percent)


def _board_of(raw: Any) -> dict[str, Any] | None:
    """The `leitstand` block of a report: `self` (the session's own id in the Desktop app, "" while unknown), `fetched`
    (when the leitstand read its list, in its computer's milliseconds; 0 unknown) and the rows of the other Desktop
    sessions by id, each with its folder, its parent's id and its finding's code. None when the report has none."""
    if not isinstance(raw, dict):
        return None
    rows: dict[str, dict[str, str]] = {}
    items = raw.get("rows")
    for item in items[:LEITSTAND_ROWS] if isinstance(items, list) else []:
        row_id = _text(item.get("id"), 64) if isinstance(item, dict) else ""
        if not row_id or row_id in rows:
            continue
        rows[row_id] = {
            "title": _text(item.get("title"), NAME_LIMIT),
            "cwd": _text(item.get("cwd"), 256),
            "parent": _text(item.get("parent"), 64),
            "befund": BEFUND_CODES.get(item.get("befund"), "") if isinstance(item.get("befund"), str) else "",
        }
    known = raw.get("known") is True
    fetched = raw.get("fetched")
    fetched = fetched if isinstance(fetched, (int, float)) and not isinstance(fetched, bool) and math.isfinite(fetched) else 0
    return {
        "self": _text(raw.get("self"), 64),
        "known": known,
        "parent": _text(raw.get("parent"), 64) if known else "",
        "fetched": fetched,
        "rows": rows,
    }


def _roadmap_of(raw: Any) -> dict[str, Any] | None:
    """The `roadmap` block of a report: the title, `done` of `total` stages, and the stages ahead, the `running` first of
    them at work. None when the report has none or its count makes no sense."""
    if not isinstance(raw, dict):
        return None
    done, total = _progress(raw)
    if done is None or total is None:
        return None

    def stages(key: str) -> list[str]:
        items = raw.get(key)
        texts = [_text(item, STAGE_LIMIT) for item in (items[:ROADMAP_STAGES] if isinstance(items, list) else [])]
        return [text for text in texts if text]

    running = stages("running")[:ROADMAP_RUNNING]
    return {
        "title": _text(raw.get("title"), NAME_LIMIT),
        "done": done,
        "total": total,
        "running": len(running),
        "stages": (running + stages("next"))[:ROADMAP_STAGES],
    }


def _ended_of(raw: Any, now: float) -> list[dict[str, Any]]:
    """The `ended` block of a report: agents that ended lately, each with how it ended, when (on the registry's clock)
    and how many seconds it took (None while unknown)."""
    ended = []
    for item in raw[:ENDED_LIMIT] if isinstance(raw, list) else []:
        agent_id = _text(item.get("id"), 64) if isinstance(item, dict) else ""
        if not agent_id or item.get("state") not in ENDED_STATES:
            continue
        ended.append(
            {
                "id": agent_id,
                "kind": "agent",
                "name": _text(item.get("name"), NAME_LIMIT),
                "title": _text(item.get("title"), TITLE_LIMIT) or agent_id,
                "state": item["state"],
                "ended": now - _age(item.get("ago")),
                "took": round(_age(item["took"])) if "took" in item else None,
            }
        )
    return ended


def _limit_percent(value: Any) -> float | None:
    """A limit's percent when it is a finite number (no bool), else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:  # an int past any float
        return None
    return number if math.isfinite(number) else None


def _clean_limits(limits: list) -> list[dict[str, Any]]:
    """A reading's limit windows: kind, percent and reset, each kind once, at most LIMIT_KINDS of the first
    LIMIT_READ_LIMIT entries."""
    clean: dict[str, dict[str, Any]] = {}
    for raw in limits[:LIMIT_READ_LIMIT]:
        if not isinstance(raw, dict) or not isinstance(raw.get("kind"), str):
            continue
        kind = _text(raw["kind"], KIND_LIMIT)
        if not kind or kind in clean:
            continue
        resets_at = raw.get("resets_at")
        clean[kind] = {
            "kind": kind,
            "percent": _limit_percent(raw.get("percent")),
            "resets_at": _text(resets_at, RESET_LIMIT) if isinstance(resets_at, str) else None,
        }
        if len(clean) == LIMIT_KINDS:
            break
    return list(clean.values())


def _parts_of(raw: Any) -> list[dict[str, Any]]:
    parts: list[dict[str, Any]] = []
    if not isinstance(raw, list):
        return parts
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            continue
        options = []
        for option in item.get("options") or []:
            if isinstance(option, dict) and isinstance(option.get("id"), str):
                options.append(
                    {
                        "id": option["id"],
                        "label": _text(option.get("label")),
                        "description": _text(option.get("description"), DESCRIPTION_LIMIT),
                    }
                )
        parts.append(
            {
                "id": item["id"],
                "header": _text(item.get("header")),
                "text": _text(item.get("text")),
                "lines": wrap_lines(_text(item.get("text"))),
                "multi": item.get("multi") is True,
                "options": options,
            }
        )
    return parts


class Registry:
    """Sessions, questions and limits, and the one place that decides who answered a question first."""

    def __init__(self) -> None:
        self.sessions: dict[str, Session] = {}
        self.questions: dict[str, Question] = {}
        # The account's limits as each instance (computer) reported them last: (when, limits).
        self.limits: dict[str, tuple[float, list[dict[str, Any]]]] = {}
        # Handles carry a token of this registry's life, so a handle from before a restart fits nothing after it.
        self._boot = "".join(secrets.choice(string.ascii_lowercase) for _ in range(2))
        self._handles = 0
        # The kinds of event the report being taken raised (`report`).
        self._raised: list[str] = []
        self.rev = 0
        # What everyone could see when `rev` moved last, and when that was (`_moved`).
        self._shown: Any = None
        self._rev_at = 0.0
        self.event_rev = 0
        self.event = ""
        self._listeners: list[Callable[[], None]] = []
        # What happened since the last `take_events`: new questions and new hints, for sounds and HA events.
        self._pending_events: list[dict[str, Any]] = []
        # The last activity of a session that is gone from the list, so "last active an hour ago" outlives it.
        self._last_active = 0.0

    # ---- Listening ----

    def listen(self, callback: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(callback)

        def unlisten() -> None:
            self._listeners.remove(callback)

        return unlisten

    def _changed(self) -> None:
        """Something certainly changed."""
        self.rev += 1
        self._tell()

    def _tell(self) -> None:
        for callback in list(self._listeners):
            callback()

    def _moved(self, now: float) -> bool:
        """Moves `rev` when a sensor, a card or a popup has something new to show, or REV_REFRESH after it moved last.
        A session reports every few seconds, mostly the same again, and Home Assistant's recorder writes a row for every
        state that differs, also when only an unrecorded attribute like `rev` did."""
        shown = self._visible(now)
        if shown == self._shown and now - self._rev_at < REV_REFRESH:
            return False
        self._shown = shown
        self._rev_at = now
        self.rev += 1
        return True

    def _visible(self, now: float) -> tuple:
        """All the services and sensors say, without what moves by itself (`rev`, a time counted from now)."""
        snapshot = self.snapshot(now)
        del snapshot["rev"]
        return (
            snapshot,
            self.overview(now)["sessions"],
            self.limits_summary(now).get("kinds"),
            {q.handle: (q.status, q.by) for q in self.questions.values()},
            self.background(now),
            {agent["id"]: {k: v for k, v in agent.items() if k != "ended"} for agent in self.finished(now)},
            self.roadmaps(now),
        )

    def _event(self, kind: str, **data: Any) -> None:
        self.event_rev += 1
        self._raised.append(kind)
        self.event = f"{kind}:{data.get('handle', '')}"
        self._pending_events.append({"kind": kind, **data})

    def take_events(self) -> list[dict[str, Any]]:
        events, self._pending_events = self._pending_events, []
        return events

    def _handle(self, prefix: str) -> str:
        self._handles += 1
        return f"{prefix}{self._boot}{self._handles}"

    # ---- What the bridge sends ----

    def report(self, body: dict[str, Any], now: float) -> dict[str, Any]:
        """A session's whole state. Returns the session's handle and every reported question's status."""
        instance = _text(body.get("instance"))
        session_id = _text(body.get("session"))
        if not instance or not session_id:
            return {"ok": False, "error": "no session"}
        key = f"{instance}.{session_id}"
        seq = body.get("seq") if isinstance(body.get("seq"), int) else 0
        session = self.sessions.get(key)
        if session is None:
            session = Session(key=key, handle=self._handle("s"), instance=instance, session_id=session_id)
            self.sessions[key] = session
        elif seq and seq < session.seq:
            # A report that was on its way longer than a newer one: the newer one stands, but the questions it
            # asks about get their answer, as any poll does.
            return {"ok": True, "handle": session.handle, "stale": True, "questions": self._statuses(session, body)}
        self._raised = []
        session.seq = seq
        session.last_seen = now
        session.sub = body.get("sub") is True
        session.ended = False
        session.name = _text(body.get("name"), 64) or session.name or session_id[:8]
        session.instance_name = _text(body.get("instance_name"), 32)
        session.model = _text(body.get("model"), 32)
        session.cwd = _text(body.get("cwd"), 256)
        state = _text(body.get("state"))
        session.state = state if state in STATE_ORDER else "idle"
        session.detail = _text(body.get("detail"), 200)
        self._track_activity(session, now)
        context = body.get("context")
        session.context = context if isinstance(context, dict) else None
        limits = body.get("limits")
        if isinstance(limits, list):
            self._take_limits(instance, limits, body.get("limits_age"), now)
        if session.state == "permission" and session.detail and session.announced_hint != session.detail:
            session.announced_hint = session.detail
            self._event("hint", handle=session.handle, session=session.name, detail=session.detail, sub=session.sub)
        if session.state != "permission":
            session.announced_hint = ""
        self._take_tasks(session, body.get("tasks"), now)
        session.ended_agents = _ended_of(body.get("ended"), now)
        session.roadmap = _roadmap_of(body.get("roadmap"))
        session.board = _board_of(body.get("leitstand"))
        self._sync_questions(session, body, now)
        self._moved(now)
        # The listeners hear of every report: the sensors also read the clock, and a state that is the same is not written.
        self._tell()
        reply = {"ok": True, "handle": session.handle, "questions": self._statuses(session, body)}
        # What this report raised, for the sound to say whether it announces it (api.py).
        return {**reply, "raised": self._raised} if self._raised and not session.sub else reply

    @staticmethod
    def _take_tasks(session: Session, reported: Any, now: float) -> None:
        """The session's background tasks from its report. Each comes with its age in seconds (the PC's clock is not
        this one); a task already known keeps its start, so the time does not wander with every report. Its progress
        (`done` of `total`, and a short `note`) and an agent's tool calls so far (`calls`) are taken from every report
        anew. Only the first TASK_READ_LIMIT entries are read."""
        known = {t["id"]: t for t in session.tasks or []}
        tasks: list[dict[str, Any]] = []
        seen: set[str] = set()
        for raw in reported[:TASK_READ_LIMIT] if isinstance(reported, list) else []:
            if not isinstance(raw, dict):
                continue
            task_id = _text(raw.get("id"), 64)
            if not task_id or task_id in seen:
                continue
            seen.add(task_id)
            age = _age(raw.get("age"))
            kind = _text(raw.get("kind"))
            before = known.get(task_id)
            done, total = _progress(raw)
            calls = _count(raw.get("calls"), CALLS_LIMIT)
            percent = _count(raw.get("percent"), 100)
            tasks.append(
                {
                    "id": task_id,
                    "kind": kind if kind in TASK_KINDS else "shell",
                    "name": _text(raw.get("name"), NAME_LIMIT),
                    "title": _text(raw.get("title"), TITLE_LIMIT) or task_id,
                    "started": before["started"] if before else now - age,
                    "done": done,
                    "total": total,
                    "note": _text(raw.get("note"), NOTE_LIMIT),
                    "calls": calls if calls is not None and calls >= 0 else None,
                    # A percent of its own, else what its steps make; 99 at most while it runs, as the PC shows it.
                    "percent": _percent(percent, done, total),
                }
            )
        session.tasks = tasks[-TASK_LIMIT:]

    @staticmethod
    def _reported_questions(body: dict[str, Any]) -> list[dict[str, Any]]:
        """The report's questions this registry looks at: the first QUESTION_LIMIT with an id, each id once, from the
        first QUESTION_READ_LIMIT entries."""
        reported = body.get("questions")
        items: dict[str, dict[str, Any]] = {}
        for item in reported[:QUESTION_READ_LIMIT] if isinstance(reported, list) else []:
            if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"] not in items:
                items[item["id"]] = item
                if len(items) == QUESTION_LIMIT:
                    break
        return list(items.values())

    def _sync_questions(self, session: Session, body: dict[str, Any], now: float) -> None:
        seen: set[str] = set()
        for item in self._reported_questions(body):
            tool_use_id = item["id"]
            nonce = _text(item.get("nonce"))
            key = f"{session.key}|{tool_use_id}"
            seen.add(key)
            question = self.questions.get(key)
            if question is not None and question.nonce == nonce:
                continue  # known, in whatever state it is: the reply says
            if question is not None:
                # Another registration of the same call (the mod reloaded): the old one is over.
                self._cancel(question)
            parts = _parts_of(item.get("parts"))
            if not parts:
                continue
            question = Question(
                key=key,
                handle=self._handle("q"),
                session_key=session.key,
                tool_use_id=tool_use_id,
                nonce=nonce,
                parts=parts,
                rev=self.rev + 1,
                created=now,
            )
            self.questions[key] = question
            question.announced = True
            self._event("question", handle=question.handle, session=session.name, text=parts[0]["text"], sub=session.sub)
        # A question of this session the bridge no longer lists is over: answered on the PC, aborted, or the mod
        # reloaded. Only this session's.
        for question in list(self.questions.values()):
            if question.session_key == session.key and question.key not in seen and question.status == "open":
                self._cancel(question)
        self._forget_unlisted(session, seen)

    def _forget_unlisted(self, session: Session, listed: set[str]) -> None:
        """Of the session's settled questions its bridge no longer lists, the newest QUESTION_LIMIT stay (a late claim
        still finds them); older ones go before the prune would take them."""
        unlisted = sorted(
            (q for q in self.questions.values() if q.session_key == session.key and q.key not in listed and q.status != "open"),
            key=lambda q: q.created,
            reverse=True,
        )
        for question in unlisted[QUESTION_LIMIT:]:
            del self.questions[question.key]

    def _statuses(self, session: Session, body: dict[str, Any]) -> dict[str, Any]:
        statuses: dict[str, Any] = {}
        for item in self._reported_questions(body):
            question = self.questions.get(f"{session.key}|{item['id']}")
            statuses[item["id"]] = question.status_reply() if question else {"status": "unknown"}
        return statuses

    def _cancel(self, question: Question) -> None:
        if question.status == "open":
            question.status = "cancelled"

    def claim(self, body: dict[str, Any]) -> dict[str, Any]:
        """The PC answered (or dismissed) a question. Accepted unless a display's answer was first."""
        key = f"{_text(body.get('instance'))}.{_text(body.get('session'))}|{_text(body.get('id'))}"
        question = self.questions.get(key)
        outcome = "cancelled" if body.get("outcome") == "cancelled" else "answered"
        if question is None or question.nonce != _text(body.get("nonce")):
            return {"accepted": True, "status": "unknown"}
        if question.status == "open":
            question.status = outcome
            question.by = "pc"
            self._changed()
            return {"accepted": True, "status": question.status, "by": "pc"}
        if question.status == "answered" and question.by == "display":
            return {"accepted": False, "status": "answered", "by": "display", "answer": question.answer}
        return {"accepted": True, "status": question.status, "by": question.by}

    def end(self, body: dict[str, Any], now: float) -> dict[str, Any]:
        key = f"{_text(body.get('instance'))}.{_text(body.get('session'))}"
        session = self.sessions.get(key)
        if session is None:
            return {"ok": True}
        session.ended = True
        session.ended_at = now
        session.state = "idle"
        self._track_activity(session, now)
        session.detail = ""
        for question in self.questions.values():
            if question.session_key == key:
                self._cancel(question)
        self._changed()
        return {"ok": True}

    @staticmethod
    def _track_activity(session: Session, now: float) -> None:
        """Idle to active starts the clock, active to idle stops it; working, asking and waiting in a row are one
        activity."""
        if session.state in ACTIVE_STATES:
            if not session.active_since:
                session.active_since = now
            session.last_active = now
        elif session.active_since:
            session.active_since = 0.0
            session.last_active = now

    # ---- Time ----

    def prune(self, now: float) -> bool:
        """Forgets sessions long gone and their questions; returns whether anything changed, a session that went quiet
        included."""
        for key, session in list(self.sessions.items()):
            gone = (session.ended and now - session.ended_at > KEEP_ENDED) or (
                not session.ended and now - session.last_seen > FORGET_AFTER
            )
            if gone:
                self._last_active = max(self._last_active, session.last_active)
                del self.sessions[key]
                for qkey, question in list(self.questions.items()):
                    if question.session_key == key:
                        del self.questions[qkey]
        # Settled questions of living sessions go after a while too.
        for qkey, question in list(self.questions.items()):
            if question.status != "open" and now - question.created > FORGET_AFTER:
                del self.questions[qkey]
        # Without reports nothing asks for the refresh: only news counts here.
        if self._shown is None or self._visible(now) == self._shown:
            return False
        self._moved(now)
        self._tell()
        return True

    # ---- What the display asks ----

    def _session_of(self, question: Question) -> Session | None:
        return self.sessions.get(question.session_key)

    def _ordered(self, now: float) -> list[Session]:
        return sorted(
            self.sessions.values(),
            key=lambda s: (STATE_ORDER.get(s.shown_state(now), 9), s.name.lower(), s.handle),
        )

    def open_questions(self, session: Session) -> list[Question]:
        return sorted(
            (q for q in self.questions.values() if q.session_key == session.key and q.status == "open"),
            key=lambda q: q.created,
        )

    @staticmethod
    def _own_row(session: Session, merged: dict[str, dict[str, str]], live: list[Session]) -> str:
        """The id of the session's own row in its computer's boards, "" when it is not sure. A board never lists its own
        session, so: the id its children name as their parent, else its engine id, else (a live session only) the one
        row of its folder that its own board lacks and every live board read no earlier than its own lists. A board
        read earlier may list a session archived since. A row found so stays while it fits: when its own board is the
        newest, nothing proves it anew."""
        board = session.board
        if board and board["self"] and (board["known"] or board["self"] in merged):
            return board["self"]
        for row_id in (session.session_id, f"local_{session.session_id}"):
            if row_id in merged:
                return row_id
        # An empty board read no list (a terminal session): it would take any row of its folder for its own.
        if session not in live or not board or not board["rows"] or not session.cwd:
            return ""

        def fits(row_id: str) -> bool:
            row = merged.get(row_id)
            return row is not None and row_id not in board["rows"] and row["cwd"] == session.cwd

        newer = [s.board["rows"] for s in live if s is not session and s.board["fetched"] >= board["fetched"]]
        found = [i for i in merged if fits(i) and newer and all(i in rows for rows in newer)]
        if len(found) == 1:
            session.board_row = found[0]
        elif not fits(session.board_row):
            session.board_row = ""
        return session.board_row

    def leitstand(self, now: float) -> dict[str, dict[str, str]]:
        """Per session key, what the owl-leitstand says of it: its finding (`fb`: ok, stuck, done) and its parent
        (`up`: the parent's name on the display, else its title in the app). Only from the boards of live sessions of
        its own computer, the newest board's row standing; a row two sessions claim is nobody's."""
        found: dict[str, dict[str, str]] = {}
        by_instance: dict[str, list[Session]] = {}
        for session in self.sessions.values():
            by_instance.setdefault(session.instance, []).append(session)
        for sessions in by_instance.values():
            live = [s for s in sessions if s.board is not None and s.shown_state(now) not in ("lost", "ended")]
            merged: dict[str, dict[str, str]] = {}
            for session in sorted(live, key=lambda s: s.board["fetched"]):
                merged.update(session.board["rows"])
            if not merged:
                continue
            own = {s.key: self._own_row(s, merged, live) for s in sessions}
            claims = Counter(row_id for row_id in own.values() if row_id)
            own = {key: row_id if claims[row_id] == 1 else "" for key, row_id in own.items()}
            name_of = {row_id: s.name for s in sessions if (row_id := own[s.key])}
            for session in sessions:
                row = merged.get(own[session.key])
                board = session.board if session in live else None
                known = board["parent"] if board and board["known"] and own[session.key] else ""
                if row is None and not known:
                    continue
                parent = known or row["parent"]
                up = name_of.get(parent) or (merged[parent]["title"] if parent in merged else "")
                found[session.key] = {"fb": row["befund"] if row else "", "up": _text(up, NAME_LIMIT)}
        return found

    def overview(self, now: float) -> dict[str, Any]:
        """Every session for the display's list, and the limits; the display pages through it. With an owl-leitstand,
        a session whose row is found also carries `fb` and `up` where they say something."""
        sessions = []
        leitstand = self.leitstand(now)
        for session in self._ordered(now):
            open_questions = self.open_questions(session)
            sessions.append(
                {
                    "h": session.handle,
                    "name": _text(session.name, NAME_LIMIT),
                    "pc": _text(session.instance_name, NAME_LIMIT),
                    "state": STATE_CODES.get(session.shown_state(now), "idle"),
                    "ctx": self._context_percent(session),
                    "asks": len(open_questions),
                    "q": open_questions[0].handle if open_questions else "",
                    "detail": _text(session.detail, 96),
                    **{k: v for k, v in leitstand.get(session.key, {}).items() if v},
                }
            )
        return {"sessions": sessions, "limits": self.limits_summary(now)}

    def question(self, handle: str) -> dict[str, Any]:
        for question in self.questions.values():
            if question.handle == handle:
                session = self._session_of(question)
                return {
                    "h": question.handle,
                    "rev": question.rev,
                    "status": question.status,
                    "session": session.handle if session else "",
                    "name": _text(session.name, NAME_LIMIT) if session else "",
                    "parts": question.parts,
                }
        return {"h": handle, "status": "unknown", "parts": []}

    def hint(self, handle: str, now: float) -> dict[str, Any]:
        for session in self.sessions.values():
            if session.handle == handle:
                return {
                    "h": handle,
                    "name": _text(session.name, NAME_LIMIT),
                    "state": STATE_CODES.get(session.shown_state(now), "idle"),
                    "detail": session.detail,
                }
        return {"h": handle, "state": "unknown", "detail": ""}

    def answer(self, handle: str, rev: Any, answers: Any, display: str = "") -> dict[str, Any]:
        """A display's answer. Exactly one answer takes effect, whoever and however many try."""
        question = next((q for q in self.questions.values() if q.handle == handle), None)
        if question is None:
            return {"accepted": False, "reason": "unknown"}
        if question.status != "open":
            return {"accepted": False, "reason": question.status, "by": question.by}
        if rev is not None and rev != question.rev:
            return {"accepted": False, "reason": "stale"}
        session = self._session_of(question)
        if session is None or session.ended:
            return {"accepted": False, "reason": "ended"}
        cleaned = self._check_answer(question, answers)
        if cleaned is None:
            return {"accepted": False, "reason": "bad_answer"}
        question.status = "answered"
        question.by = "display"
        question.answer = cleaned
        question.answered_by_display = _text(display, 32)
        self._changed()
        return {"accepted": True}

    @staticmethod
    def _check_answer(question: Question, answers: Any) -> dict[str, list[str]] | None:
        if not isinstance(answers, dict):
            return None
        cleaned: dict[str, list[str]] = {}
        for part in question.parts:
            chosen = answers.get(part["id"])
            if isinstance(chosen, str):
                chosen = [chosen]
            if not isinstance(chosen, list) or not chosen:
                return None
            if not part["multi"] and len(chosen) != 1:
                return None
            ids = {o["id"] for o in part["options"]}
            if any(not isinstance(c, str) or c not in ids for c in chosen):
                return None
            cleaned[part["id"]] = list(dict.fromkeys(chosen))
        return cleaned

    # ---- What the sensors show ----

    @staticmethod
    def _context_percent(session: Session) -> int:
        context = session.context or {}
        percent = context.get("percent")
        if isinstance(percent, (int, float)):
            return max(0, min(100, round(percent)))
        return -1

    def _take_limits(self, instance: str, limits: list, age: Any, now: float) -> None:
        """A session's reading of the account's limits. Every session repeats its own reading on every heartbeat,
        an idle one for hours: the reading measured last stands (`limits_age`: seconds since the session measured
        it), and a session without a reading (an empty list) takes nothing away. Only the first LIMIT_READ_LIMIT entries
        are read and LIMIT_KINDS kinds kept, each kind once, with only the keys the summary uses."""
        clean = _clean_limits(limits)
        if not clean:
            return
        measured = now - age if isinstance(age, (int, float)) and not isinstance(age, bool) and age >= 0 else now
        known = self.limits.get(instance)
        if known is None or measured >= known[0]:
            self.limits[instance] = (measured, clean)

    def limits_summary(self, now: float) -> dict[str, Any]:
        """The account's limits from the instance that reported last: never summed over sessions."""
        if not self.limits:
            return {}
        when, limits = max(self.limits.values(), key=lambda item: item[0])
        summary: dict[str, Any] = {"at": when, "kinds": {}}
        for limit in limits:
            kind = limit["kind"]
            percent = limit.get("percent")
            summary["kinds"][kind] = {
                "percent": round(percent) if isinstance(percent, (int, float)) else None,
                "resets_at": limit.get("resets_at") if isinstance(limit.get("resets_at"), str) else None,
            }
        return summary

    def background(self, now: float) -> list[dict[str, Any]]:
        """Every background task of the sessions that report, newest first: a lost or ended session's tasks are not
        known to run."""
        rows = []
        for session in self.sessions.values():
            if session.shown_state(now) in ("lost", "ended"):
                continue
            for task in session.tasks or []:
                rows.append({**task, "session": session.name, "session_handle": session.handle})
        rows.sort(key=lambda t: (-t["started"], t["session_handle"], t["id"]))
        return rows

    def finished(self, now: float) -> list[dict[str, Any]]:
        """The agents that ended lately, of the sessions that report, newest first: ENDED_LIMIT in all, none older than
        ENDED_KEEP."""
        rows = [
            {**agent, "session": session.name}
            for session in self.sessions.values()
            if session.shown_state(now) not in ("lost", "ended")
            for agent in session.ended_agents or []
            if now - agent["ended"] < ENDED_KEEP
        ]
        return sorted(rows, key=lambda a: -a["ended"])[:ENDED_LIMIT]

    def roadmaps(self, now: float) -> list[dict[str, Any]]:
        """The roadmaps of the projects whose sessions report, each project once: those at work first, the one at work
        the longest leading, then the one that rested last. Two sessions of one project (a worktree beside it) may read
        files that differ: the one further along stands, so the row does not jump between them."""
        best: dict[tuple[str, str], dict[str, Any]] = {}
        order: dict[tuple[str, str], tuple[int, float]] = {}
        for session in self.sessions.values():
            if session.roadmap is None or session.shown_state(now) in ("lost", "ended"):
                continue
            name = session.roadmap["title"] or _text(session.name, NAME_LIMIT)
            key = (session.instance, name.casefold())
            row = {**session.roadmap, "name": name}
            if key not in best or (row["done"], row["total"]) > (best[key]["done"], best[key]["total"]):
                best[key] = row
            place = (0, session.active_since) if session.active_since else (1, -session.last_active)
            order[key] = min(order.get(key, place), place)
        return [best[key] for key in sorted(best, key=lambda key: (order[key], key))][:ROADMAP_LIMIT]

    def live_sessions(self, now: float) -> list[Session]:
        return [s for s in self.sessions.values() if s.shown_state(now) not in ("ended",)]

    def snapshot(self, now: float) -> dict[str, Any]:
        """The sessions sensor's attributes: parallel lists, texts and numbers only, bounded for the screen. The times
        (`active_since`, `last_active`) are on the registry's clock, `now`'s; 0 for none."""
        ordered = [s for s in self._ordered(now) if not s.ended][:LIST_LIMIT]
        handles, names, states, ctx, asks, first = [], [], [], [], [], []
        open_total = 0
        for session in ordered:
            open_questions = self.open_questions(session)
            open_total += len(open_questions)
            handles.append(session.handle)
            names.append(_text(session.name, NAME_LIMIT))
            states.append(STATE_CODES.get(session.shown_state(now), "idle"))
            ctx.append(self._context_percent(session))
            asks.append(len(open_questions))
            first.append(open_questions[0].handle if open_questions else "")
        open_total = sum(1 for q in self.questions.values() if q.status == "open" and q.session_key in self.sessions)
        # A lost session is not active, whatever it said last: its start does not count, its last word does.
        active = [s for s in self.sessions.values() if s.shown_state(now) in ACTIVE_STATES and s.active_since]
        # An active session counts with its start, not its newest report: a time that moves with every report would send
        # the activity tile again each time, and the screen shows it only at rest.
        at_work = {s.key for s in active}
        last_active = max(
            [self._last_active, *(s.active_since if s.key in at_work else s.last_active for s in self.sessions.values())]
        )
        return {
            "rev": self.rev,
            "event_rev": self.event_rev,
            "event": self.event,
            "open": open_total,
            "h": handles,
            "names": names,
            "states": states,
            "ctx": ctx,
            "asks": asks,
            "q": first,
            "count": len(self.live_sessions(now)),
            "active": len(active),
            "active_since": min((s.active_since for s in active), default=0.0),
            "last_active": last_active,
        }
