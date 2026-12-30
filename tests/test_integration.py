"""The integration inside Home Assistant: the HTTP API the mod talks to, the sensors, the services the display calls.

    /path/to/venv/bin/python -m pytest tests/test_integration.py   (needs pytest-homeassistant-custom-component)
"""
from __future__ import annotations

import asyncio
import json
import logging

import pytest
import voluptuous as vol
from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER
from homeassistant.core import Context
from homeassistant.exceptions import Unauthorized
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_mock_service,
)

from custom_components.tessera_claude.const import DOMAIN

pytestmark = pytest.mark.asyncio


def question(tool_use_id: str, nonce: str = "n1"):
    return {
        "id": tool_use_id,
        "nonce": nonce,
        "parts": [
            {
                "id": "p0",
                "header": "Weiter",
                "text": "Weiter machen?",
                "multi": False,
                "options": [{"id": "o0", "label": "Ja", "description": ""}, {"id": "o1", "label": "Nein", "description": ""}],
            }
        ],
    }


def post_report(client, **more):
    body = {"instance": "pc1", "session": "a", "seq": 1, "name": "Garden", "state": "working", "questions": []}
    return client.post("/api/tessera_claude/v1/report", json={**body, **more})


async def setup_entry(hass, options=None, version=2):
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options or {}, version=version)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_reports_become_sensors_and_the_display_answers(hass, hass_client):
    await setup_entry(hass)
    client = await hass_client()

    # Two sessions report, one with a question.
    r = await client.post("/api/tessera_claude/v1/report", json={"instance": "pc1", "session": "a", "seq": 1, "name": "Garden", "state": "asking", "questions": [question("toolu_1")], "context": {"percent": 11}, "limits": [{"kind": "five_hour", "percent": 44, "resets_at": "2099-01-01T00:00:00Z"}]})
    assert r.status == 200
    handle = (await r.json())["questions"]["toolu_1"]["handle"]
    r = await client.post("/api/tessera_claude/v1/report", json={"instance": "pc1", "session": "b", "seq": 1, "name": "Shop", "state": "working", "questions": [], "context": {"percent": 42}})
    assert r.status == 200
    await hass.async_block_till_done()

    state = hass.states.get("sensor.claude_sessions")
    assert state is not None and state.state == "2"
    assert sorted(state.attributes["names"]) == ["Garden", "Shop"]
    assert state.attributes["open"] == 1
    assert state.attributes["event"].startswith("question:")
    assert state.attributes["l5h"] == 44
    assert hass.states.get("sensor.claude_questions").state == "1"
    assert hass.states.get("sensor.claude_limit_5h").state == "44"
    assert hass.states.get("sensor.claude_limit_week").state == "unknown"

    # The display reads the question and answers it; the bridge's next report learns of it.
    detail = await hass.services.async_call(DOMAIN, "get_question", {"question": handle}, blocking=True, return_response=True)
    assert detail["parts"][0]["options"][1]["id"] == "o1"
    reply = await hass.services.async_call(DOMAIN, "answer", {"question": handle, "rev": detail["rev"], "answers": {"p0": ["o1"]}, "display": "kitchen"}, blocking=True, return_response=True)
    assert reply == {"accepted": True}
    again = await hass.services.async_call(DOMAIN, "answer", {"question": handle, "answers": {"p0": ["o0"]}}, blocking=True, return_response=True)
    assert again["accepted"] is False
    r = await client.post("/api/tessera_claude/v1/report", json={"instance": "pc1", "session": "a", "seq": 2, "name": "Garden", "state": "asking", "questions": [question("toolu_1")]})
    status = (await r.json())["questions"]["toolu_1"]
    assert status["status"] == "answered" and status["by"] == "display" and status["answer"] == {"p0": ["o1"]}
    # The PC comes after: refused, the display's answer handed back.
    r = await client.post("/api/tessera_claude/v1/claim", json={"instance": "pc1", "session": "a", "id": "toolu_1", "nonce": "n1", "by": "pc", "outcome": "answered"})
    claim = await r.json()
    assert claim["accepted"] is False and claim["answer"] == {"p0": ["o1"]}

    # A background task of session b: the background sensor lists it with its start.
    r = await client.post("/api/tessera_claude/v1/report", json={"instance": "pc1", "session": "b", "seq": 2, "name": "Shop", "state": "working", "questions": [], "tasks": [{"id": "bg1", "kind": "shell", "title": "Build the firmware", "age": 60}]})
    assert r.status == 200
    await hass.async_block_till_done()
    background = hass.states.get("sensor.claude_background")
    assert background.state == "1"
    assert background.attributes["bg_titles"] == ["Build the firmware"]
    assert background.attributes["bg_sess"] == ["Shop"] and background.attributes["bg_kinds"] == ["shell"]
    assert len(background.attributes["bg_hm"][0]) == 5 and background.attributes["bg_at"][0] > 0

    overview = await hass.services.async_call(DOMAIN, "get_overview", {}, blocking=True, return_response=True)
    assert len(overview["sessions"]) == 2
    assert overview["limits"]["kinds"]["five_hour"]["percent"] == 44

    # The session ends; its row goes.
    r = await client.post("/api/tessera_claude/v1/end", json={"instance": "pc1", "session": "a", "reason": "prompt_input_exit"})
    assert (await r.json()) == {"ok": True}
    await hass.async_block_till_done()
    assert hass.states.get("sensor.claude_sessions").state == "1"


