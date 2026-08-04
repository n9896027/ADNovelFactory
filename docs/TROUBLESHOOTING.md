# Troubleshooting

## The app cannot find the Python engine

Build the App Bundle with `./build.sh debug` and open the resulting root `ADNovelFactory.app`. When using `swift run`, run from the repository root or set `ADNOVELFACTORY_ENGINE_PATH` to the engine script.

## A provider key appears missing

Confirm the provider's Keychain Service in Settings and check the matching item in Keychain Access. Do not put the key in `engine_config.json`. A shell environment variable only affects processes launched from that environment and may not reach an app opened from Finder.

## MLX returns connection refused

```bash
MLX_MODEL=/absolute/path/to/model scripts/mlx_server.sh start
scripts/mlx_server.sh status
```

Confirm that `/v1/models` responds on `127.0.0.1:8080` and that the model directory exists. The helper does not download models automatically.

## macOS asks for file access again

TCC authorization is sensitive to App path, Bundle ID, and signing identity. Rebuilding or replacing an ad-hoc bundle changes its code identity and can trigger another prompt. A prompt does not prove access was granted; verify by opening the intended project directory.

## A batch says completed but chapters are missing

Inspect `chapters.json`, `tasks.jsonl`, `events.jsonl`, `run_state.json`, and the actual stage files. Retry only failed or missing chapters. Do not treat a progress bar or `run_state=succeeded` as sufficient final acceptance.

## Final export is blocked

Every expected official `L6_chN.md` must exist, the final audit must pass, and the repair queue must be empty. A valid TXT export also requires the expected manifest count and matching SHA-256 values.

## Build or CI fails

Run the same no-cost checks locally:

```bash
python3 scripts/check_repository.py
python3 -m py_compile engine/novel_engine.py engine/roster.py engine/truth.py engine/story_state.py
tests/run_swift_smoke_tests.sh
python3 tests/run_local_regression.py
./build.sh release
```
