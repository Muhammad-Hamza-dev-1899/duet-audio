#!/bin/sh
# Build with a local Android SDK, a JDK and a private test signing key.
set -eu
cd "$(dirname "$0")"
: "${ANDROID_JAR:?Set ANDROID_JAR to the Android platform android.jar}"
: "${DUET_KEYSTORE:?Set DUET_KEYSTORE to a private keystore path outside the source tree}"
: "${DUET_KEY_PASSWORD:?Set DUET_KEY_PASSWORD to the local signing password}"
tmp=$(mktemp -d)
mkdir -p "$tmp/res/drawable-nodpi" "$tmp/classes" ../../releases
cp ../web/icon-192.png "$tmp/res/drawable-nodpi/duet.png"
aapt2 compile --dir "$tmp/res" -o "$tmp/icons.zip"
aapt2 link -o "$tmp/duet.apk" -I "$ANDROID_JAR" --manifest AndroidManifest.xml -A ../web "$tmp/icons.zip"
javac --release 8 -classpath "$ANDROID_JAR" -d "$tmp/classes" MainActivity.java
d8 --lib "$ANDROID_JAR" --min-api 26 --output "$tmp" "$tmp"/classes/local/duet/listen/*.class
(cd "$tmp" && zip -q duet.apk classes.dex)
if [ ! -f "$DUET_KEYSTORE" ]; then
    keytool -genkeypair -alias duet -keyalg RSA -keysize 3072 -validity 3650 -dname "CN=Duet Local Test" -keystore "$DUET_KEYSTORE" -storepass:env DUET_KEY_PASSWORD -keypass:env DUET_KEY_PASSWORD
fi
apksigner sign --ks "$DUET_KEYSTORE" --ks-pass env:DUET_KEY_PASSWORD --out ../../releases/Duet-Android.apk "$tmp/duet.apk"
apksigner verify --verbose ../../releases/Duet-Android.apk