async def test_the_api_refuses_without_a_token_and_bad_bodies(hass, hass_client_no_auth, hass_client):
    await setup_entry(hass)
    anonymous = await hass_client_no_auth()
    r = await anonymous.post("/api/tessera_claude/v1/report", json={})
    assert r.status == 401
    client = await hass_client()
    r = await client.post("/api/tessera_claude/v1/nothing", json={})
    assert r.status == 404
    r = await client.post("/api/tessera_claude/v1/report", data="not json", headers={"Content-Type": "application/json"})
    assert r.status == 400
    r = await client.post("/api/tessera_claude/v1/report", json={"seq": 1})
    assert (await r.json())["ok"] is False


async def test_unload_cleans_up(hass):
    entry = await setup_entry(hass)
    for service in ("answer", "get_background", "set_notify"):
        assert hass.services.has_service(DOMAIN, service)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert not hass.services.has_service(DOMAIN, "answer")
    for service in ("get_background", "set_notify"):
        assert not hass.services.has_service(DOMAIN, service)


async def test_set_notify_answers_and_the_options_and_the_sensor_follow(hass):
    entry = await setup_entry(hass)
    assert hass.states.get("sensor.claude_sessions").attributes["notify"] == "speech"

    reply = await hass.services.async_call(DOMAIN, "set_notify", {"mode": "tone"}, blocking=True, return_response=True)
    assert reply == {"notify": "tone"}
    await hass.async_block_till_done()
    assert entry.options["notify"] == "tone"
    assert hass.states.get("sensor.claude_sessions").attributes["notify"] == "tone"
    assert entry.runtime_data.announcer.notify == "tone"

    # A mode that is none of the three is refused and changes nothing.
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(DOMAIN, "set_notify", {"mode": "loud"}, blocking=True, return_response=True)
    assert entry.options["notify"] == "tone"


@pytest.mark.parametrize("mode", ["speech", "tone", "none"])
async def test_the_announcer_says_what_the_mode_allows(hass, hass_client, mode):
    calls = async_mock_service(hass, "chime_tts", "say")
    events = async_capture_events(hass, "tessera_claude_question")
    await setup_entry(hass, {"player": "media_player.kitchen", "notify": mode})
    client = await hass_client()

    r = await post_report(client, state="asking", questions=[question("toolu_1")])
    assert r.status == 200
    await hass.async_block_till_done()

    # The bus event fires in every mode: an automation of your own does not depend on the announcement.
    assert len(events) == 1 and events[0].data["text"] == "Weiter machen?"
    if mode == "none":
        assert calls == []
        return
    assert len(calls) == 1
    data = calls[0].data
    assert data["entity_id"] == "media_player.kitchen" and data["chime_path"] == "chirp"
    if mode == "speech":
        assert data["message"] == "Garden: Weiter machen?"
    else:
        assert "message" not in data


async def test_tone_mode_falls_back_to_the_default_chime(hass, hass_client):
    calls = async_mock_service(hass, "chime_tts", "say")
    await setup_entry(hass, {"player": "media_player.kitchen", "notify": "tone", "chime": ""})
    client = await hass_client()
    await post_report(client, state="asking", questions=[question("toolu_1")])
    await hass.async_block_till_done()
    assert len(calls) == 1
    assert calls[0].data["chime_path"] == "chirp" and "message" not in calls[0].data


async def test_a_hint_follows_the_mode(hass, hass_client):
    calls = async_mock_service(hass, "chime_tts", "say")
    hints = async_capture_events(hass, "tessera_claude_hint")
    entry = await setup_entry(hass, {"player": "media_player.kitchen", "notify": "none"})
    client = await hass_client()

    await post_report(client, state="permission", detail="Bash: ls")
    await hass.async_block_till_done()
    assert len(hints) == 1 and calls == []

    # Tone: the hint is a chime without text.
    await hass.services.async_call(DOMAIN, "set_notify", {"mode": "tone"}, blocking=True)
    await hass.async_block_till_done()
    await post_report(client, seq=2, state="permission", detail="Bash: rm")
    await hass.async_block_till_done()
    assert len(hints) == 2 and len(calls) == 1 and "message" not in calls[0].data
    assert entry.options["notify"] == "tone"


