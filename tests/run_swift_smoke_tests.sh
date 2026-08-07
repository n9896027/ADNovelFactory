#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/adnovelfactory-swift-tests.XXXXXX")"
trap 'rm -rf "$TMP_DIR"' EXIT

swiftc \
  "$ROOT/Sources/NovelFactory/ProjectSpec.swift" \
  "$ROOT/Sources/NovelFactory/ChapterQueue.swift" \
  "$ROOT/Sources/NovelFactory/Models.swift" \
  "$ROOT/tests/swift/main.swift" \
  -o "$TMP_DIR/adnovelfactory-swift-tests"

"$TMP_DIR/adnovelfactory-swift-tests"
