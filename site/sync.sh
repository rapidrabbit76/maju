#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
sed '1c\
// Generated from brain/maju/web/face.js by site/sync.sh.
s/^export //' ../brain/maju/web/face.js > face.js
mkdir -p samples
for name in eyes full dice focus pronounce lab; do
    cp "../brain/maju/web/samples/$name.zip" samples/
done
