#!/bin/bash
# 构建 + 组装 .app bundle（无需 Xcode，仅 Command Line Tools + SwiftPM）。
set -euo pipefail
cd "$(dirname "$0")"

APP="ADNovelFactory"
CONFIG="${1:-release}"

find_system_sign_identity() {
    if [[ -n "${NOVELFACTORY_CODESIGN_ID:-}" ]]; then
        printf '%s\n' "$NOVELFACTORY_CODESIGN_ID"
        return 0
    fi
    security find-identity -v -p codesigning 2>/dev/null \
        | awk -F'"' '/Developer ID Application|Apple Development|Mac Developer/ {print $2; exit}'
}

echo "[1/3] swift build (-c $CONFIG) …"
swift build -c "$CONFIG"

BIN="$(swift build -c "$CONFIG" --show-bin-path)/$APP"
# Keep the staging bundle from being registered as a second application with
# the same bundle identifier. Only ROOT_BUNDLE is a launchable `.app`.
BUNDLE="build/$APP.build-bundle"
ROOT_BUNDLE="$APP.app"

echo "[2/3] 组装 $BUNDLE …"
rm -rf "$BUNDLE"
mkdir -p "$BUNDLE/Contents/MacOS" "$BUNDLE/Contents/Resources"
cp "$BIN" "$BUNDLE/Contents/MacOS/$APP"
cp Resources/Info.plist "$BUNDLE/Contents/Info.plist"
# 把 Python 引擎随包带上，运行时从 bundle 里取（也可改读源码目录，见 Config.swift）
mkdir -p "$BUNDLE/Contents/Resources/engine"
find engine -maxdepth 1 -type f -name '*.py' -exec cp {} "$BUNDLE/Contents/Resources/engine/" \;
[ -f Resources/AppIcon.icns ] && cp Resources/AppIcon.icns "$BUNDLE/Contents/Resources/AppIcon.icns"

echo "[3/3] 签名 …"
if [[ "${ADNOVELFACTORY_SIGN_MODE:-adhoc}" != "stable" ]]; then
    codesign --force --deep --sign - "$BUNDLE" >/dev/null 2>&1 || echo "  (codesign 跳过)"
else
    SIGN_ID="$(find_system_sign_identity)"
    if [[ -n "$SIGN_ID" ]]; then
        codesign --force --deep --sign "$SIGN_ID" "$BUNDLE" >/dev/null 2>&1 || {
            echo "  系统签名失败，回退到 ad-hoc"
            codesign --force --deep --sign - "$BUNDLE" >/dev/null 2>&1 || echo "  (codesign 跳过)"
        }
    else
        echo "  未找到代码签名身份，使用 ad-hoc。可设置 NOVELFACTORY_CODESIGN_ID 指定现有身份。"
        codesign --force --deep --sign - "$BUNDLE" >/dev/null 2>&1 || echo "  (codesign 跳过)"
    fi
fi

echo "✓ 完成：$BUNDLE"
rm -rf "$ROOT_BUNDLE"
ditto "$BUNDLE" "$ROOT_BUNDLE"
echo "✓ 已同步：$ROOT_BUNDLE"
echo "  运行： open $ROOT_BUNDLE"
