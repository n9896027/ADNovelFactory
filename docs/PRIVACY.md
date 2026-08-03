# Privacy and Data Flow

ADNovelFactory is local-first, but it is not automatically offline.

## What stays on the Mac

- Project files under `~/ADNovelFactory/projects`
- API credentials stored in macOS Keychain
- Scheduler journals, review reports, and cost estimates
- Requests sent to a local MLX server at `127.0.0.1`

## What can leave the Mac

When a remote provider is selected, the app sends the prompt context required for that action. Depending on the stage, this can include story seeds, specifications, outlines, character cards, truth records, prior chapter summaries, or chapter text.

The remote provider controls its own retention, training, moderation, regional processing, pricing, and account policies. Review those terms before using confidential or unpublished material.

## Credentials

The UI writes keys through Security.framework. The Python engine reads the selected Keychain item only when making a request. Environment-variable credentials are supported for automation, but must never be committed or pasted into an issue.

## Sharing diagnostics

Sanitize `events.jsonl`, provider errors, project paths, titles, and manuscript excerpts before sharing a project or bug report. A status screenshot can contain private story content even when it contains no API key.
