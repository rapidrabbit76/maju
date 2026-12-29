#!/bin/bash
# Offline fixtures only. Never run the installer or packaging entry points.
set -euo pipefail
cd "$(dirname "$0")/.."
source site/install.sh

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
fail_test() { echo "Unexpected success: $*" >&2; exit 1; }

printf 'fixture\n' > "$tmp/Maju.dmg"
line=$(cd "$tmp" && shasum -a 256 Maju.dmg)
printf '%s\n' "$line" > "$tmp/sums"
verify_download "$tmp"
for bad in "${line/Maju/DumDum}" "${line/Maju.dmg/MajuXdmg}" "${line/  /}" "$line"$'\n'"$line"; do
    printf '%s\n' "$bad" > "$tmp/sums"
    if verify_download "$tmp"; then fail_test "$bad"; fi
done
printf '%s\n' "$line" > "$tmp/sums"
printf 'corrupt\n' >> "$tmp/Maju.dmg"
if verify_download "$tmp"; then fail_test checksum; fi

mkdir -p "$tmp/bundle/Contents/MacOS"
cp mac/Info.plist "$tmp/bundle/Contents/Info.plist"
touch "$tmp/bundle/Contents/MacOS/Maju"
chmod +x "$tmp/bundle/Contents/MacOS/Maju"
version=$(app_version "$tmp/bundle")
[[ -n $version ]]
ln -s bundle "$tmp/link"
if app_version "$tmp/link"; then fail_test symlink; fi
plutil -replace CFBundleExecutable -string DumDum "$tmp/bundle/Contents/Info.plist"
if app_version "$tmp/bundle"; then fail_test legacy; fi
if check_version 0.0.3 0.0.4; then fail_test downgrade; fi
check_version 0.0.10 0.0.9

mkdir "$tmp/previous" "$tmp/stage"
touch "$tmp/previous/original"
if replace_app "$tmp/stage" "$tmp/previous" 2>/dev/null; then fail_test missing; fi
[[ -f $tmp/previous/original ]]

source mac/release-checks.sh
copy_server brain/maju "$tmp/server"
[[ -f $tmp/server/web/maju.mesh && -f $tmp/server/web/SO101-LICENSE.txt && -f $tmp/server/server.py ]]
touch "$tmp/server/.env" "$tmp/server/private.json" "$tmp/server/web/.DS_Store"
copy_server "$tmp/server" "$tmp/clean"
[[ ! -e $tmp/clean/.env && ! -e $tmp/clean/private.json && ! -e $tmp/clean/web/.DS_Store ]]
ln -s .env "$tmp/server/linked.py"
if copy_server "$tmp/server" "$tmp/reject" 2>/dev/null; then fail_test linked; fi
printf '%s\n' '{"applicationId":"dev.yslee.dumdum","variantName":"release","elements":[{"versionName":"0.0.4","versionCode":22}]}' > "$tmp/metadata.json"
check_phone "$tmp/metadata.json" 0.0.4 22
if check_phone "$tmp/metadata.json" 0.0.5 22; then fail_test stale; fi
if check_phone "$tmp/metadata.json" 0.0.4 23; then fail_test code; fi
printf 'phone\n' > "$tmp/Maju.apk"
release_checksums "$tmp"
cp "$tmp/SHA256SUMS.txt" "$tmp/sums"
verify_download "$tmp"
(cd "$tmp" && shasum -a 256 -c SHA256SUMS.txt)
echo 'Release checks passed.'
