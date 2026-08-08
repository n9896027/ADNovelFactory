# Changelog

All notable changes to this project will be documented here.

## [Unreleased]

## [0.1.0-alpha] - 2026-08-08

### Release boundary

- First public source-only prerelease. GitHub provides the tagged source archives; no application bundle, checksum, notarization, or Developer ID-signed download is attached to this release.
- This prerelease supports source builds on macOS 14 or later. CI verifies both arm64 and x86_64 source builds; the optional local MLX provider requires Apple Silicon.

### Added

- Optional S-1 topic research with bounded Qimao public-ranking metadata, local trend statistics, an explicit `market_analyst` role, validated original candidates, and one-click S0 draft adoption.
- S-1 scan scopes for one ranking, an 8-source channel matrix, or a 16-source site matrix, with cross-ranking deduplication, source coverage checks, and bounded candidate context.
- Initial public-source packaging, documentation, CI, and contribution policy.
- Native Security.framework Keychain storage for provider credentials.
- Deterministic Swift model smoke tests, repository hygiene checks, dual-architecture CI, CodeQL, Dependency Review, and Dependabot configuration.
- Sanitized real UI screenshot plus support, privacy, permissions, threat-model, roadmap, troubleshooting, and release documentation.

### Changed

- Topic-candidate validation now expands a concise but valid local-model seed from its accepted core hook and reports the exact missing JSON field instead of rejecting all candidates with a combined error.
- Local MLX model paths are now supplied by configuration or `MLX_MODEL`.
- Public build scripts no longer create certificates or modify trust settings.
- Stable signing now fails closed and requires Hardened Runtime plus a trusted timestamp.
