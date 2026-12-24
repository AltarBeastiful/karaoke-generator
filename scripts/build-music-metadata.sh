#!/bin/sh
# Rebuilds the tag reader of the upload form (karaoke/pages/vendor/music-metadata.js). The app itself has no
# build step: the result is committed. After a new version, update music-metadata.LICENSES.txt beside it.
set -e
out="$(cd "$(dirname "$0")/.." && pwd)/karaoke/pages/vendor/music-metadata.js"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
npm init -y >/dev/null
npm install music-metadata@13.6.7 esbuild@0 >/dev/null
echo "export {parseBlob} from 'music-metadata';" > entry.js
npx esbuild entry.js --bundle --minify --format=esm --platform=browser --target=es2022 --outfile="$out"
