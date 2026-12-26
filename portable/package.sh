#!/bin/bash
set -eu
cd "$(dirname "$0")"
export CGO_ENABLED=0
out="$(cd .. && pwd)/releases"
mkdir -p "$out"
stage=$(mktemp -d)
jobs=()
for target in windows-amd64 windows-arm64 darwin-arm64 darwin-amd64 linux-amd64 linux-arm64; do
  (
  export GOOS=${target%-*} GOARCH=${target#*-}
  dest="$stage/$target"
  mkdir -p "$dest"
  cp NOTICE.txt "$dest/"
  flags="-s -w"
  bin="$dest/Duet"
  case "$GOOS" in
   darwin)
     mkdir -p "$dest/Duet.app/Contents/MacOS"
     bin="$dest/Duet.app/Contents/MacOS/Duet"
     cat > "$dest/Duet.app/Contents/Info.plist" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Duet</string>
<key>CFBundleIdentifier</key><string>local.duet.listen</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleExecutable</key><string>Duet</string>
<key>CFBundleVersion</key><string>2</string>
<key>CFBundleShortVersionString</key><string>2.0</string>
<key>LSUIElement</key><true/>
</dict></plist>
XML
     name=Mac;;
   windows) bin="$bin.exe";flags="$flags -H=windowsgui"; name=Windows;;
   linux) cp bridge.py ../audio.py ../headphones.py "$dest/"; name=Linux;;
  esac
  go build -p 3 -buildvcs=false -trimpath -ldflags="$flags" -o "$bin" .
  cd "$dest"
  zip -q -r "$out/Duet-$name-$GOARCH.zip" .
  echo "Done $target"
  ) &
  jobs+=("$!")
done
failed=0
for job in "${jobs[@]}"; do wait "$job" || failed=1; done
if (( failed )); then exit 1; fi
(cd web && zip -qr "$out/Duet-Web.zip" .)
