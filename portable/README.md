# Building Duet 2

See [the platform guide](../releases/README.md) for the finished packages and limitations.

- From this directory, use Go 1.26.8 or newer and run `go test ./...`, then `./package.sh` to cross-compile the desktop packages and zip the website. Use `./install-ubuntu.sh` for the current Ubuntu user. The Linux binary requires bridge.py, audio.py and headphones.py in its own directory.
- Run `python3 standalone.py` to embed assets and JavaScript into releases/Duet.html.
- For Android, put aapt2, d8, zip, apksigner and JDK 21 tools on PATH. Set ANDROID_JAR to the SDK android.jar, DUET_KEYSTORE to a private path outside the repo and DUET_KEY_PASSWORD to its password. Use `./android/build.sh`. Keep the key private and reuse it for updates. The supplied test APK is not a store release.
- For iPhone and iPad, see ios/README.md. Bundle the web folder alongside the Swift source and project.yml.
