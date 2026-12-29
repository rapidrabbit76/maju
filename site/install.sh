#!/bin/bash
# Requires a public Maju release with Maju.dmg and SHA256SUMS.txt.
# Review the script before running it: bash site/install.sh
set -euo pipefail

fail() { echo "Maju: $1" >&2; exit 1; }

verify_download() (
    cd "$1" || return 1
    local expected actual
    expected=$(awk '/  Maju[.]dmg$/ { print }' sums) || return 1
    actual=$(shasum -a 256 Maju.dmg) || return 1
    [[ -n $actual && $expected == "$actual" ]]
)

app_version() {
    local info=$1/Contents/Info.plist
    [[ ! -L $1 && -f $1/Contents/MacOS/Maju && -x $1/Contents/MacOS/Maju && ! -L $1/Contents/MacOS/Maju ]] || return 1
    [[ $(plutil -extract CFBundleIdentifier raw "$info") == dev.yslee.dumdum ]] || return 1
    [[ $(plutil -extract CFBundleExecutable raw "$info") == Maju ]] || return 1
    plutil -extract CFBundleShortVersionString raw -expect string "$info"
}

check_version() {
    local pattern='^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$'
    [[ $1 =~ $pattern && $2 =~ $pattern ]] || return 1
    [[ $(printf '%s\n' "$1" "$2" | sort -V | tail -1) == "$1" ]]
}

cleanup() {
    if [[ -n $2 && ! -e $2/previous ]]; then rm -rf "$2"; fi
    if [[ -d $1/disk ]]; then hdiutil detach -quiet "$1/disk" || return; fi
    rm -rf "$1"
}

check_stopped() {
    if pgrep -qf '/[^/]*\.app/Contents/MacOS/(Maju|DumDum)( |$)'; then
        fail "Maju or DumDum is running. Choose 'Lower the arm and quit' in the menu bar, then run this again."
    else
        [[ $? == 1 ]] || fail "could not check whether Maju is running."
    fi
}

replace_app() {
    local stage=$1 target=$2
    if [[ -e $target || -L $target ]]; then
        mv "$target" "$stage/previous" || return 1
    fi
    if [[ -e $target || -L $target ]] || ! mv "$stage/Maju.app" "$target"; then
        if [[ -d $stage/previous ]]; then
            if [[ -e $target || -L $target ]] || ! mv "$stage/previous" "$target"; then
                echo "Previous app saved in $stage/previous" >&2
            fi
        fi
        return 1
    fi
    rm -rf "$stage/previous"
}

main() (
    local base=${MAJU_FROM:-https://github.com/rapidrabbit76/maju/releases/latest/download}
    local apps=${MAJU_TO:-/Applications} work stage='' target version previous
    local curl_opts=(-q -gfsSL --proto '=https' --connect-timeout 10 --retry 3)

    [[ $(uname -s) == Darwin && $(sysctl -n hw.optional.arm64 2>/dev/null) == 1 ]] || fail "this needs a Mac with Apple silicon."
    [[ $(sw_vers -productVersion | cut -d. -f1) -ge 14 ]] || fail "this needs macOS 14 or later."
    if [[ -z ${MAJU_TO:-} && ! -w $apps ]]; then
        apps=$HOME/Applications
        mkdir -p "$apps"
    fi
    [[ $apps == /* && -d $apps && -w $apps ]] || fail "choose a writable Applications folder."
    target=$apps/Maju.app
    # Replacing a running app would leave the arm up with nobody watching it.
    check_stopped

    work=$(mktemp -d)
    trap 'cleanup "$work" "$stage"' EXIT
    echo "Downloading Maju..."
    curl "${curl_opts[@]}" --max-time 30 --url "$base/SHA256SUMS.txt" -o "$work/sums" || fail "cannot reach a public Maju release."
    grep -Eq '^[0-9a-f]{64}  Maju[.]dmg$' "$work/sums" || fail "this release has no checksum for Maju.dmg. Older DumDum releases are unsupported."
    curl "${curl_opts[@]}" --max-time 900 --url "$base/Maju.dmg" -o "$work/Maju.dmg" || fail "Maju.dmg is unavailable."
    verify_download "$work" || fail "Maju.dmg failed its SHA-256 check."

    hdiutil attach -quiet -nobrowse -readonly -mountpoint "$work/disk" "$work/Maju.dmg"
    stage=$(mktemp -d "$apps/.Maju.XXXXXXXX")
    ditto "$work/disk/Maju.app" "$stage/Maju.app"
    version=$(app_version "$stage/Maju.app") || fail "the disk image does not contain Maju."
    check_version "$version" 0.0.4 || fail "this is not a supported Maju release."
    codesign --verify --deep --strict --architecture arm64 "$stage/Maju.app" || fail "the app is damaged or incompatible."
    check_stopped
    if [[ -e $target || -L $target ]]; then
        previous=$(app_version "$target") || fail "refusing to replace an unrecognized app at $target."
        check_version "$version" "$previous" || fail "refusing to downgrade Maju."
    fi
    replace_app "$stage" "$target" || fail "could not put the new app in place."
    echo "Installed $target"
    [[ -n ${MAJU_NO_OPEN:-} ]] || open "$target"
)

if [[ ${BASH_SOURCE[0]:-$0} == "$0" ]]; then main; fi
