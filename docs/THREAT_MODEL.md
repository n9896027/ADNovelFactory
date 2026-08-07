# Threat Model

This model covers the source-only ADNovelFactory macOS application and its local project pipeline. It does not certify third-party providers, model repositories, user-selected model weights, or future signed releases.

## Assets

- unpublished story seeds, outlines, character records, chapter text, reviews, and exports;
- NorthDipper credentials stored in macOS Keychain;
- the integrity of project specifications, structure gates, truth records, task journals, and final manifests;
- the user's local files, process environment, provider balance, and model-compute budget;
- the source, CI configuration, and any future release artifact.

## Trust boundaries

1. **User and project files to the app.** Project JSON, JSONL, Markdown, and TXT content can be malformed, stale, partially written, or copied from an untrusted source.
2. **Swift app to Python engine.** The app launches the bundled engine and exchanges one structured request and result through standard input/output.
3. **Engine to remote provider.** A selected NorthDipper route receives prompt context over HTTPS. That context can include unpublished manuscript material.
4. **Engine to local MLX.** Local inference uses the loopback endpoint by default, but the selected model and `mlx-lm` installation remain third-party code and data.
5. **Repository to build and CI.** Swift/Python toolchains, GitHub Actions, optional MLX packages, and future signing infrastructure are supply-chain boundaries.
6. **Public ranking pages to S-1 parser.** Remote HTML is untrusted input. Collection is limited to an allowlisted matrix of at most 16 HTTPS ranking routes on `www.qimao.com`, same-origin redirects, a 4 MB per-response cap, request pacing, and metadata-only persistence.

Model text and imported project content are untrusted data. They are not authorization to execute commands, weaken a Gate, access another project, publish a release, or spend beyond a user's provider policy.

## Dangerous operations and controls

| Operation or abuse case | Current deterministic control |
| --- | --- |
| Credential disclosure | Provider keys use Security.framework Keychain items and are not stored in project configuration or passed as command-line arguments. Repository checks reject common key and private-key patterns. |
| Sending private text remotely | Only the explicitly selected remote route is used. The UI and privacy documentation distinguish remote NorthDipper from loopback MLX. Provider fallback does not cross remote/local/regression scopes. |
| Model output bypasses workflow gates | Structure review is fingerprint-bound; incomplete outlines and beats cannot enter downstream stages. L3/L4/L5/L6 contracts and final export checks use deterministic files and states rather than model claims alone. |
| Model output triggers code execution | Provider responses are handled as text/data. The app invokes a fixed Python entry point; model text is not evaluated as shell commands. |
| Duplicate or partial batch work | Task and event journals, run-state heartbeats, idempotent truth merges, and failed-item retry paths reduce duplicate writes and false completion. |
| Cross-project or arbitrary deletion | Normal pipeline writes target the selected project/export locations. The application does not request administrator privileges or Full Disk Access and does not expose a model-controlled recursive-delete action. |
| Cost amplification | Successful chapters are not intentionally rerun by recovery paths, and cost is surfaced as an estimate. Provider billing remains authoritative. |
| Ranking scraper expands into copyrighted text collection | S-1 never requests chapter pages and excludes blurbs/raw HTML from persisted artifacts and model prompts. Per-page rows and total source count are bounded; a matrix below 75% coverage fails without overwriting the last valid snapshot. |
| Ranking titles leak into generated concepts | Candidate titles are checked against source titles, S0 taxonomy fields are allowlisted, and a human must explicitly adopt and save a candidate. |
| Workflow supply-chain substitution | Pull-request workflows use read-only permissions, disable checkout credential persistence, and pin third-party Actions to full commit SHAs. `main` requires CI, CodeQL, and dependency review. |
| Untrusted public binary | The repository currently distributes source only. Stable signing fails closed; no binary may be described as trusted until Developer ID signing, notarization, and independent verification pass. |

## Residual risks

- Remote providers can retain, moderate, train on, or process submitted text according to their own policies. ADNovelFactory cannot verify or erase provider-side copies.
- A user-selected project or export directory can contain symbolic links, unusual permissions, network mounts, or concurrently modified files. Comprehensive path-containment and race-condition hardening is not yet claimed.
- Large or adversarial project files and provider responses can consume memory, disk, context, time, or paid quota. Current timeouts and word contracts reduce but do not eliminate this risk.
- Local model weights and Python packages can be malicious or incompatible. The repository does not download or attest model weights.
- Quality gates reduce structural and consistency defects; they do not prove factual accuracy, copyright clearance, originality, safety, or publication quality.
- Cost figures are estimates and can differ from provider billing, retries, caching, or pricing changes.
- There is no trusted binary update channel, release SBOM, build provenance attestation, rollback mechanism, or notarized public artifact yet.
- Current file-backed scheduler and logs are not a transactional database. Power loss or external edits can still require recovery from project backups.

## Incident response

If a credential or private manuscript is exposed, stop the affected route, revoke or rotate the credential at the provider, remove shared artifacts, and assess reachable Git history before resuming. Report repository vulnerabilities through GitHub private vulnerability reporting. Provider billing, retention, and account incidents must also be handled with the provider.

For a compromised future release, do not overwrite the old asset silently. Withdraw the affected release, identify the tag and source commit, publish the incident scope and replacement verification data, and require users to reinstall a newly signed and notarized build.