async def test_the_spoken_hint_follows_the_language(hass, hass_client):
    calls = async_mock_service(hass, "chime_tts", "say")
    await setup_entry(hass, {"player": "media_player.kitchen", "notify": "speech", "language": "en-GB"})
    client = await hass_client()
    await post_report(client, state="permission", detail="Bash: ls")
    await hass.async_block_till_done()
    assert calls[0].data["message"].endswith("is waiting for an approval on the PC.")


async def test_the_spoken_hint_is_german_by_default(hass, hass_client):
    calls = async_mock_service(hass, "chime_tts", "say")
    await setup_entry(hass, {"player": "media_player.kitchen", "notify": "speech"})
    client = await hass_client()
    await post_report(client, state="permission", detail="Bash: ls")
    await hass.async_block_till_done()
    assert calls[0].data["message"].endswith("wartet auf eine Freigabe am PC.")


async def test_an_entry_not_migrated_yet_still_reads_the_old_speak(hass, hass_client):
    calls = async_mock_service(hass, "chime_tts", "say")
    # Version 2 with the old key: the announcer falls back from `speak` when `notify` is absent.
    await setup_entry(hass, {"player": "media_player.kitchen", "speak": False})
    client = await hass_client()
    await post_report(client, state="asking", questions=[question("toolu_1")])
    await hass.async_block_till_done()
    assert len(calls) == 1 and "message" not in calls[0].data
    assert hass.states.get("sensor.claude_sessions").attributes["notify"] == "tone"


@pytest.mark.parametrize(
    "old, expected",
    [({"speak": False, "hints": True}, "tone"), ({"speak": True}, "speech"), ({}, "speech")],
)
async def test_version_1_entries_migrate_speak_to_notify(hass, old, expected):
    entry = await setup_entry(hass, {"player": "media_player.kitchen", **old}, version=1)
    assert entry.version == 2
    assert entry.options["notify"] == expected
    assert "speak" not in entry.options
    # The other options stay as they were.
    assert entry.options["player"] == "media_player.kitchen"
    assert entry.options.get("hints", True) is True
    assert hass.states.get("sensor.claude_sessions").attributes["notify"] == expected


async def test_the_options_form_offers_notify_and_saves_it(hass):
    entry = await setup_entry(hass, {"notify": "tone"})
    form = await hass.config_entries.options.async_init(entry.entry_id)
    assert form["type"] == "form" and form["step_id"] == "init"
    keys = {str(key): key for key in form["data_schema"].schema}
    assert "notify" in keys and "speak" not in keys
    assert keys["notify"].default() == "tone"

    done = await hass.config_entries.options.async_configure(form["flow_id"], {"notify": "none", "hints": False})
    assert done["type"] == "create_entry"
    await hass.async_block_till_done()
    assert entry.options["notify"] == "none"
    assert hass.states.get("sensor.claude_sessions").attributes["notify"] == "none"


async def test_background_progress_reaches_the_sensor_and_the_service(hass, hass_client):
    await setup_entry(hass)
    client = await hass_client()

    task = {"id": "bg1", "kind": "agent", "title": "Write the tests", "age": 3600, "done": 2, "total": 5, "note": "Writing test_x"}
    await post_report(client, tasks=[task])
    await hass.async_block_till_done()
    attributes = hass.states.get("sensor.claude_background").attributes
    assert attributes["bg_done"] == [2] and attributes["bg_total"] == [5]

    reply = await hass.services.async_call(DOMAIN, "get_background", {}, blocking=True, return_response=True)
    (row,) = reply["tasks"]
    assert row["title"] == "Write the tests" and row["kind"] == "agent" and row["session"] == "Garden"
    assert (row["done"], row["total"], row["note"]) == (2, 5, "Writing test_x")
    # The same row the sensor lists: the start in epoch seconds and as the clock reads it.
    assert row["at"] == attributes["bg_at"][0] and row["hm"] == attributes["bg_hm"][0]
    assert isinstance(row["at"], int) and len(row["hm"]) == 5

    # A task that reports no progress: -1 and 0 (unknown), newest first.
    plain = {"id": "bg2", "kind": "shell", "title": "Build", "age": 0}
    await post_report(client, seq=2, tasks=[task, plain])
    await hass.async_block_till_done()
    attributes = hass.states.get("sensor.claude_background").attributes
    assert attributes["bg_titles"] == ["Build", "Write the tests"]
    assert attributes["bg_done"] == [-1, 2] and attributes["bg_total"] == [0, 5]
    reply = await hass.services.async_call(DOMAIN, "get_background", {}, blocking=True, return_response=True)
    assert [(t["title"], t["done"], t["total"], t["note"]) for t in reply["tasks"]] == [("Build", -1, 0, ""), ("Write the tests", 2, 5, "Writing test_x")]


