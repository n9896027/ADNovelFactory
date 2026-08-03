# Security Policy

## Supported versions

Security fixes are applied to the latest commit on `main`. Until the first stable release, older alpha snapshots are not maintained.

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting or open a private security advisory for this repository. Do not post API keys, credentials, private manuscripts, provider responses, or project archives in a public issue.

Include the affected commit, reproduction steps, expected impact, and a minimal sanitized example. Maintainers will acknowledge a valid report as soon as practical and coordinate disclosure after a fix is available.

## Credential model

- The macOS app stores provider keys in Keychain through Security.framework.
- The Python engine may read a key from Keychain or an explicitly supplied environment variable.
- Repository configuration files must never contain plaintext credentials.
- Remote providers receive the manuscript material required for the selected action. Review `docs/PRIVACY.md` before using a third-party endpoint.
