# Permissions and Safety Boundaries

## Files

- Default data root: `~/ADNovelFactory`
- Default project root: `~/ADNovelFactory/projects`
- The app reads and writes Markdown, JSON, JSONL, reports, and TXT exports for the selected project.
- Documents, removable-volume, and network-volume access can trigger standard macOS prompts.
- The app does not require administrator privileges or Full Disk Access.

ADNovelFactory is a writing pipeline, not a cleanup utility. It does not recursively delete arbitrary directories, terminate unrelated processes, or let model output create executable commands.

## Keychain

Remote provider keys are stored with Security.framework as generic-password items. The key is not passed as a command-line argument and is not saved in `engine_config.json`.

## Network

- NorthDipper routes send prompt material to the configured HTTPS endpoint.
- Local MLX defaults to the loopback endpoint `127.0.0.1:8080`.
- The bundled app does not install MLX, download model weights, or configure provider accounts.

## Python subprocess

The Swift app launches the bundled standard-library Python engine with one JSON request on stdin. It expects one JSON result on stdout. Provider/model responses remain data and are not executed as shell commands.

## Code signing

Local builds default to ad-hoc signing. Stable mode requires an already available signing identity and fails closed when none exists. The build script does not create certificates, modify the user's Keychain search list, or add trusted roots.