async def test_background_tool_calls_reach_the_sensor_and_the_service(hass, hass_client):
    """An agent that never reports a step shows its tool calls; a shell (no count) shows -1."""
    await setup_entry(hass)
    client = await hass_client()
    agent = {"id": "a1", "kind": "agent", "title": "Activity tile", "age": 60, "calls": 12}
    shell = {"id": "b1", "kind": "shell", "title": "Build", "age": 0}
    await post_report(client, tasks=[agent, shell])
    await hass.async_block_till_done()
    attributes = hass.states.get("sensor.claude_background").attributes
    assert attributes["bg_titles"] == ["Build", "Activity tile"]
    assert attributes["bg_calls"] == [-1, 12] and attributes["bg_done"] == [-1, -1] and attributes["bg_total"] == [0, 0]
    reply = await hass.services.async_call(DOMAIN, "get_background", {}, blocking=True, return_response=True)
    assert [(t["title"], t["calls"]) for t in reply["tasks"]] == [("Build", -1), ("Activity tile", 12)]


async def test_the_leitstand_reaches_the_overview_and_leaves_the_sensor_alone(hass, hass_client):
    """Two Desktop sessions whose bridges send the owl-leitstand's board: the child's finding and parent come with the
    overview; the sensor's attributes stay what they were (the screen takes 16 per tile)."""
    await setup_entry(hass)
    client = await hass_client()
    parent = {"id": "local_m", "title": "Router plan", "cwd": "/p/router", "parent": "", "befund": ""}
    child = {"id": "local_c", "title": "Router tests", "cwd": "/p/tests", "parent": "local_m", "befund": "haengt"}
    await post_report(client, session="m", name="router", cwd="/p/router", leitstand={"self": "", "rows": [child]})
    await post_report(client, session="c", name="tests", cwd="/p/tests", leitstand={"self": "", "rows": [parent]})
    await hass.async_block_till_done()
    reply = await hass.services.async_call(DOMAIN, "get_overview", {}, blocking=True, return_response=True)
    sessions = {s["name"]: s for s in reply["sessions"]}
    assert (sessions["tests"]["fb"], sessions["tests"]["up"]) == ("stuck", "router")
    assert "fb" not in sessions["router"]
    attributes = hass.states.get("sensor.claude_sessions").attributes
    assert not {"fb", "up", "leitstand"} & set(attributes)


async def test_get_background_is_empty_without_tasks(hass):
    await setup_entry(hass)
    reply = await hass.services.async_call(DOMAIN, "get_background", {}, blocking=True, return_response=True)
    assert reply == {"tasks": []}


# Home Assistant's JSON refuses Infinity (400); a huge finite age gets through.
@pytest.mark.parametrize("age", ["1e11", "1e300"])
async def test_a_task_age_past_any_clock_leaves_the_sensor_and_the_service_working(hass, hass_client, age):
    await setup_entry(hass)
    client = await hass_client()
    task = '{"id": "bg1", "kind": "shell", "title": "Build", "age": ' + age + "}"
    body = '{"instance": "pc1", "session": "a", "seq": 1, "name": "Garden", "state": "working", "questions": [], "tasks": [' + task + "]}"
    response = await client.post("/api/tessera_claude/v1/report", data=body, headers={"Content-Type": "application/json"})
    assert response.status == 200
    await hass.async_block_till_done()
    attributes = hass.states.get("sensor.claude_background").attributes
    assert attributes["bg_titles"] == ["Build"] and attributes["bg_at"][0] > 0
    reply = await hass.services.async_call(DOMAIN, "get_background", {}, blocking=True, return_response=True)
    assert [t["title"] for t in reply["tasks"]] == ["Build"]


async def test_the_lists_that_change_with_every_report_stay_out_of_the_recorder(hass, hass_client):
    await setup_entry(hass)
    client = await hass_client()
    await post_report(client, tasks=[{"id": "a1", "kind": "agent", "title": "t", "age": 0, "calls": 3}])
    await hass.async_block_till_done()
    background = hass.states.get("sensor.claude_background")
    bg = {k for k in background.attributes if k.startswith("bg_")}
    assert bg and bg <= background.state_info["unrecorded_attributes"]
    assert "rev" in hass.states.get("sensor.claude_sessions").state_info["unrecorded_attributes"]


async def test_the_activity_times_stay_out_of_the_recorder_but_reach_the_screen(hass, hass_client):
    """`last_active` moves with every report of a working session: thousands of recorder rows a day otherwise."""
    await setup_entry(hass)
    client = await hass_client()
    await post_report(client, state="working")
    await hass.async_block_till_done()
    sessions = hass.states.get("sensor.claude_sessions")
    moving = {"rev", "event_rev", "active_since", "last_active"}
    assert moving <= sessions.state_info["unrecorded_attributes"]
    # Unrecorded is not hidden: the live state the screen reads still carries them.
    assert moving <= set(sessions.attributes)
    assert sessions.attributes["last_active"] > 0 and sessions.attributes["active_since"] > 0


