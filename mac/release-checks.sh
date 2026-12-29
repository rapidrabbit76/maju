#!/bin/bash

check_phone() {
    local metadata=$1 version=$2 code=$3
    [[ -n $code && $(plutil -extract applicationId raw "$metadata") == dev.yslee.dumdum &&
       $(plutil -extract variantName raw "$metadata") == release &&
       $(plutil -extract elements.0.versionName raw "$metadata") == "$version" &&
       $(plutil -extract elements.0.versionCode raw "$metadata") == "$code" ]]
}

copy_server() {
    local src=$1 dest=$2
    mkdir -p "$dest"/{locales,sdk,web/samples}
    cp -P "$src"/*.py "$dest/"
    cp -P "$src"/sdk/*.py "$dest/sdk/"
    cp -P "$src"/locales/*.json "$dest/locales/"
    cp -P "$src"/web/*.{js,css,html} "$src"/web/{maju.mesh,SO101-LICENSE.txt} "$dest/web/"
    cp -P "$src"/web/samples/*.{zip,html} "$dest/web/samples/"
    [[ -z $(find "$dest" -type l -print) ]] || { echo 'Unexpected symlink in server files.' >&2; return 1; }
}

release_checksums() (
    cd "$1" || return 1
    local sums
    sums=$(mktemp .SHA256SUMS.XXXXXXXX) || return 1
    trap 'rm -f "$sums"' EXIT
    shasum -a 256 Maju.dmg Maju.apk > "$sums" && chmod 644 "$sums" && mv -f "$sums" SHA256SUMS.txt
)
