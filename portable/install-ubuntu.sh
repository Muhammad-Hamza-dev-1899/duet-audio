#!/bin/sh
set -eu
cd "$(dirname "$0")"
case "$(uname -m)" in
  x86_64) arch=amd64 ;;
  aarch64) arch=arm64 ;;
  *) echo 'Unsupported processor'; exit 1 ;;
esac
data="${XDG_DATA_HOME:-$HOME/.local/share}"
dest="$data/duet-portable"
mkdir -p "$dest" "$data/applications"
unzip -oq "../releases/Duet-Linux-$arch.zip" -d "$dest"
chmod +x "$dest/Duet"
install -m644 web/duet.svg "$dest/duet.svg"
cat > "$data/applications/local.duet.Portable.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Duet 2
GenericName=Dual headphone audio
Comment=Share music and videos with two listeners
Exec="$dest/Duet"
Icon=$dest/duet.svg
Terminal=false
Categories=AudioVideo;Audio;
Keywords=Bluetooth;Headphones;Sound;
EOF
desktop-file-validate "$data/applications/local.duet.Portable.desktop"