async def test_a_report_with_nothing_new_writes_no_state(hass, hass_client):
    """Each state that differs is a row in the recorder's database, also when only an unrecorded attribute did."""
    await setup_entry(hass)
    client = await hass_client()
    same = {"state": "working", "context": {"percent": 11}, "questions": [question("toolu_1")]}
    task = {"id": "t1", "kind": "shell", "title": "Build", "age": 0}
    await post_report(client, seq=1, **same, tasks=[task])
    await hass.async_block_till_done()
    changes = []
    hass.bus.async_listen("state_changed", lambda event: changes.append(event.data["entity_id"]))
    for seq in range(2, 7):
        await asyncio.sleep(0.3)  # over a second in all: a value in seconds of the clock would show
        await post_report(client, seq=seq, **same, tasks=[task])
        await hass.async_block_till_done()
    assert [entity for entity in changes if entity.startswith("sensor.claude_")] == []
    # Something new still reaches every sensor.
    await post_report(client, seq=9, **{**same, "context": {"percent": 12}}, tasks=[task])
    await hass.async_block_till_done()
    assert "sensor.claude_sessions" in changes
    assert hass.states.get("sensor.claude_sessions").attributes["ctx"] == [12]


async def test_a_lone_surrogate_in_a_report_is_no_server_error(hass, hass_client):
    """Home Assistant's JSON (orjson) refuses an unpaired \\ud800 today (400); should it ever let one through, the
    registry drops it (tests/test_registry.py) instead of failing with a 500."""
    await setup_entry(hass)
    client = await hass_client()
    q = '{"id": "toolu_1", "nonce": "n1", "parts": [{"id": "p0", "text": "Weiter\\ud800?", "options": [{"id": "o0", "label": "Ja"}]}]}'
    body = '{"instance": "pc1", "session": "a", "seq": 1, "name": "G\\udfffarden", "state": "asking", "questions": [' + q + "]}"
    response = await client.post("/api/tessera_claude/v1/report", data=body, headers={"Content-Type": "application/json"})
    assert response.status in (200, 400)
    if response.status == 200:
        await hass.async_block_till_done()
        assert hass.states.get("sensor.claude_sessions").attributes["names"] == ["Garden"]


# --- allowed users (stage 1) -------------------------------------------------------------------------------------


SERVICE_CALLS = [
    ("get_overview", {}),
    ("get_question", {"question": "q1"}),
    ("get_hint", {"session": "s1"}),
    ("answer", {"question": "q1", "answers": {}}),
    ("get_background", {}),
    ("set_notify", {"mode": "tone"}),
]


async def make_user(hass, name, admin=False):
    return await hass.auth.async_create_user(name, group_ids=[GROUP_ID_ADMIN if admin else GROUP_ID_USER])


async def call_as(hass, service, data, user_id):
    return await hass.services.async_call(
        DOMAIN, service, data, blocking=True, return_response=True, context=Context(user_id=user_id)
    )


@pytest.mark.parametrize(("service", "data"), SERVICE_CALLS)
async def test_a_listed_user_only_may_call_when_the_list_is_set(hass, service, data):
    tessera = await make_user(hass, "Tessera Screen")
    other = await make_user(hass, "Other")
    await setup_entry(hass, {"allowed_users": [tessera.id]})
    with pytest.raises(Unauthorized):
        await call_as(hass, service, data, other.id)
    await call_as(hass, service, data, tessera.id)


async def test_without_a_list_everyone_may_call(hass):
    other = await make_user(hass, "Other")
    await setup_entry(hass)
    assert await call_as(hass, "get_background", {}, other.id) == {"tasks": []}


async def test_reads_without_a_user_stay_allowed(hass):
    tessera = await make_user(hass, "Tessera Screen")
    await setup_entry(hass, {"allowed_users": [tessera.id]})
    assert await call_as(hass, "get_background", {}, None) == {"tasks": []}
    assert (await call_as(hass, "get_overview", {}, None))["sessions"] == []


@pytest.mark.parametrize(("service", "data"), [("answer", {"question": "q1", "answers": {}}), ("set_notify", {"mode": "tone"})])
async def test_changes_without_a_user_are_refused_once_the_list_is_set(hass, service, data):
    """An automation, a script or an ESPHome device action carries no user: once the list is set it may not answer a
    question or change the options."""
    tessera = await make_user(hass, "Tessera Screen")
    entry = await setup_entry(hass, {"allowed_users": [tessera.id]})
    with pytest.raises(Unauthorized):
        await call_as(hass, service, data, None)
    assert "notify" not in entry.options


