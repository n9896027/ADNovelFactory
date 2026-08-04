#!/usr/bin/env python3
"""Deterministic repository hygiene checks for local runs and CI."""

from __future__ import annotations

import pathlib
import plistlib
import re
import subprocess
import sys
import urllib.parse


ROOT = pathlib.Path(__file__).resolve().parents[1]
FORBIDDEN_PREFIXES = (
    ".build/",
    "build/",
    "ops/",
    "backup_old_novelfactory/",
    "ADNovelFactory.bytecode-rescue-bundle/",
)
TEXT_SUFFIXES = {".md", ".swift", ".py", ".sh", ".yml", ".yaml", ".plist"}
SENSITIVE_PATTERNS = {
    "personal macOS path": re.compile(r"/Users/[A-Za-z0-9._-]+/"),
    "GitHub token": re.compile(r"\bgh[opusr]_[A-Za-z0-9]{20,}\b"),
    "API key": re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"),
    "private key": re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY"),
}
MARKDOWN_LINK = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
ACTION_USE = re.compile(r"^\s*-?\s*uses:\s*([^@\s]+)@([^\s#]+)", re.MULTILINE)


def repository_files() -> list[pathlib.Path]:
    output = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT
    ).decode("utf-8")
    paths = [ROOT / item for item in output.split("\0") if item]
    return [path for path in paths if path.is_file()]


def check_tracked_paths(files: list[pathlib.Path], errors: list[str]) -> None:
    for path in files:
        relative = path.relative_to(ROOT).as_posix()
        if relative.endswith(".app") or any(relative.startswith(p) for p in FORBIDDEN_PREFIXES):
            errors.append(f"forbidden tracked path: {relative}")


def check_sensitive_text(files: list[pathlib.Path], errors: list[str]) -> None:
    for path in files:
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        text = path.read_text(encoding="utf-8")
        for label, pattern in SENSITIVE_PATTERNS.items():
            if pattern.search(text):
                errors.append(f"{label} found in {path.relative_to(ROOT)}")


def check_markdown_links(files: list[pathlib.Path], errors: list[str]) -> None:
    for path in files:
        if path.suffix.lower() != ".md":
            continue
        text = path.read_text(encoding="utf-8")
        for raw_target in MARKDOWN_LINK.findall(text):
            target = raw_target.strip().strip("<>").split("#", 1)[0]
            if not target or re.match(r"^(?:https?|mailto):", target):
                continue
            decoded = urllib.parse.unquote(target)
            resolved = (path.parent / decoded).resolve()
            if not resolved.exists():
                errors.append(f"broken Markdown link in {path.relative_to(ROOT)}: {raw_target}")


def check_action_pins(errors: list[str]) -> None:
    for path in sorted((ROOT / ".github" / "workflows").glob("*.y*ml")):
        text = path.read_text(encoding="utf-8")
        for action, ref in ACTION_USE.findall(text):
            if action.startswith("./"):
                continue
            if not re.fullmatch(r"[0-9a-f]{40}", ref):
                errors.append(f"unpinned action in {path.relative_to(ROOT)}: {action}@{ref}")


def check_plist(errors: list[str]) -> None:
    with (ROOT / "Resources" / "Info.plist").open("rb") as handle:
        info = plistlib.load(handle)
    required = ["CFBundleIdentifier", "CFBundleShortVersionString", "LSMinimumSystemVersion"]
    for key in required:
        if not info.get(key):
            errors.append(f"Info.plist missing {key}")


def main() -> int:
    errors: list[str] = []
    files = repository_files()
    check_tracked_paths(files, errors)
    check_sensitive_text(files, errors)
    check_markdown_links(files, errors)
    check_action_pins(errors)
    check_plist(errors)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"OK: repository hygiene ({len(files)} tracked and candidate files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
