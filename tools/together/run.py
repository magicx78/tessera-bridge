#!/usr/bin/env python3
"""tessera-bridge and owl-leitstand together: each side's real output is the other's input.

    python3 tools/together/run.py [path/to/owl-leitstand]      (default: the checkout beside this one)

The test kit loads one mod at a time, so the round goes in turns: the leitstand's state -> the bridge's reports and its
`ring` -> the integration's registry, and `ring` -> back to the leitstand, which has to stay silent. Everything runs on
throwaway copies: nothing is installed, and no Home Assistant is asked.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BRIDGE = HERE.parents[1]
sys.path.insert(0, str(BRIDGE / "custom_components" / "tessera_claude"))
from registry import Registry  # noqa: E402


def play(mod: Path, script: str, name: str, value: object) -> dict:
    """Runs one script of this folder as the only test of a copy of `mod`; what it printed after KEPT."""
    with tempfile.TemporaryDirectory() as tmp:
        for part in (".claude-plugin", "hooks", "types"):
            if (mod / part).is_dir():
                shutil.copytree(mod / part, Path(tmp) / part)
        tests = Path(tmp) / "tests"
        tests.mkdir()
        shutil.copy(HERE / script, tests / "together.test.ts")
        (tests / "given.ts").write_text(f"export const {name}: unknown = {json.dumps(value)}\n", encoding="utf-8")
        ran = subprocess.run(["claude", "plugin", "test", tmp], capture_output=True, text=True, timeout=120)
    kept = [line[5:] for line in (ran.stdout + ran.stderr).splitlines() if line.startswith("KEPT ")]
    if ran.returncode != 0 or not kept:
        sys.exit(f"{script} failed\n{ran.stdout}{ran.stderr}")
    return json.loads(kept[-1])


def main() -> None:
    leitstand = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else BRIDGE.parent / "owl-leitstand"
    kept = play(leitstand, "leitstand.ts", "RING", None)
    said = play(BRIDGE, "bridge.ts", "KEPT", kept)

    registry, raised = Registry(), []
    for at, body in enumerate(said["reports"]):
        raised += registry.report(body, float(at)).get("raised", [])
    now = float(len(said["reports"]))
    session = registry.overview(now)["sessions"][0]
    [agent] = registry.background(now)
    [ended] = registry.finished(now)
    print(json.dumps({"session": session, "agent": agent, "ended": ended, "ring": said["ring"]}, indent=1, ensure_ascii=False))

    assert session["state"] == "ask" and session["up"] == "Plan", "the sub-session is shown with its parent"
    assert raised == [], "nobody rings for a sub-session"
    assert (agent["name"], agent["title"], agent["done"], agent["total"], agent["percent"]) == ("sucher", "Fehler suchen", 2, 5, 40)
    assert (ended["title"], ended["state"], ended["took"]) == ("Tests lesen", "done", 30)
    assert said["ring"]["question"] is True and said["ring"]["announcedAt"] > 0

    play(leitstand, "leitstand.ts", "RING", said["ring"])
    print("together: ok")


if __name__ == "__main__":
    main()
