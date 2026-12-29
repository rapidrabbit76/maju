#!/bin/bash
# Builds and signs dist/Maju.apk. The key lives in ~/.config/maju, never in the repo.
set -euo pipefail
cd "$(dirname "$0")"
sdk=$(sed -n 's/^sdk.dir=//p' local.properties 2>/dev/null || true)
sdk=${ANDROID_HOME:-${sdk:-$HOME/Library/Android/sdk}}
sign=$(find "$sdk/build-tools" -name apksigner -type f | sort -V | tail -1)
[[ -x $sign ]] || { echo 'Install Android SDK Build Tools first.' >&2; exit 1; }
signing=~/.config/maju
[[ -f $signing/release.properties ]] || signing=~/.config/dumdum
[[ -f $signing/release.properties ]] || { echo 'Missing release.properties. For a development APK run ./gradlew :app:assembleDebug in phone/.' >&2; exit 1; }
./gradlew -q :app:testDebugUnitTest :app:assembleRelease
out=app/build/outputs/apk/release
mkdir -p ../dist
stage=$(mktemp -d ../dist/.phone.XXXXXXXX)
trap 'rm -rf "$stage"' EXIT
cp "$out/app-release.apk" "$stage/Maju.apk"
# Phones that ran an earlier debug build can still update: the lineage says the new key follows the old one.
if [[ -f $signing/lineage ]]; then
    keys=$signing/release.properties
    pass=$(sed -n 's/^password=//p' "$keys")
    PASS=$pass "$sign" sign --v1-signing-enabled false --rotation-min-sdk-version 28 --lineage "$signing/lineage" \
        --ks ~/.android/debug.keystore --ks-pass pass:android --next-signer \
        --ks "$signing/release.jks" --ks-pass env:PASS "$stage/Maju.apk"
fi
"$sign" verify --min-sdk-version 29 "$stage/Maju.apk"
cp "$out/output-metadata.json" "$stage/output-metadata.json"
mv "$stage/Maju.apk" "$stage/output-metadata.json" ../dist/