@pytest.mark.parametrize(("service", "data"), SERVICE_CALLS)
async def test_without_a_list_calls_without_a_user_pass_everywhere(hass, service, data):
    """Stage 1, the screen's way today: an empty list refuses nothing, with or without a user."""
    await setup_entry(hass)
    await call_as(hass, service, data, None)


async def test_set_notify_without_a_user_changes_nothing_when_refused(hass, caplog):
    tessera = await make_user(hass, "Tessera Screen")
    entry = await setup_entry(hass, {"allowed_users": [tessera.id], "notify": "speech"})
    caplog.set_level(logging.INFO, logger="custom_components.tessera_claude")
    for _ in range(2):
        with pytest.raises(Unauthorized):
            await call_as(hass, "set_notify", {"mode": "none"}, None)
    assert entry.options["notify"] == "speech"
    # The listed user and an admin still may.
    assert await call_as(hass, "set_notify", {"mode": "tone"}, tessera.id) == {"notify": "tone"}
    refused = [r for r in caplog.records if "without a user" in r.getMessage() and r.levelno == logging.WARNING]
    assert len(refused) == 1


async def test_admins_pass_even_when_not_listed(hass):
    tessera = await make_user(hass, "Tessera Screen")
    admin = await make_user(hass, "Boss", admin=True)
    await setup_entry(hass, {"allowed_users": [tessera.id]})
    assert await call_as(hass, "get_background", {}, admin.id) == {"tasks": []}


async def test_a_deleted_user_is_not_allowed_by_a_list(hass):
    tessera = await make_user(hass, "Tessera Screen")
    await setup_entry(hass, {"allowed_users": [tessera.id]})
    with pytest.raises(Unauthorized):
        await call_as(hass, "get_background", {}, "0123456789abcdef0123456789abcdef")


async def test_each_caller_is_logged_once_with_its_name(hass, caplog):
    other = await make_user(hass, "Other Person")
    await setup_entry(hass)
    caplog.set_level(logging.INFO, logger="custom_components.tessera_claude")
    for _ in range(3):
        await call_as(hass, "get_background", {}, other.id)
    lines = [r.getMessage() for r in caplog.records if other.id in r.getMessage()]
    assert len(lines) == 1 and "Other Person" in lines[0]


async def test_a_denied_caller_is_logged_too(hass, caplog):
    tessera = await make_user(hass, "Tessera Screen")
    other = await make_user(hass, "Other Person")
    await setup_entry(hass, {"allowed_users": [tessera.id]})
    caplog.set_level(logging.INFO, logger="custom_components.tessera_claude")
    with pytest.raises(Unauthorized):
        await call_as(hass, "get_background", {}, other.id)
    assert any("Other Person" in r.getMessage() for r in caplog.records)


async def test_the_http_api_follows_the_list(
    hass, hass_client, hass_read_only_access_token, hass_read_only_user, caplog
):
    reader = hass_read_only_user
    await setup_entry(hass, {"allowed_users": [reader.id]})
    caplog.set_level(logging.INFO, logger="custom_components.tessera_claude")
    # The listed user passes, the admin too, and a user off the list is refused.
    assert (await post_report(await hass_client(hass_read_only_access_token))).status == 200
    assert (await post_report(await hass_client())).status == 200
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(entry, options={"allowed_users": ["someone-else"]})
    await hass.async_block_till_done()
    assert (await post_report(await hass_client(hass_read_only_access_token))).status == 403
    assert (await post_report(await hass_client())).status == 200  # admin
    assert any(reader.name in r.getMessage() for r in caplog.records)


async def test_the_http_api_is_open_without_a_list(hass, hass_client, hass_read_only_access_token):
    await setup_entry(hass)
    assert (await post_report(await hass_client(hass_read_only_access_token))).status == 200


async def test_the_options_form_offers_the_users_and_keeps_the_list(hass):
    tessera = await make_user(hass, "Tessera Screen")
    entry = await setup_entry(hass, {"allowed_users": [tessera.id, "gone"]})
    form = await hass.config_entries.options.async_init(entry.entry_id)
    keys = {str(key): key for key in form["data_schema"].schema}
    assert keys["allowed_users"].description["suggested_value"] == [tessera.id, "gone"]
    offered = {o["value"]: o["label"] for o in form["data_schema"].schema[keys["allowed_users"]].config["options"]}
    assert offered[tessera.id] == "Tessera Screen" and "gone" in offered
    done = await hass.config_entries.options.async_configure(form["flow_id"], {"allowed_users": [tessera.id]})
    assert done["type"] == "create_entry"
    assert entry.options["allowed_users"] == [tessera.id]


