#!/bin/sh
# Install this copy for the current desktop user only.
set -eu
cd -- "$(dirname -- "$0")"
for component in pw-dump pw-metadata pw-cli pw-play wpctl setpriv gnome-control-center; do
    if ! command -v "$component" >/dev/null; then
        echo "Missing $component. See README.md for Ubuntu dependencies." >&2
        exit 1
    fi
done
/usr/bin/python3 -c 'import gi; gi.require_version("Gtk", "4.0"); from gi.repository import Gtk'

data="${XDG_DATA_HOME:-$HOME/.local/share}"
app="$data/duet-audio"
desktop="$data/applications/io.local.Duet.desktop"
icons="$data/icons/hicolor/scalable/apps"
mkdir -p "$app/assets" "$data/applications" "$icons"
install -m 755 duet.py "$app"
install -m 644 audio.py headphones.py "$app"
install -m 644 assets/duet.svg assets/listen.svg assets/style.css "$app/assets"
install -m 644 assets/duet.svg "$icons/io.local.Duet.svg"
cat > "$desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Duet
GenericName=Bluetooth Audio Sharing
Comment=Play laptop audio on two pairs of Bluetooth headphones
Exec="$app/duet.py"
Icon=io.local.Duet
Terminal=false
Categories=AudioVideo;Audio;
Keywords=Bluetooth;Headphones;Music;Dual;Sound;
StartupNotify=true
EOF
if command -v desktop-file-validate >/dev/null; then
    desktop-file-validate "$desktop"
fi
printf 'Duet installed in %s\n' "$app"
