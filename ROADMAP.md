# Roadmap

The roadmap describes intent, not a delivery promise.

## 0.2 - Reliability and scale

- Replace repeated full JSONL scans with bounded incremental readers or SQLite state.
- Add project-level runner leases to prevent duplicate writers.
- Surface corrupt state files instead of silently treating them as empty.
- Virtualize and filter chapter lists for projects with hundreds or thousands of chapters.
- Split `AppModel.swift`, `RootView.swift`, and `novel_engine.py` by feature boundary.

## 0.3 - Provider and quality contracts

- Introduce capability metadata for context windows, output limits, and role suitability.
- Version model pricing estimates and display the source/update date.
- Expand migration fixtures for project artifacts and provider configurations.
- Add deterministic tests for task leases, log compaction, and final-audit recovery.

## 1.0 - Stable source release

- Freeze and document persisted artifact schemas.
- Complete migration coverage from public alpha formats.
- Publish a signed and notarized macOS binary only after Developer ID and Apple Notary verification.
- Provide checksums, architecture, minimum macOS, version, build number, and source commit for every binary.

## Non-goals

- Hosting or storing user manuscripts as a project-operated cloud service.
- Bundling third-party model weights or provider credentials.
- Treating AI-generated quality scores as a substitute for human editorial judgment.