async def test_a_refusal_after_the_list_was_set_is_logged_once(hass, caplog):
    await make_user(hass, "Owner")  # the first user of a Home Assistant is its owner, hence an admin
    other = await make_user(hass, "Other Person")
    entry = await setup_entry(hass)
    await call_as(hass, "get_background", {}, other.id)  # first seen while everyone is allowed
    hass.config_entries.async_update_entry(entry, options={"allowed_users": ["someone-else"]})
    caplog.set_level(logging.INFO, logger="custom_components.tessera_claude")
    for _ in range(2):
        with pytest.raises(Unauthorized):
            await call_as(hass, "get_background", {}, other.id)
    lines = [r for r in caplog.records if "refused" in r.getMessage() and other.id in r.getMessage()]
    assert len(lines) == 1 and lines[0].levelno == logging.WARNING and "Other Person" in lines[0].getMessage()


async def test_a_call_without_a_user_is_logged_once(hass, caplog):
    await setup_entry(hass)
    caplog.set_level(logging.INFO, logger="custom_components.tessera_claude")
    for _ in range(2):
        await call_as(hass, "get_background", {}, None)
    assert len([r for r in caplog.records if "without a user" in r.getMessage()]) == 1


async def test_stage_two_switch_refuses_calls_without_a_user(hass, monkeypatch):
    from custom_components.tessera_claude import access

    await setup_entry(hass)
    monkeypatch.setattr(access, "ALLOW_CALLS_WITHOUT_USER", False)
    with pytest.raises(Unauthorized):
        await call_as(hass, "get_background", {}, None)


async def test_emptying_the_list_in_the_options_form_sticks(hass):
    tessera = await make_user(hass, "Tessera Screen")
    entry = await setup_entry(hass, {"allowed_users": [tessera.id]})
    form = await hass.config_entries.options.async_init(entry.entry_id)
    # The frontend leaves out a field that was emptied.
    done = await hass.config_entries.options.async_configure(form["flow_id"], {})
    assert done["type"] == "create_entry"
    assert entry.options["allowed_users"] == []


async def test_a_report_says_whether_the_house_rings(hass, hass_client):
    """`rings` and `announced` let the PC stay silent exactly when the question is heard here."""
    calls = async_mock_service(hass, "chime_tts", "say")
    entry = await setup_entry(hass, {"player": "media_player.kitchen", "notify": "speech"})
    client = await hass_client()

    # The player is not there (yet): the PC has to ring.
    reply = await (await post_report(client)).json()
    assert reply["rings"] == {"question": False, "hint": False} and reply["announced"] is False

    hass.states.async_set("media_player.kitchen", "idle")
    reply = await (await post_report(client, seq=2, state="asking", questions=[question("t1")])).json()
    await hass.async_block_till_done()
    assert reply["rings"] == {"question": True, "hint": True} and reply["announced"] is True
    assert "raised" not in reply and len(calls) == 1
    reply = await (await post_report(client, seq=3, state="asking", questions=[question("t1")])).json()
    assert reply["announced"] is False

    # A sub-session: its event is on the bus, nothing is heard.
    events = async_capture_events(hass, "tessera_claude_question")
    reply = await (await post_report(client, session="b", state="asking", sub=True, questions=[question("t2")])).json()
    await hass.async_block_till_done()
    assert reply["announced"] is False and len(calls) == 1
    assert events[0].data["sub"] is True

    # "Nothing" chosen, or a player that is away: the PC rings.
    hass.config_entries.async_update_entry(entry, options={**entry.options, "notify": "none"})
    await hass.async_block_till_done()
    assert (await (await post_report(client, seq=4)).json())["rings"]["question"] is False
    hass.config_entries.async_update_entry(entry, options={**entry.options, "notify": "tone", "hints": False})
    await hass.async_block_till_done()
    assert (await (await post_report(client, seq=5)).json())["rings"] == {"question": True, "hint": False}
    hass.states.async_set("media_player.kitchen", "unavailable")
    assert (await (await post_report(client, seq=6)).json())["rings"]["question"] is False


