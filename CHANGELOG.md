# Changelog

All notable changes to this project will be documented here.

## [Unreleased]

### Added

- Initial public-source packaging, documentation, CI, and contribution policy.
- Native Security.framework Keychain storage for provider credentials.
- Deterministic Swift model smoke tests, repository hygiene checks, dual-architecture CI, CodeQL, Dependency Review, and Dependabot configuration.
- Sanitized real UI screenshot plus support, privacy, permissions, threat-model, roadmap, troubleshooting, and release documentation.

### Changed

- Local MLX model paths are now supplied by configuration or `MLX_MODEL`.
- Public build scripts no longer create certificates or modify trust settings.
- Stable signing now fails closed and requires Hardened Runtime plus a trusted timestamp.

## [0.1.0] - 2026-08-03

- First public alpha of the S0-to-L6 long-form novel workflow.
