#!/bin/bash
# Builds dist/Maju.app, dist/Maju.dmg and dist/SHA256SUMS.txt. Run phone/release.sh first.
set -euo pipefail
export COPYFILE_DISABLE=1
cd "$(dirname "$0")/.."
source mac/release-checks.sh
[[ $(uname -s) == Darwin && $(uname -m) == arm64 ]] || { echo "Build this on an Apple silicon Mac." >&2; exit 1; }
[[ -f dist/Maju.apk ]] || { echo "dist/Maju.apk is missing. Run phone/release.sh first." >&2; exit 1; }
version=$(sed -n 's/^version = "\(.*\)"/\1/p' mac/Cargo.toml | head -1)
code=$(awk '$1 == "versionCode" {print $3}' phone/app/build.gradle.kts)
check_phone dist/output-metadata.json "$version" "$code" || { echo "Phone release metadata does not match Maju $version ($code). Run phone/release.sh first." >&2; exit 1; }
uv_version=0.14.0
(
    cd mac
    remap="--remap-path-prefix=$HOME=/build"
    if [[ -n ${CARGO_ENCODED_RUSTFLAGS:-} ]]; then
        export CARGO_ENCODED_RUSTFLAGS+=$'\x1f'"$remap"
    elif [[ -n ${RUSTFLAGS:-} ]]; then
        export RUSTFLAGS+=" $remap"
    else
        export CARGO_ENCODED_RUSTFLAGS="$remap"
    fi
    cargo build --release --locked
)
if LC_ALL=C grep -aFq "$HOME/" mac/target/release/maju; then
    echo 'The release executable contains the build home directory.' >&2
    exit 1
fi

# Every part must carry the same version before anything is packed.
for found in "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' mac/Info.plist)" "$(sed -n 's/^version = "\(.*\)"/\1/p' brain/pyproject.toml | head -1)"; do
    [[ $found == "$version" ]] || { echo "Versions differ: $version and $found." >&2; exit 1; }
done

work=$(mktemp -d dist/.Maju.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
app=$work/Maju/Maju.app
res=$app/Contents/Resources
mkdir -p "$app/Contents/MacOS" "$res/brain" "$res/phone" "$res/skills/maju"
install -m 755 mac/target/release/maju "$app/Contents/MacOS/Maju"
cp mac/Info.plist "$app/Contents/Info.plist"
cp mac/Maju.icns LICENSE THIRD_PARTY.md "$res/"
python3 mac/notices.py "$res/Rust-notices.txt"
cp brain/pyproject.toml brain/uv.lock "$res/brain/"
copy_server brain/maju "$res/brain/maju"
cp skills/maju/SKILL.md "$res/skills/maju/"
cp dist/Maju.apk dist/output-metadata.json "$res/phone/"

cache=dist/.uv-$uv_version
if [[ ! -x $cache/uv ]]; then
    mkdir -p "$cache"
    base=https://github.com/astral-sh/uv/releases/download/$uv_version/uv-aarch64-apple-darwin.tar.gz
    curl -q -fsSL --proto '=https' "$base" -o "$work/uv.tar.gz"
    hash=$(curl -q -fsSL --proto '=https' "$base.sha256" | cut -d' ' -f1)
    [[ $hash =~ ^[0-9a-f]{64}$ ]] || { echo 'Invalid uv checksum.' >&2; exit 1; }
    echo "$hash  $work/uv.tar.gz" | shasum -a 256 -c -
    tar -xzf "$work/uv.tar.gz" -C "$work" --strip-components 1 uv-aarch64-apple-darwin/uv
    mv "$work/uv" "$cache/uv"
fi
install -m 755 "$cache/uv" "$res/uv"
lipo -verify_arch arm64 "$res/uv"
lipo -verify_arch arm64 "$app/Contents/MacOS/Maju"
# The app copies the server again whenever this changes.
(cd "$res" && find brain skills -type f -print0 | sort -z | xargs -0 shasum -a 256 | shasum -a 256 | cut -c1-16) > "$res/BUILD"

identity=${MAJU_SIGN_IDENTITY:--}
flags=(--force --sign "$identity")
[[ $identity == "Developer ID"* ]] && flags+=(--options runtime --timestamp)
codesign "${flags[@]}" "$res/uv"
codesign "${flags[@]}" "$app"
codesign --verify --deep --strict "$app"

ln -s /Applications "$work/Maju/Applications"
hdiutil create -quiet -volname Maju -srcfolder "$work/Maju" -fs HFS+ -format UDZO "$work/Maju.dmg"
if [[ $identity == "Developer ID"* ]]; then
    codesign --timestamp --sign "$identity" "$work/Maju.dmg"
    xcrun notarytool submit "$work/Maju.dmg" --keychain-profile "${MAJU_NOTARY_PROFILE:?}" --wait
    xcrun stapler staple "$work/Maju.dmg"
else
    echo "Signed ad hoc. macOS will ask people to allow it in System Settings." >&2
fi
hdiutil verify -quiet "$work/Maju.dmg"
cmp "$res/phone/Maju.apk" dist/Maju.apk
if [[ -e dist/Maju.app ]]; then mv dist/Maju.app "$work/previous"; fi
if ! mv "$app" dist/Maju.app; then
    trap - EXIT
    echo "Could not replace dist/Maju.app. Build files retained in $work." >&2
    exit 1
fi
mv -f "$work/Maju.dmg" dist/Maju.dmg
release_checksums dist
ls -lh dist/Maju.dmg dist/Maju.apk dist/SHA256SUMS.txt
