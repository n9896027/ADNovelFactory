# Project File Format

Projects live under `~/ADNovelFactory/projects/<project-name>/` by default. Do not commit real project directories to this repository.

## Core artifacts

| File | Purpose |
| --- | --- |
| `project_spec.json` | S0 channel, genre, length, chapter count, and word-count constraints |
| `L0_bible.md` | Story bible and world premise |
| `L0_characters.md` | Initial character cards |
| `L0_6_character_ledger.json` | Runtime character ledger derived from chapters |
| `L2_outline.md` | Whole-book and chapter outline |
| `gate.json` | Structure verdict, fingerprints, report, and optional override |
| `L2_7_beats.md` | Per-chapter scene beats |
| `chapters.json` | Chapter queue and accepted stage status |
| `L3_chN.md` | Draft chapter |
| `L4_chN.md` | Expanded chapter |
| `L5_chN.md` | Quality-gate accepted chapter |
| `L6_chN.md` | Polished accepted chapter |
| `truth.json` | Cross-chapter facts |
| `world.json` | World-state ledger |
| `foreshadowing.json` | Foreshadowing ledger |
| `tasks.jsonl` | Recoverable task journal |
| `events.jsonl` | Runtime event journal |
| `run_state.json` | Current batch heartbeat and aggregate state |

## Compatibility

Persisted fields are part of the public compatibility surface. Changes should be additive when possible. A breaking schema change must include migration code and a fixture covering an older project snapshot.

## Final export

`finished/finished_<timestamp>/manifest.json` lists every exported chapter and its SHA-256. A valid delivery requires the expected chapter count, no missing files, and matching hashes.
