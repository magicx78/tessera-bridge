"""The registry's rules with several sessions, several displays and the race between the PC and a display.

    python3 -m pytest tests/test_registry.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "tessera_claude"))

import pytest  # noqa: E402

from registry import FORGET_AFTER, LIMIT_KINDS, LIST_LIMIT, LOST_AFTER, NOTE_LIMIT, QUESTION_LIMIT, Registry  # noqa: E402


def question(tool_use_id: str, nonce: str = "n1", multi: bool = False, parts: int = 1, labels=("Ja", "Nein")):
    return {
        "id": tool_use_id,
        "nonce": nonce,
        "parts": [
            {
                "id": f"p{i}",
                "header": "Weiter",
                "text": "Weiter machen?" if i == 0 else f"Teil {i}?",
                "multi": multi,
                "options": [{"id": f"o{k}", "label": label, "description": ""} for k, label in enumerate(labels)],
            }
            for i in range(parts)
        ],
    }


def report(instance: str, session: str, seq: int, name: str = "", state: str = "idle", questions=(), **more):
    return {
        "instance": instance,
        "session": session,
        "seq": seq,
        "name": name or session,
        "state": state,
        "questions": list(questions),
        **more,
    }


def test_three_sessions_are_listed_apart_and_updated_without_any_focus():
    r = Registry()
    r.report(report("pc1", "a", 1, "Garden", "working", context={"percent": 11}), now=0)
    r.report(report("pc1", "b", 1, "Shop", "idle", context={"percent": 42}), now=0)
    r.report(report("pc2", "a", 1, "Garden", "idle", context={"percent": 7}), now=0)  # same session id, other PC
    snap = r.snapshot(now=1)
    assert snap["count"] == 3
    assert sorted(snap["names"]) == ["Garden", "Garden", "Shop"]
    assert sorted(snap["ctx"]) == [7, 11, 42]
    # A background session's report changes only its own row.
    r.report(report("pc1", "b", 2, "Shop", "working", context={"percent": 43}), now=2)
    snap = r.snapshot(now=3)
    by_name = dict(zip(snap["h"], snap["ctx"]))
    assert sorted(by_name.values()) == [7, 11, 43]
    assert snap["states"].count("work") == 2


def test_two_questions_with_the_same_title_and_options_stay_apart():
    r = Registry()
    ra = r.report(report("pc1", "a", 1, "Garden", "asking", [question("toolu_1")]), now=0)
    rb = r.report(report("pc1", "b", 1, "Garden", "asking", [question("toolu_1")]), now=0)
    qa = ra["questions"]["toolu_1"]["handle"]
    qb = rb["questions"]["toolu_1"]["handle"]
    assert qa != qb
    assert r.snapshot(0)["open"] == 2
    # Answering B's on the display answers B's alone; A's stays open.
    assert r.answer(qb, r.question(qb)["rev"], {"p0": ["o1"]}) == {"accepted": True}
    assert r.report(report("pc1", "a", 2, "Garden", "asking", [question("toolu_1")]), now=1)["questions"]["toolu_1"]["status"] == "open"
    reply = r.report(report("pc1", "b", 2, "Garden", "asking", [question("toolu_1")]), now=1)["questions"]["toolu_1"]
    assert reply["status"] == "answered" and reply["by"] == "display" and reply["answer"] == {"p0": ["o1"]}


def test_answering_b_on_the_display_while_a_is_selected_on_the_pc():
    r = Registry()
    r.report(report("pc1", "a", 1, "A", "working"), now=0)
    rb = r.report(report("pc1", "b", 1, "B", "asking", [question("toolu_b")]), now=0)
    qb = rb["questions"]["toolu_b"]["handle"]
    assert r.answer(qb, None, {"p0": ["o0"]})["accepted"] is True
    # A's state is untouched, B's bridge learns the answer with its next poll.
    assert r.sessions["pc1.a"].state == "working"
    assert r.report(report("pc1", "b", 2, "B", "asking", [question("toolu_b")]), now=1)["questions"]["toolu_b"]["by"] == "display"


def test_exactly_one_answer_takes_effect_pc_display_and_two_displays():
    r = Registry()
    rb = r.report(report("pc1", "a", 1, "A", "asking", [question("toolu_1")]), now=0)
    q = rb["questions"]["toolu_1"]["handle"]
    # Display one answers first; display two and the PC come after.
    assert r.answer(q, None, {"p0": ["o0"]}, "kitchen") == {"accepted": True}
    second = r.answer(q, None, {"p0": ["o1"]}, "hall")
    assert second["accepted"] is False and second["reason"] == "answered"
    pc = r.claim({"instance": "pc1", "session": "a", "id": "toolu_1", "nonce": "n1", "by": "pc", "outcome": "answered"})
    assert pc["accepted"] is False and pc["by"] == "display" and pc["answer"] == {"p0": ["o0"]}
    # The other way round: the PC first, then the display is refused.
    r2 = Registry()
    rb = r2.report(report("pc1", "a", 1, "A", "asking", [question("toolu_2")]), now=0)
    q2 = rb["questions"]["toolu_2"]["handle"]
    assert r2.claim({"instance": "pc1", "session": "a", "id": "toolu_2", "nonce": "n1", "by": "pc", "outcome": "answered"})["accepted"] is True
    assert r2.answer(q2, None, {"p0": ["o0"]})["reason"] == "answered"
    # A double tap: the same display twice.
    assert r2.answer(q2, None, {"p0": ["o0"]})["accepted"] is False


def test_turn_complete_in_a_leaves_b_untouched():
    r = Registry()
    ra = r.report(report("pc1", "a", 1, "A", "asking", [question("toolu_a")]), now=0)
    rb = r.report(report("pc1", "b", 1, "B", "asking", [question("toolu_b")]), now=0)
    qa, qb = ra["questions"]["toolu_a"]["handle"], rb["questions"]["toolu_b"]["handle"]
    # A's turn ends: its bridge reports without the question.
    r.report(report("pc1", "a", 2, "A", "idle"), now=1)
    assert r.question(qa)["status"] == "cancelled"
    assert r.question(qb)["status"] == "open"
    assert r.snapshot(1)["open"] == 1
    # A late answer to A's question lands nowhere.
    assert r.answer(qa, None, {"p0": ["o0"]})["accepted"] is False


def test_duplicate_late_and_resent_messages():
    r = Registry()
    r.report(report("pc1", "a", 5, "A", "asking", [question("toolu_1")]), now=0)
    # A report from before (seq 3) arrives late: it changes nothing, and is answered as a poll.
    late = r.report(report("pc1", "a", 3, "A", "working"), now=1)
    assert late.get("stale") is True
    assert r.sessions["pc1.a"].state == "asking"
    assert r.snapshot(1)["open"] == 1
    # The same report twice (a retry): one question, not two.
    r.report(report("pc1", "a", 6, "A", "asking", [question("toolu_1")]), now=2)
    r.report(report("pc1", "a", 6, "A", "asking", [question("toolu_1")]), now=2)
    assert len([q for q in r.questions.values() if q.status == "open"]) == 1
    # A reconnect with another nonce for the same call: a new question under a new handle, the old one over.
    old = r.question(r.report(report("pc1", "a", 6, "A", "asking", [question("toolu_1")]), now=2)["questions"]["toolu_1"]["handle"])
    reply = r.report(report("pc1", "a", 7, "A", "asking", [question("toolu_1", nonce="n2")]), now=3)
    assert reply["questions"]["toolu_1"]["nonce"] == "n2"
    assert reply["questions"]["toolu_1"]["handle"] != old["h"]
    assert [q.status for q in r.questions.values()] == ["open"]
    # The display's answer names the old handle: refused.
    assert r.answer(old["h"], None, {"p0": ["o0"]})["accepted"] is False


def test_session_end_loss_and_restart_with_open_questions():
    r = Registry()
    rb = r.report(report("pc1", "a", 1, "A", "asking", [question("toolu_1")]), now=0)
    q = rb["questions"]["toolu_1"]["handle"]
    # The bridge goes quiet: the session shows as lost, the question stays until the session is forgotten.
    snap = r.snapshot(now=LOST_AFTER + 1)
    assert snap["states"] == ["lost"]
    assert r.answer(q, None, {"p0": ["o0"]})["accepted"] is True  # still answerable: the bridge may come back
    r.prune(now=FORGET_AFTER + 1)
    assert r.sessions == {}
    # A restart of Home Assistant: a fresh registry; the bridge's next report registers the question anew, under a
    # new handle, and the old answer (old handle) fits nothing.
    fresh = Registry()
    reply = fresh.report(report("pc1", "a", 9, "A", "asking", [question("toolu_1")]), now=0)
    assert reply["questions"]["toolu_1"]["status"] == "open"
    assert fresh.answer(q, None, {"p0": ["o0"]})["reason"] == "unknown"
    # The session ends: its questions are cancelled, the session shows as ended, then goes.
    fresh.end({"instance": "pc1", "session": "a"}, now=1)
    assert fresh.question(reply["questions"]["toolu_1"]["handle"])["status"] == "cancelled"
    assert fresh.snapshot(2)["count"] == 0
    fresh.prune(now=100)
    assert fresh.sessions == {}


def test_context_per_session_and_account_limits_without_double_counting():
    r = Registry()
    limits = [{"kind": "five_hour", "percent": 44, "resets_at": "2026-01-01T01:09:00Z"}, {"kind": "seven_day_opus", "percent": 10}]
    r.report(report("pc1", "a", 1, "A", "idle", context={"percent": 20}, limits=limits), now=0)
    r.report(report("pc1", "b", 1, "B", "idle", context={"percent": 70}, limits=limits), now=1)
    snap = r.snapshot(2)
    assert sorted(snap["ctx"]) == [20, 70]
    summary = r.limits_summary(2)
    assert summary["kinds"]["five_hour"]["percent"] == 44  # not 88
    assert summary["kinds"]["seven_day_opus"]["percent"] == 10
    # A session without a context says unknown (-1), never 0.
    r.report(report("pc1", "c", 1, "C", "idle"), now=3)
    assert -1 in r.snapshot(3)["ctx"]


def test_the_freshest_limits_reading_stands_and_an_empty_one_takes_nothing_away():
    r = Registry()
    fresh = [{"kind": "five_hour", "percent": 10}, {"kind": "seven_day", "percent": 33}]
    stale = [{"kind": "five_hour", "percent": 4}, {"kind": "seven_day", "percent": 31}]
    r.report(report("pc1", "a", 1, "A", "working", limits=fresh, limits_age=2), now=100)
    # An idle session's heartbeat repeats a reading it took an hour ago: it does not replace the fresh one.
    r.report(report("pc1", "b", 1, "B", "idle", limits=stale, limits_age=3600), now=101)
    assert r.limits_summary(102)["kinds"]["five_hour"]["percent"] == 10
    # A session with no reading yet reports an empty list: the known reading stays.
    r.report(report("pc1", "c", 1, "C", "idle", limits=[]), now=103)
    assert r.limits_summary(104)["kinds"]["seven_day"]["percent"] == 33
    # A newer measurement replaces it; a report without an age (an older mod) counts as measured now.
    r.report(report("pc1", "b", 2, "B", "working", limits=stale), now=105)
    assert r.limits_summary(106)["kinds"]["five_hour"]["percent"] == 4


def test_long_texts_several_options_and_paging_limits():
    r = Registry()
    long_text = "x" * 500
    q = question("toolu_1", labels=("Eins", "Zwei", "Drei", "Vier"), parts=4)
    q["parts"][0]["text"] = long_text
    reply = r.report(report("pc1", "a", 1, "A" * 100, "asking", [q]), now=0)
    detail = r.question(reply["questions"]["toolu_1"]["handle"])
    assert len(detail["parts"]) == 4 and len(detail["parts"][0]["options"]) == 4
    assert detail["parts"][0]["text"] == long_text  # whole here; the plugin cuts it into lines of 48 bytes
    assert len(detail["name"]) <= 24
    # More sessions than the lists carry: the lists stop, the count does not.
    for i in range(LIST_LIMIT + 3):
        r.report(report("pc1", f"s{i}", 1, f"S{i}", "idle"), now=0)
    snap = r.snapshot(0)
    assert len(snap["h"]) == LIST_LIMIT
    assert snap["count"] == LIST_LIMIT + 4
    # Asking sessions come first in the list.
    assert snap["states"][0] == "ask"


def test_multi_select_and_several_parts_are_checked():
    r = Registry()
    q = question("toolu_1", multi=True, parts=2, labels=("A", "B", "C"))
    q["parts"][1]["multi"] = False
    reply = r.report(report("pc1", "a", 1, "A", "asking", [q]), now=0)
    h = reply["questions"]["toolu_1"]["handle"]
    assert r.answer(h, None, {"p0": ["o0"]})["reason"] == "bad_answer"  # part 1 missing
    assert r.answer(h, None, {"p0": ["o0", "o2"], "p1": ["o0", "o1"]})["reason"] == "bad_answer"  # p1 takes one
    assert r.answer(h, None, {"p0": ["o0", "o2"], "p1": ["o9"]})["reason"] == "bad_answer"  # no such option
    assert r.answer(h, None, {"p0": ["o0", "o2", "o0"], "p1": "o1"}) == {"accepted": True}
    assert r.questions[f"pc1.a|toolu_1"].answer == {"p0": ["o0", "o2"], "p1": ["o1"]}


def test_no_sessions_unknown_usage_and_events():
    r = Registry()
    snap = r.snapshot(0)
    assert snap["count"] == 0 and snap["open"] == 0 and snap["h"] == []
    assert r.limits_summary(0) == {}
    assert r.overview(0) == {"sessions": [], "limits": {}}
    # A new question and a new hint each raise one event, once.
    r.report(report("pc1", "a", 1, "A", "asking", [question("toolu_1")]), now=0)
    r.report(report("pc1", "a", 2, "A", "asking", [question("toolu_1")]), now=1)
    events = r.take_events()
    assert [e["kind"] for e in events] == ["question"]
    r.report(report("pc1", "b", 1, "B", "permission", detail="Bash: rm -rf build"), now=2)
    r.report(report("pc1", "b", 2, "B", "permission", detail="Bash: rm -rf build"), now=3)
    assert [e["kind"] for e in r.take_events()] == ["hint"]
    assert r.event.startswith("hint:")
    hint = r.hint(r.sessions["pc1.b"].handle, 3)
    assert hint["detail"] == "Bash: rm -rf build" and hint["state"] == "perm"


def test_a_stale_rev_is_refused():
    r = Registry()
    reply = r.report(report("pc1", "a", 1, "A", "asking", [question("toolu_1")]), now=0)
    h = reply["questions"]["toolu_1"]["handle"]
    rev = r.question(h)["rev"]
    assert r.answer(h, rev - 1, {"p0": ["o0"]})["reason"] == "stale"
    assert r.answer(h, rev, {"p0": ["o0"]})["accepted"] is True



def test_active_since_is_the_oldest_unbroken_activity_and_last_active_stays_after_it():
    r = Registry()
    snap = r.snapshot(0)
    assert snap["active"] == 0 and snap["active_since"] == 0 and snap["last_active"] == 0
    r.report(report("pc1", "a", 1, "A", "idle"), now=10)
    assert r.snapshot(10)["active_since"] == 0
    # A starts working at 20, B at 30: the activity runs since A's start.
    r.report(report("pc1", "a", 2, "A", "working"), now=20)
    r.report(report("pc1", "b", 1, "B", "working"), now=30)
    # Working, then asking, then waiting for approval is one unbroken activity: the start stays.
    r.report(report("pc1", "a", 3, "A", "asking", [question("toolu_1")]), now=40)
    # The first open question of each row, for a tap that opens it.
    snap = r.snapshot(40)
    assert snap["q"][snap["names"].index("A")] == r.open_questions(r.sessions["pc1.a"])[0].handle
    assert snap["q"][snap["names"].index("B")] == ""
    r.report(report("pc1", "a", 4, "A", "permission"), now=50)
    snap = r.snapshot(50)
    assert snap["active"] == 2 and snap["active_since"] == 20
    # While they work, `last_active` is the newest start (B's), not the newest report: it does not move on its own.
    assert snap["last_active"] == 30
    # A goes idle at 60: B's start stands.
    r.report(report("pc1", "a", 5, "A", "idle"), now=60)
    snap = r.snapshot(60)
    assert snap["active"] == 1 and snap["active_since"] == 30 and snap["last_active"] == 60
    # B goes idle at 70: nothing is active, the last activity was at 70.
    r.report(report("pc1", "b", 2, "B", "idle"), now=70)
    snap = r.snapshot(80)
    assert snap["active"] == 0 and snap["active_since"] == 0 and snap["last_active"] == 70
    # A works again: a new start, not the old one.
    r.report(report("pc1", "a", 6, "A", "working"), now=90)
    assert r.snapshot(90)["active_since"] == 90


def tile_attributes() -> dict[str, list[str]]:
    """What each tile of the plugin reads of its sensor, from the manifest. Without a YAML library: CI has none."""
    text = (Path(__file__).resolve().parents[1] / "tessera-plugin" / "claude_sessions" / "tessera-plugin.yaml").read_text(encoding="utf-8")
    tiles = text.split("\ntiles:\n", 1)[1].split("\ncards:\n", 1)[0]
    found = {}
    for part in re.split(r"\n  - id: ", "\n" + tiles)[1:]:
        listed = re.search(r"\n    attributes: \[([^\]]*)\]", part)
        found[part.split("\n", 1)[0].strip()] = [word.strip() for word in listed.group(1).split(",")]
    return found


@pytest.mark.parametrize("tile", ["overview", "activity"])
@pytest.mark.parametrize("state", ["idle", "working", "asking", "permission"])
def test_a_report_that_says_nothing_new_changes_nothing_a_tile_reads(tile, state):
    """Tessera sends a tile again when an attribute it lists changed, each time as an action call Home Assistant's
    recorder keeps. Every session reports at least every 15 s, so a counter in the list meant about 50 000 a day."""
    listed = tile_attributes()[tile]
    r = Registry()
    questions = [question("toolu_1")] if state == "asking" else []
    r.report(report("pc1", "a", 1, "A", state, questions), now=10)
    before = r.snapshot(10)
    r.report(report("pc1", "a", 2, "A", state, questions), now=25)
    after = r.snapshot(25)
    # The cards and the popup ask again when the counter moves (plugin.yaml): with nothing new it stands.
    assert after["rev"] == before["rev"]
    assert {k: after[k] for k in listed if k in after} == {k: before[k] for k in listed if k in before}


def full_report(seq: int, **more):
    """A working session with everything a report can carry."""
    return report(
        "pc1", "a", seq, "A", "working", [question("toolu_1")],
        **{
            "detail": "npm test",
            "context": {"percent": 11},
            "limits": [{"kind": "five_hour", "percent": 44, "resets_at": "2099-01-01T00:00:00Z"}],
            "tasks": [{"id": "t1", "kind": "agent", "title": "Build", "age": seq * 15, "done": 1, "total": 5, "note": "first", "calls": 3}],
            "ended": [{"id": "e1", "title": "Look", "state": "done", "ago": seq * 15, "took": 9}],
            "roadmap": {"title": "A", "done": 1, "total": 4, "running": ["one"], "next": ["two"]},
            **more,
        },
    )


def test_the_counter_stands_while_every_report_says_the_same():
    """Home Assistant writes a row for every state that differs, also when only an unrecorded attribute did: 23 idle
    sessions made more than one a second with a counter that moved with each report."""
    r = Registry()
    r.report(full_report(1), now=15)
    rev = r.rev
    for seq in range(2, 5):
        r.report(full_report(seq), now=seq * 15)
        r.prune(now=seq * 15 + 5)
    assert r.rev == rev


@pytest.mark.parametrize(
    "news",
    [
        {"state": "permission"},
        {"detail": "npm run build"},
        {"name": "B"},
        {"instance_name": "Laptop"},
        {"context": {"percent": 12}},
        {"limits": [{"kind": "five_hour", "percent": 45, "resets_at": "2099-01-01T00:00:00Z"}]},
        {"questions": []},
        {"tasks": [{"id": "t1", "kind": "agent", "title": "Build", "age": 30, "done": 1, "total": 5, "note": "second", "calls": 3}]},
        {"tasks": [{"id": "t1", "kind": "agent", "title": "Build", "age": 30, "done": 1, "total": 5, "note": "first", "calls": 4}]},
        {"ended": []},
        {"roadmap": {"title": "A", "done": 2, "total": 4, "running": ["two"], "next": []}},
    ],
    ids=lambda news: next(iter(news)),
)
def test_the_counter_moves_with_everything_a_card_can_show(news):
    r = Registry()
    r.report(full_report(1), now=15)
    rev = r.rev
    r.report({**full_report(2), **news}, now=30)
    assert r.rev == rev + 1


def test_the_counter_moves_when_a_session_goes_quiet_or_a_question_is_answered():
    r = Registry()
    reply = r.report(full_report(1), now=15)
    handle = reply["questions"]["toolu_1"]["handle"]
    rev = r.rev
    assert r.question(handle)["rev"] == rev
    assert r.answer(handle, rev, {"p0": ["o0"]}) == {"accepted": True}
    assert r.rev > rev
    rev = r.rev
    # No report says so: the prune finds the session lost, once.
    assert r.prune(now=15 + LOST_AFTER + 1) is True
    assert r.rev == rev + 1
    assert r.prune(now=15 + LOST_AFTER + 11) is False
    assert r.rev == rev + 1


def test_the_counter_moves_once_a_minute_all_the_same():
    """A card whose question to Home Assistant got lost asks again with the counter; it must not wait for news."""
    r = Registry()
    r.report(full_report(1), now=15)
    rev = r.rev
    for seq in range(2, 22):  # five minutes
        r.report(full_report(seq), now=seq * 15)
    assert rev + 4 <= r.rev <= rev + 5


def test_a_lost_or_ended_session_is_not_active_and_the_last_activity_outlives_it():
    r = Registry()
    r.report(report("pc1", "a", 1, "A", "working"), now=5)
    # The bridge goes quiet: the session is lost, not active; its last word counts as its last activity.
    snap = r.snapshot(LOST_AFTER + 6)
    assert snap["active"] == 0 and snap["active_since"] == 0 and snap["last_active"] == 5
    r.report(report("pc1", "b", 1, "B", "working"), now=100)
    r.end({"instance": "pc1", "session": "b"}, now=110)
    snap = r.snapshot(111)
    assert snap["active"] == 0 and snap["last_active"] == 110
    # Both sessions are forgotten: the time of the last activity stays.
    r.prune(now=FORGET_AFTER + 200)
    assert r.sessions == {}
    assert r.snapshot(FORGET_AFTER + 200)["last_active"] == 110


def test_lines_stay_under_the_screens_48_bytes():
    from registry import wrap_lines

    lines = wrap_lines("Sollen die Änderungen an der Küchenbeleuchtung jetzt übernommen werden, oder lieber später?")
    assert all(len(line.encode("utf-8")) <= 46 for line in lines)
    assert " ".join(lines) == "Sollen die Änderungen an der Küchenbeleuchtung jetzt übernommen werden, oder lieber später?"
    long = wrap_lines("wort " * 200)
    assert len(long) == 6 and long[-1].endswith("…")
    assert wrap_lines("x" * 100)[0] and all(len(l.encode()) <= 46 for l in wrap_lines("x" * 100))
    assert wrap_lines("") == []


def test_background_tasks_keep_their_start_and_go_with_their_session():
    r = Registry()
    r.report(report("pc1", "a", 1, "A", "working", tasks=[{"id": "b1", "kind": "shell", "title": "Build the firmware", "age": 30}]), now=100)
    r.report(report("pc1", "b", 1, "B", "idle", tasks=[{"id": "a1", "kind": "agent", "title": "x" * 200, "age": 0}, {"id": "", "kind": "shell"}]), now=110)
    rows = r.background(110)
    # Newest first; an unknown kind is a shell, a long title is cut, a task without an id is dropped.
    assert [(t["id"], t["session"], t["started"]) for t in rows] == [("a1", "B", 110), ("b1", "A", 70)]
    assert len(rows[0]["title"]) == 48 and rows[1]["kind"] == "shell"
    # A later report with a rounded age does not move the start.
    r.report(report("pc1", "a", 2, "A", "working", tasks=[{"id": "b1", "kind": "shell", "title": "Build the firmware", "age": 46}]), now=115)
    assert [t["started"] for t in r.background(115) if t["id"] == "b1"] == [70]
    # The task ends: it goes. A lost session's tasks are not shown, an ended one's neither.
    r.report(report("pc1", "a", 3, "A", "idle", tasks=[]), now=120)
    assert [t["id"] for t in r.background(120)] == ["a1"]
    assert r.background(110 + LOST_AFTER + 1) == []
    r.report(report("pc1", "b", 2, "B", "idle", tasks=[{"id": "a1", "kind": "agent", "title": "t", "age": 0}]), now=200)
    r.end({"instance": "pc1", "session": "b"}, now=201)
    assert r.background(202) == []


def test_background_progress_lands_in_the_rows_and_follows_every_report():
    r = Registry()
    task = {"id": "a1", "kind": "agent", "title": "Write the tests", "age": 30, "done": 1, "total": 5, "note": "Reading the plan"}
    r.report(report("pc1", "a", 1, "A", "working", tasks=[task]), now=100)
    row = r.background(100)[0]
    assert (row["done"], row["total"], row["note"], row["started"]) == (1, 5, "Reading the plan", 70)
    # A later report moves the progress and the note, never the start (the age it carries is rounded).
    r.report(report("pc1", "a", 2, "A", "working", tasks=[{**task, "age": 41, "done": 3, "note": "Writing"}]), now=111)
    row = r.background(111)[0]
    assert (row["done"], row["total"], row["note"], row["started"]) == (3, 5, "Writing", 70)
    # A report without progress takes it back: the task is no longer known to be at a step.
    r.report(report("pc1", "a", 3, "A", "working", tasks=[{"id": "a1", "kind": "agent", "title": "Write the tests"}]), now=112)
    row = r.background(112)[0]
    assert (row["done"], row["total"], row["note"], row["started"]) == (None, None, "", 70)


@pytest.mark.parametrize(
    "done, total",
    [
        (6, 5),  # more done than the total
        (-1, 5),
        (2, 0),  # a total below 1
        (True, 5),  # a bool is not a count
        (2, True),
        (2.0, 5),  # nor is a float
        (2, 5.0),
        ("2", 5),
        (None, 5),
        (2, None),
    ],
)
def test_background_progress_that_is_not_sound_is_unknown(done, total):
    r = Registry()
    r.report(report("pc1", "a", 1, "A", "working", tasks=[{"id": "a1", "kind": "agent", "title": "t", "done": done, "total": total}]), now=100)
    row = r.background(100)[0]
    assert row["done"] is None and row["total"] is None


def test_background_progress_edges_and_missing_fields_are_known_or_unknown():
    r = Registry()
    tasks = [
        {"id": "start", "title": "t", "done": 0, "total": 1},
        {"id": "end", "title": "t", "done": 4, "total": 4},
        {"id": "plain", "title": "t"},
    ]
    r.report(report("pc1", "a", 1, "A", "working", tasks=tasks), now=100)
    by_id = {t["id"]: t for t in r.background(100)}
    assert (by_id["start"]["done"], by_id["start"]["total"]) == (0, 1)
    assert (by_id["end"]["done"], by_id["end"]["total"]) == (4, 4)
    assert (by_id["plain"]["done"], by_id["plain"]["total"], by_id["plain"]["note"]) == (None, None, "")


@pytest.mark.parametrize("calls, kept", [(0, 0), (17, 17), (-1, None), (True, None), (3.0, None), ("3", None), (None, None)])
def test_background_tool_calls_are_a_count_or_unknown(calls, kept):
    """An agent that reports no step still shows that it works: the mod counts its tool calls."""
    r = Registry()
    r.report(report("pc1", "a", 1, "A", "working", tasks=[{"id": "a1", "kind": "agent", "title": "t", "calls": calls}]), now=100)
    assert r.background(100)[0]["calls"] == kept
    r.report(report("pc1", "a", 2, "A", "working", tasks=[{"id": "a1", "kind": "agent", "title": "t"}]), now=101)
    assert r.background(101)[0]["calls"] is None


def test_background_note_is_cut_and_only_text():
    r = Registry()
    tasks = [{"id": "long", "title": "t", "note": "n" * 200}, {"id": "odd", "title": "t", "note": 7}]
    r.report(report("pc1", "a", 1, "A", "working", tasks=tasks), now=100)
    by_id = {t["id"]: t for t in r.background(100)}
    assert NOTE_LIMIT == 40 and len(by_id["long"]["note"]) == NOTE_LIMIT and by_id["long"]["note"].endswith("…")
    assert by_id["odd"]["note"] == ""



@pytest.mark.parametrize("age, started", [(1e11, 100 - 86400), (10**400, 100 - 86400), (float("inf"), 100), (float("nan"), 100), (-5, 100), (90, 10)])
def test_background_age_is_finite_and_at_most_a_day(age, started):
    """An age past a day (or none a clock can hold) would make a start no datetime can show."""
    r = Registry()
    r.report(report("pc1", "a", 1, "A", "working", tasks=[{"id": "a1", "title": "t", "age": age}]), now=100)
    assert r.background(100)[0]["started"] == started


@pytest.mark.parametrize(
    "done, total, kept",
    [(10**30, 10**30, (10000, 10000)), (5, 10**30, (5, 10000)), (10**30, 5, (None, None)), (10000, 10000, (10000, 10000))],
)
def test_background_progress_is_bounded(done, total, kept):
    r = Registry()
    r.report(report("pc1", "a", 1, "A", "working", tasks=[{"id": "a1", "title": "t", "done": done, "total": total}]), now=100)
    row = r.background(100)[0]
    assert (row["done"], row["total"]) == kept


def test_background_tool_calls_are_bounded():
    r = Registry()
    r.report(report("pc1", "a", 1, "A", "working", tasks=[{"id": "a1", "title": "t", "calls": 10**30}]), now=100)
    assert r.background(100)[0]["calls"] == 1_000_000


def test_a_long_task_list_is_read_only_so_far():
    """A report with thousands of tasks costs no more than its first 32; duplicates count once."""
    r = Registry()
    tasks = [{"id": "dup", "title": "first"}, {"id": "dup", "title": "second"}] + [{"id": f"t{i}", "title": "t"} for i in range(5000)]
    r.report(report("pc1", "a", 1, "A", "working", tasks=tasks), now=100)
    ids = {t["id"] for t in r.background(100)}
    # The first 32 entries are read: dup (twice) and t0..t29; the newest 16 of them stay.
    assert ids == {f"t{i}" for i in range(14, 30)}


def test_a_long_question_list_registers_at_most_eight():
    """A report with thousands of questions registers QUESTION_LIMIT of them and answers for as many."""
    r = Registry()
    many = [question(f"toolu_{i}") for i in range(5000)]
    reply = r.report(report("pc1", "a", 1, "A", "asking", many), now=0)
    assert len(r.questions) == QUESTION_LIMIT
    assert len(reply["questions"]) == QUESTION_LIMIT
    assert r.snapshot(0)["open"] == QUESTION_LIMIT


def test_settled_questions_a_session_no_longer_reports_are_kept_only_so_many():
    """A bridge that asks new questions on every report does not grow the registry without end (until the prune)."""
    r = Registry()
    for seq in range(1, 41):
        batch = [question(f"toolu_{seq}_{i}") for i in range(QUESTION_LIMIT)]
        r.report(report("pc1", "a", seq, "A", "asking", batch), now=seq)
    assert len(r.questions) <= 2 * QUESTION_LIMIT
    # The questions of the last report are all open and known.
    assert r.snapshot(41)["open"] == QUESTION_LIMIT


def test_limits_are_read_only_so_far_and_carry_only_known_keys():
    r = Registry()
    junk = "x" * 100_000
    limits = [{"kind": f"kind_{i}", "percent": i, "resets_at": "2099-01-01T00:00:00Z", "junk": junk} for i in range(5000)]
    r.report(report("pc1", "a", 1, "A", "idle", limits=limits), now=0)
    stored = r.limits["pc1"][1]
    assert len(stored) == LIMIT_KINDS
    assert all(set(limit) <= {"kind", "percent", "resets_at"} for limit in stored)
    assert len(r.limits_summary(1)["kinds"]) == LIMIT_KINDS


@pytest.mark.parametrize("percent", [float("inf"), float("nan"), 10**400, True, "44"])
def test_a_limit_percent_that_is_no_finite_number_is_unknown(percent):
    r = Registry()
    r.report(report("pc1", "a", 1, "A", "idle", limits=[{"kind": "five_hour", "percent": percent}]), now=0)
    assert r.limits_summary(1)["kinds"]["five_hour"]["percent"] is None


def test_a_limit_kind_and_reset_are_cut_and_duplicate_kinds_count_once():
    r = Registry()
    limits = [{"kind": "k" * 500, "percent": 1, "resets_at": "r" * 500}, {"kind": "five_hour", "percent": 2}, {"kind": "five_hour", "percent": 3}]
    r.report(report("pc1", "a", 1, "A", "idle", limits=limits), now=0)
    kinds = r.limits_summary(1)["kinds"]
    assert len(kinds) == 2 and kinds["five_hour"]["percent"] == 2
    long_kind = next(k for k in kinds if k != "five_hour")
    assert len(long_kind) <= 32 and len(kinds[long_kind]["resets_at"]) <= 40


def test_a_lone_surrogate_in_a_text_is_dropped():
    """JSON may carry an unpaired \\ud800; encoding it as UTF-8 raised (HTTP 500). A real pair stays whole."""
    r = Registry()
    q = question("toolu_1")
    q["parts"][0]["text"] = "Weiter\ud800 machen? \U0001f600"
    q["parts"][0]["options"][0]["label"] = "J\udfffa"
    reply = r.report(report("pc1", "a", 1, "Gar\ud83dden", "asking", [q]), now=0)
    assert reply["ok"] is True
    part = r.question(reply["questions"]["toolu_1"]["handle"])["parts"][0]
    assert part["text"] == "Weiter machen? \U0001f600" and part["lines"] == ["Weiter machen? \U0001f600"]
    assert part["options"][0]["label"] == "Ja"
    assert r.snapshot(0)["names"] == ["Garden"]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__]))


# ---- What the owl-leitstand mod knows (the bridge's option `leitstand`) ----


def board(*rows, own="", fetched=1000):
    """A `leitstand` block as the mod reports it: rows of (id, title, cwd, parent, befund), read at `fetched` (ms)."""
    return {
        "self": own,
        "fetched": fetched,
        "rows": [{"id": i, "title": t, "cwd": c, "parent": p, "befund": b} for i, t, c, p, b in rows],
    }


def by_handle(r: Registry, now: float = 1):
    return {s["name"]: s for s in r.overview(now)["sessions"]}


def test_without_a_leitstand_the_overview_is_as_before():
    r = Registry()
    r.report(report("pc1", "a", 1, "Garden", cwd="/p/garden"), now=0)
    session = r.overview(1)["sessions"][0]
    assert "fb" not in session and "up" not in session


def test_each_session_finds_its_own_row_in_the_boards_of_the_others():
    # Every board lists the Desktop app's sessions but its own: the row the others list and it lacks, in its folder,
    # is its own. Parent and finding come from that row.
    r = Registry()
    rows = {
        "local_m": ("local_m", "Router plan", "/p/router", "", ""),
        "local_c": ("local_c", "Router tests", "/p/router-tests", "local_m", "haengt"),
        "local_d": ("local_d", "Router docs", "/p/router-docs", "local_m", "archivierbar"),
    }
    def others(me):
        return board(*(row for key, row in rows.items() if key != me))
    r.report(report("pc1", "m", 1, "router", cwd="/p/router", leitstand=others("local_m")), now=0)
    r.report(report("pc1", "c", 1, "router-tests", cwd="/p/router-tests", leitstand=others("local_c")), now=0)
    r.report(report("pc1", "d", 1, "router-docs", cwd="/p/router-docs", leitstand=others("local_d")), now=0)
    sessions = by_handle(r)
    assert sessions["router-tests"]["fb"] == "stuck"
    # The parent by the name the card shows it under.
    assert sessions["router-tests"]["up"] == "router"
    assert sessions["router-docs"]["fb"] == "done"
    assert sessions["router-docs"]["up"] == "router"
    assert "fb" not in sessions["router"] and "up" not in sessions["router"]


def test_a_session_that_started_others_names_itself_through_them():
    # The parent's own board names its children, whose parent is it: that is its row, whatever the folder says.
    r = Registry()
    r.report(
        report("pc1", "m", 1, "router", cwd="/p/elsewhere",
               leitstand=board(("local_c", "Router tests", "/p/x", "local_m", ""), own="local_m")),
        now=0,
    )
    r.report(
        report("pc1", "c", 1, "tests", cwd="/p/x",
               leitstand=board(("local_m", "Router plan", "/p/router", "local_top", "geprueft"),
                               ("local_top", "Grand plan", "/p/top", "", ""))),
        now=0,
    )
    sessions = by_handle(r)
    assert sessions["router"]["fb"] == "ok"
    # A parent that reports no bridge of its own goes by its title in the app.
    assert sessions["router"]["up"] == "Grand plan"
    assert sessions["tests"]["up"] == "router"


def test_two_rows_in_one_folder_are_no_match():
    r = Registry()
    r.report(report("pc1", "a", 1, "garden", cwd="/p/garden", leitstand=board(("local_x", "X", "/p/other", "", ""))), now=0)
    r.report(
        report("pc1", "b", 1, "other", cwd="/p/other",
               leitstand=board(("local_1", "One", "/p/garden", "", "haengt"), ("local_2", "Two", "/p/garden", "", "haengt"))),
        now=0,
    )
    assert "fb" not in by_handle(r)["garden"]


def test_an_empty_board_matches_nothing():
    # A terminal session's leitstand reads no list: its empty board must not make it a Desktop session of its folder.
    r = Registry()
    r.report(report("pc1", "t", 1, "garden", cwd="/p/garden", leitstand=board()), now=0)
    r.report(report("pc1", "b", 1, "shop", cwd="/p/shop", leitstand=board(("local_g", "Garden", "/p/garden", "", "haengt"))), now=0)
    assert "fb" not in by_handle(r)["garden"]


def test_boards_of_another_computer_are_not_mixed_in():
    r = Registry()
    r.report(report("pc1", "a", 1, "garden", cwd="/p/garden", leitstand=board(("local_s", "Shop", "/p/shop", "", ""))), now=0)
    r.report(report("pc2", "b", 1, "shop", cwd="/p/shop", leitstand=board(("local_g", "Garden", "/p/garden", "", "haengt"))), now=0)
    sessions = by_handle(r)
    assert "fb" not in sessions["garden"] and "fb" not in sessions["shop"]


def test_a_board_is_bounded_and_unknown_findings_are_none():
    r = Registry()
    many = [(f"local_{i}", "T" * 200, f"/p/{i}", "", "nonsense") for i in range(100)]
    r.report(report("pc1", "a", 1, "a", cwd="/p/a", leitstand=board(*many)), now=0)
    kept = r.sessions["pc1.a"].board
    assert len(kept["rows"]) == 40
    assert all(row["befund"] == "" for row in kept["rows"].values())
    r.report(report("pc1", "a", 2, "a", cwd="/p/a", leitstand="garbage"), now=1)
    assert r.sessions["pc1.a"].board is None


def test_a_board_older_than_the_session_s_own_proves_nothing():
    # B read its list before O was archived and before S started. S lacks O because O is gone, not because O is S.
    r = Registry()
    r.report(report("pc1", "b", 1, "b", cwd="/p/b", leitstand=board(("local_o", "Old", "/p/x", "", "archivierbar"), fetched=1000)), now=0)
    r.report(report("pc1", "s", 1, "s", cwd="/p/x", leitstand=board(("local_b", "B", "/p/b", "", ""), fetched=5000)), now=10)
    assert "fb" not in by_handle(r, 11)["s"]


def test_a_row_found_once_stays_while_the_session_s_own_board_is_the_newest():
    # Boards refresh every minute at different moments: when the session's own is the newest, its row found before
    # stands, so the card does not flicker.
    r = Registry()
    r.report(report("pc1", "a", 1, "a", cwd="/p/a", leitstand=board(("local_b", "B", "/p/b", "", ""), fetched=1000)), now=0)
    r.report(report("pc1", "b", 1, "b", cwd="/p/b", leitstand=board(("local_a", "A", "/p/a", "", "haengt"), fetched=2000)), now=0)
    assert by_handle(r)["a"]["fb"] == "stuck"
    r.report(report("pc1", "a", 2, "a", cwd="/p/a", leitstand=board(("local_b", "B", "/p/b", "", ""), fetched=3000)), now=5)
    assert by_handle(r, 6)["a"]["fb"] == "stuck"
    # Its own board lists the row after all: it was never its own.
    r.report(report("pc1", "a", 3, "a", cwd="/p/a",
                    leitstand=board(("local_b", "B", "/p/b", "", ""), ("local_a", "A", "/p/a", "", ""), fetched=4000)), now=7)
    assert "fb" not in by_handle(r, 8)["a"]


def test_the_board_of_a_lost_session_is_not_read():
    r = Registry()
    r.report(report("pc1", "gone", 1, "gone", cwd="/p/g", leitstand=board(("local_x", "X", "/p/a", "", "haengt"), fetched=9000)), now=0)
    r.report(report("pc1", "a", 1, "a", cwd="/p/a", leitstand=board(("local_g", "G", "/p/g", "", ""), fetched=1000)), now=100)
    sessions = by_handle(r, 101)
    assert sessions["gone"]["state"] == "lost"
    assert "fb" not in sessions["a"] and "fb" not in sessions["gone"]


def test_a_lost_session_s_stale_board_does_not_take_a_live_session_s_row():
    # The reviewer's case: B went lost with a board that lacks N's row; N must keep its own.
    r = Registry()
    r.report(report("pc1", "b", 1, "b", cwd="/p/x", leitstand=board(("local_a", "A", "/p/a", "", ""), fetched=1000)), now=0)
    r.report(report("pc1", "a", 1, "a", cwd="/p/a", leitstand=board(("local_n", "N", "/p/x", "", "haengt"), fetched=400_000)), now=400)
    r.report(report("pc1", "n", 1, "n", cwd="/p/x", leitstand=board(("local_a", "A", "/p/a", "", ""), fetched=400_000)), now=400)
    sessions = by_handle(r, 401)
    assert sessions["n"]["fb"] == "stuck"
    assert "fb" not in sessions["b"]


def test_a_row_two_sessions_claim_is_nobody_s():
    r = Registry()
    shared = board(("local_w", "W", "/p/w", "", ""), own="local_z")
    r.report(report("pc1", "x", 1, "x", cwd="/p/x", leitstand=shared), now=0)
    r.report(report("pc1", "y", 1, "y", cwd="/p/y", leitstand=shared), now=0)
    r.report(report("pc1", "w", 1, "w", cwd="/p/w", leitstand=board(("local_z", "Z", "/p/z", "", "haengt"))), now=0)
    sessions = by_handle(r)
    assert "fb" not in sessions["x"] and "fb" not in sessions["y"]


def test_a_long_folder_matches_its_row():
    long = "/p/" + "d" * 400
    r = Registry()
    r.report(report("pc1", "a", 1, "a", cwd=long, leitstand=board(("local_b", "B", "/p/b", "", ""))), now=0)
    r.report(report("pc1", "b", 1, "b", cwd="/p/b", leitstand=board(("local_a", "A", long, "", "haengt"))), now=0)
    assert by_handle(r)["a"]["fb"] == "stuck"


# ---- Who rings, and the leitstand's own word on a session and its agents ----


def own_board(own: str, parent: str = "", *rows):
    return {**board(*rows, own=own), "known": True, "parent": parent}


def test_the_app_s_own_word_on_a_session_is_taken_without_guessing():
    r = Registry()
    # Two sessions in one folder: the guess gives up, the app's word does not.
    r.report(report("pc1", "m", 1, "Plan", cwd="/p", leitstand=own_board("local_m", "", ("local_c", "Tests", "/p", "local_m", "haengt"))), now=0)
    r.report(report("pc1", "c", 1, "Tests", cwd="/p", sub=True, leitstand=own_board("local_c", "local_m", ("local_m", "Plan", "/p", "", ""))), now=0)
    rows = {s["name"]: s for s in r.overview(1)["sessions"]}
    assert rows["Tests"]["up"] == "Plan" and rows["Tests"]["fb"] == "stuck"
    assert "up" not in rows["Plan"]


def test_a_sub_session_knows_its_parent_even_when_no_board_lists_it():
    r = Registry()
    r.report(report("pc1", "c", 1, "Tests", cwd="/p", sub=True, leitstand=own_board("local_c", "local_m", ("local_m", "Plan", "/q", "", ""))), now=0)
    assert r.overview(1)["sessions"][0]["up"] == "Plan"


def test_a_sub_session_raises_its_events_marked_and_no_sound():
    r = Registry()
    main = r.report(report("pc1", "a", 1, "A", "asking", [question("t1")]), now=0)
    assert main["raised"] == ["question"]
    again = r.report(report("pc1", "a", 2, "A", "asking", [question("t1")]), now=1)
    assert "raised" not in again
    sub = r.report(report("pc1", "b", 1, "B", "asking", [question("t1")], sub=True), now=2)
    assert "raised" not in sub
    hint = r.report(report("pc1", "b", 2, "B", "permission", detail="Bash: ls", sub=True), now=3)
    assert "raised" not in hint
    assert [(e["kind"], e["sub"]) for e in r.take_events()] == [("question", False), ("question", True), ("hint", True)]
    # Shown all the same.
    assert r.event.startswith("hint:")


def test_an_agent_carries_its_name_and_percent_and_ended_ones_stay_a_while():
    r = Registry()
    tasks = [
        {"id": "a1", "kind": "agent", "name": "Prüfer", "title": "Tests", "age": 5, "percent": 40},
        {"id": "a2", "kind": "agent", "title": "x", "age": 4, "done": 4, "total": 4},
        {"id": "a3", "kind": "agent", "title": "y", "age": 3},
    ]
    ended = [
        {"id": "e1", "name": "Sucher", "title": "Fehler", "state": "failed", "ago": 60, "took": 120},
        {"id": "e2", "title": "z", "state": "nonsense", "ago": 1},
        {"id": "e3", "title": "z", "state": "over", "ago": 1790},
    ]
    r.report(report("pc1", "a", 1, "A", "working", tasks=tasks, ended=ended), now=5000)
    rows = {t["id"]: t for t in r.background(5000)}
    assert (rows["a1"]["name"], rows["a1"]["percent"]) == ("Prüfer", 40)
    # A task that runs is never full, and one that reports nothing has no percent.
    assert rows["a2"]["percent"] == 99 and rows["a3"]["percent"] is None
    assert [(a["id"], a["state"], a["took"]) for a in r.finished(5000)] == [("e1", "failed", 120), ("e3", "over", None)]
    assert [a["id"] for a in r.finished(5020)] == ["e1"]
    r.report(report("pc1", "a", 2, "A", "idle", ended="garbage"), now=5201)
    assert r.finished(5201) == []


def roadmap(title="Leitstand", done=2, total=5, running=("Fahrplan",), following=("Clawd", "Bilder")):
    return {"title": title, "done": done, "total": total, "running": list(running), "next": list(following)}


def test_a_roadmap_names_the_stages_at_work_first():
    r = Registry()
    r.report(report("pc1", "a", 1, "owl-leitstand", roadmap=roadmap()), now=0)
    assert r.roadmaps(now=1) == [
        {"title": "Leitstand", "name": "Leitstand", "done": 2, "total": 5, "running": 1, "stages": ["Fahrplan", "Clawd", "Bilder"]}
    ]
    # Without a title the session's name stands; a report without a roadmap takes it away.
    r.report(report("pc1", "a", 2, "owl-leitstand", roadmap=roadmap(title="")), now=2)
    assert r.roadmaps(now=2)[0]["name"] == "owl-leitstand"
    r.report(report("pc1", "a", 3, "owl-leitstand"), now=3)
    assert r.roadmaps(now=3) == []


def test_one_project_in_two_sessions_is_one_row_and_a_lost_session_has_none():
    r = Registry()
    r.report(report("pc1", "a", 1, roadmap=roadmap(done=2)), now=0)
    r.report(report("pc1", "b", 1, roadmap=roadmap(done=3)), now=0)
    r.report(report("pc2", "c", 1, roadmap=roadmap(done=1)), now=0)
    assert [row["done"] for row in r.roadmaps(now=1)] == [3, 1]
    r.report(report("pc1", "a", 2, roadmap=roadmap(done=2)), now=2)
    assert [row["done"] for row in r.roadmaps(now=2)] == [3, 1]
    assert r.roadmaps(now=2 + LOST_AFTER + 1) == []


def test_the_project_at_work_leads():
    r = Registry()
    r.report(report("pc1", "a", 1, roadmap=roadmap("Alt")), now=0)
    r.report(report("pc1", "b", 1, state="working", roadmap=roadmap("Neu")), now=5)
    assert [row["name"] for row in r.roadmaps(now=6)] == ["Neu", "Alt"]


@pytest.mark.parametrize(
    "raw", [None, "x", [], {}, {"done": 3, "total": 2}, {"done": 0, "total": 0}, {"done": True, "total": 2}]
)
def test_a_roadmap_without_a_sound_count_is_none(raw):
    r = Registry()
    r.report(report("pc1", "a", 1, roadmap=raw), now=0)
    assert r.roadmaps(now=1) == []


def test_roadmaps_are_bounded():
    r = Registry()
    many = roadmap(running=["x" * 99] * 9, following=[1, "", "y" * 99] + ["z"] * 9)
    for i in range(9):
        r.report(report("pc1", f"s{i}", 1, roadmap={**many, "title": f"P{i}" + "p" * 99}), now=0)
    rows = r.roadmaps(now=1)
    assert len(rows) == 6
    assert rows[0]["running"] == 2 and len(rows[0]["stages"]) <= 5
    assert max(len(s) for s in rows[0]["stages"]) == 36 and len(rows[0]["name"]) == 24
