# Privacy and Data Flow

ADNovelFactory is local-first, but it is not automatically offline.

## Local data

The app stores projects, configuration, scheduler journals, review reports, cost estimates, and exports under `~/ADNovelFactory` by default. Provider credentials are stored as macOS Keychain generic-password items and are not written to repository configuration.

The current source does not implement a separate analytics, advertising, crash-reporting, or project-operated telemetry service.

## Network activity

- With a NorthDipper route, the app sends the context required for the selected action to that third-party service.
- With local MLX, model requests use `http://127.0.0.1:8080/v1` by default.
- Development and installation commands may contact GitHub, `uv`, Python package indexes, or model repositories independently of the app.

Depending on the stage, remote prompts can contain story seeds, specifications, outlines, character cards, truth records, prior summaries, or chapter text. Third-party retention, training, moderation, regional processing, pricing, and account policies are outside this repository's control.

## Credentials

The Swift UI writes provider keys through Security.framework. The Python engine reads the selected Keychain item only when making a request. Environment-variable credentials are supported for automation, but must never be committed, logged, or pasted into an issue.

## File access

ADNovelFactory reads and writes the selected project and export locations. Access to Documents, removable disks, or network disks can trigger normal macOS privacy prompts. The app does not request administrator privileges or Full Disk Access.

## Removing local data

Quit the app, remove the projects or configuration you no longer need from `~/ADNovelFactory`, and delete the corresponding `NovelFactory...` generic-password entries in Keychain Access. Review exports separately because they can be stored outside the default project directory.

## Sharing diagnostics

Sanitize `events.jsonl`, provider errors, project paths, titles, screenshots, and manuscript excerpts before sharing them. A screenshot can expose unpublished text even when it contains no API key.
