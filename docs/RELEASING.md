# Releasing

No signed or notarized binary release is currently published. Source builds and CI artifacts must not be described as official notarized downloads.

## Source-only prereleases

`v0.1.0-alpha` is a source-only prerelease. GitHub's generated source archives are the only downloadable release material; do not attach an `.app`, `.zip`, checksum, or CI artifact to a source-only release.

Before publishing a source-only prerelease:

1. Set `CFBundleShortVersionString` to the numeric marketing version and `CFBundleVersion` to the numeric build number. Keep prerelease labels such as `-alpha` in the Git tag and GitHub Release title, not in the macOS bundle version fields.
2. Ensure the tagged commit is on protected `main` and all required checks have passed.
3. Make the GitHub Release a prerelease, state that it is source-only, name the supported source-build matrix, and disclose that local MLX needs Apple Silicon.
4. Create the Release as a Draft, verify that it targets the intended tag and has no uploaded binary assets, then publish it.

For the first alpha, the supported source-build matrix is macOS 14 or later on arm64 and x86_64. The optional local MLX provider is Apple-Silicon-only; Intel Macs must use a configured remote provider.

## Preconditions

1. The version, build number, changelog, and release notes agree.
2. The release commit is on protected `main` and all required checks pass.
3. A valid Developer ID Application identity and Apple Notary credentials are available to the maintainer.
4. The release architecture and minimum macOS version are explicitly selected and tested.

## Build and sign

```bash
ADNOVELFACTORY_SIGN_MODE=stable \
NOVELFACTORY_CODESIGN_ID="Developer ID Application: Example" \
./build.sh release

codesign --verify --deep --strict --verbose=2 ADNovelFactory.app
codesign -dv --verbose=4 ADNovelFactory.app
```

Stable mode enables Hardened Runtime and a trusted timestamp. It fails rather than falling back to ad-hoc signing.

## Notarize

Credential creation is a maintainer-controlled step and is never automated by this repository. With an existing `notarytool` Keychain profile:

```bash
ditto -c -k --keepParent ADNovelFactory.app ADNovelFactory.zip
xcrun notarytool submit ADNovelFactory.zip --keychain-profile PROFILE --wait
xcrun stapler staple ADNovelFactory.app
xcrun stapler validate ADNovelFactory.app
spctl --assess --type execute --verbose=4 ADNovelFactory.app
shasum -a 256 ADNovelFactory.zip
```

The notary result must be `Accepted`. Record the SHA-256, architecture, minimum macOS, version, build, and source commit in release notes.

## Publish a signed binary release

1. Create a version tag only after the protected `main` commit is verified.
2. Create a Draft Release.
3. Upload the notarized archive and checksum.
4. Manually compare the tag, commit, binary metadata, checksum, and release notes.
5. Publish the Draft Release only after that review.

Do not use a self-signed certificate, borrowed identity, ad-hoc build, or unsigned archive as an official release.