async def test_the_background_answer_carries_agents_and_stays_small(hass, hass_client):
    await setup_entry(hass)
    client = await hass_client()
    tasks = [{"id": "a1", "kind": "agent", "name": "Prüfer", "title": "Tests", "age": 5, "done": 2, "total": 5, "percent": 40}]
    await post_report(client, tasks=tasks, ended=[{"id": "e", "name": "Sucher", "title": "Fehler", "state": "done", "ago": 5, "took": 90}])
    await hass.async_block_till_done()
    attributes = hass.states.get("sensor.claude_background").attributes
    assert attributes["bg_names"] == ["Prüfer"] and attributes["bg_pct"] == [40]
    # An ended agent does not run: it is in the card's answer only.
    assert hass.states.get("sensor.claude_background").state == "1"
    rows = (await hass.services.async_call(DOMAIN, "get_background", {}, blocking=True, return_response=True))["tasks"]
    assert (rows[0]["name"], rows[0]["pct"]) == ("Prüfer", 40) and "state" not in rows[0]
    assert (rows[1]["name"], rows[1]["state"], rows[1]["took"]) == ("Sucher", "done", 90)

    many = [{"id": f"a{i}", "kind": "agent", "name": "Ü" * 24, "title": "Ü" * 48, "age": i, "note": "Ü" * 40, "percent": 5} for i in range(12)]
    await post_report(client, seq=2, name="Ü" * 24, tasks=many)
    answer = await hass.services.async_call(DOMAIN, "get_background", {}, blocking=True, return_response=True)
    assert 5 <= len(answer["tasks"]) <= 10
    assert len(json.dumps(answer, ensure_ascii=False).encode()) <= 2900


async def test_a_roadmap_reaches_its_sensor(hass, hass_client):
    await setup_entry(hass)
    client = await hass_client()
    assert hass.states.get("sensor.claude_roadmap").state == "0"
    plan = {"title": "Leitstand", "done": 2, "total": 5, "running": ["Fahrplan"], "next": ["Clawd"]}
    assert (await post_report(client, roadmap=plan)).status == 200
    await hass.async_block_till_done()
    state = hass.states.get("sensor.claude_roadmap")
    assert state.state == "1"
    assert state.attributes["rm_names"] == ["Leitstand"]
    assert (state.attributes["rm_done"], state.attributes["rm_total"], state.attributes["rm_run"]) == ([2], [5], [1])
    assert [state.attributes[f"rm_s{i}"] for i in range(1, 6)] == [["Fahrplan"], ["Clawd"], [""], [""], [""]]


# ---- Which screens may answer (the option `answer_displays`) ----


async def ask_one(hass, hass_client):
    client = await hass_client()
    r = await client.post("/api/tessera_claude/v1/report", json={"instance": "pc1", "session": "a", "seq": 1, "name": "Garden", "state": "asking", "questions": [question("toolu_1")]})
    return (await r.json())["questions"]["toolu_1"]["handle"]


async def call(hass, service, **data):
    return await hass.services.async_call(DOMAIN, service, data, blocking=True, return_response=True)


async def test_without_a_list_every_screen_may_answer(hass, hass_client):
    await setup_entry(hass)
    handle = await ask_one(hass, hass_client)
    assert (await call(hass, "get_question", question=handle))["answerable"] is True
    assert (await call(hass, "get_question", question=handle, display="hall"))["answerable"] is True
    assert (await call(hass, "answer", question=handle, answers={"p0": ["o0"]}))["accepted"] is True


async def test_a_screen_not_on_the_list_only_shows(hass, hass_client):
    await setup_entry(hass, {"answer_displays": ["Office "]})
    handle = await ask_one(hass, hass_client)
    assert (await call(hass, "get_question", question=handle, display="hall"))["answerable"] is False
    assert (await call(hass, "get_question", question=handle, display="office"))["answerable"] is True
    # A screen with an older plugin names nobody: it may not answer once a list is set.
    assert (await call(hass, "get_question", question=handle))["answerable"] is False
    for display in ("hall", ""):
        refused = await call(hass, "answer", question=handle, answers={"p0": ["o0"]}, display=display)
        assert refused == {"accepted": False, "reason": "view_only"}
    assert (await call(hass, "get_question", question=handle))["status"] == "open"
    assert (await call(hass, "answer", question=handle, answers={"p0": ["o1"]}, display="OFFICE"))["accepted"] is True


async def test_the_options_form_offers_the_screens_seen_and_keeps_the_list(hass, hass_client):
    entry = await setup_entry(hass, {"answer_displays": ["office", "gone"]})
    handle = await ask_one(hass, hass_client)
    await call(hass, "get_question", question=handle, display="Hall-Screen")
    form = await hass.config_entries.options.async_init(entry.entry_id)
    keys = {str(key): key for key in form["data_schema"].schema}
    assert keys["answer_displays"].description["suggested_value"] == ["office", "gone"]
    config = form["data_schema"].schema[keys["answer_displays"]].config
    assert {o["value"] for o in config["options"]} == {"office", "gone", "hall-screen"}
    assert config["custom_value"] is True and config["multiple"] is True
    done = await hass.config_entries.options.async_configure(form["flow_id"], {"answer_displays": ["hall-screen"]})
    assert done["type"] == "create_entry" and entry.options["answer_displays"] == ["hall-screen"]
    # The frontend leaves out a field that was emptied: that means "every screen", not the old list.
    form = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(form["flow_id"], {})
    assert entry.options["answer_displays"] == []
