"""The integration's version and the release the Marketplace installs.

The Marketplace (formerly HACS) installs the newest GitHub release, not `main`. When main moves on without a
release, an update over the Marketplace puts the old release back, and a config entry already migrated by the
newer code no longer loads ("has version 2 which is higher than the current version 1").

    python3 -m pytest tests/test_release_version.py
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github" / "scripts" / "release_version.py"

spec = importlib.util.spec_from_file_location("release_version", SCRIPT)
release_version = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release_version)


def test_the_manifest_version_is_a_plain_release_number():
    version = release_version.manifest_version(ROOT / release_version.MANIFEST)
    assert release_version.parse(version) is not None, version


@pytest.mark.parametrize(
    ("version", "tags", "expected"),
    [
        ("0.2.9", ["v0.2.2"], "release"),
        ("0.2.9", ["v0.2.2", "v0.2.9"], "exists"),
        ("0.2.10", ["v0.2.9", "v0.2.2"], "release"),  # compared as numbers, not as text
        ("0.2.2", ["v0.2.9"], "older"),
        ("0.3.0", [], "release"),
        ("0.3.0", ["not-a-version", "v1.0.0-beta"], "release"),
    ],
)
def test_decide(version, tags, expected):
    assert release_version.decide(version, tags) == expected


def test_a_version_that_is_no_release_number_is_refused():
    with pytest.raises(ValueError):
        release_version.decide("0.2", [])


def test_the_manifest_is_not_older_than_the_newest_tag():
    """The release workflow can only publish a version newer than every release; older would be a downgrade."""
    try:
        out = subprocess.run(["git", "tag", "--list", "v*"], cwd=ROOT, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("no git checkout")
    tags = out.stdout.split()
    version = release_version.manifest_version(ROOT / release_version.MANIFEST)
    assert release_version.decide(version, tags) in ("release", "exists"), (version, tags)


def test_main_reads_the_manifest(tmp_path, capsys):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"domain": "tessera_claude", "version": "1.2.3"}))
    assert release_version.main(["--manifest", str(manifest), "--tags", "v1.2.2"]) == 0
    assert capsys.readouterr().out.splitlines() == ["version=1.2.3", "tag=v1.2.3", "action=release"]
    assert release_version.main(["--manifest", str(manifest), "--tags", "v1.2.3"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "action=exists"
    assert release_version.main(["--manifest", str(manifest), "--tags", "v2.0.0"]) == 1
