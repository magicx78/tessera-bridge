"""Decide whether the integration's manifest version needs a GitHub release.

Prints `version=`, `tag=` and `action=` lines (for $GITHUB_OUTPUT):
  release  no tag v<version> yet and the version is newer than every v* tag
  exists   the tag is there already: nothing to do
  older    the manifest is older than the newest tag: exit 1, a release would be a downgrade

    python3 .github/scripts/release_version.py [--manifest PATH] [--tags v0.2.2 v0.2.9 ...]
Without --tags it reads `git tag --list 'v*'`.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

MANIFEST = "custom_components/tessera_claude/manifest.json"
_VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def parse(version: str) -> tuple[int, int, int] | None:
    match = _VERSION.match(version.strip())
    return tuple(int(part) for part in match.groups()) if match else None


def manifest_version(path: Path) -> str:
    return str(json.loads(Path(path).read_text(encoding="utf-8"))["version"])


def decide(version: str, tags: list[str]) -> str:
    own = parse(version)
    if own is None:
        raise ValueError(f"manifest version {version!r} is not X.Y.Z")
    released = [parsed for tag in tags if tag.startswith("v") and (parsed := parse(tag[1:])) is not None]
    if own in released:
        return "exists"
    if released and own < max(released):
        return "older"
    return "release"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default=MANIFEST)
    parser.add_argument("--tags", nargs="*")
    args = parser.parse_args(argv)
    tags = args.tags
    if tags is None:
        tags = subprocess.run(["git", "tag", "--list", "v*"], capture_output=True, text=True, check=True).stdout.split()
    version = manifest_version(Path(args.manifest))
    action = decide(version, tags)
    print(f"version={version}")
    print(f"tag=v{version}")
    print(f"action={action}")
    return 1 if action == "older" else 0


if __name__ == "__main__":
    sys.exit(main())
