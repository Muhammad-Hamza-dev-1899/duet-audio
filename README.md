# Duet

Duet lets two people watch a video or listen to music on one computer using their own headphones. Each listener can choose a comfortable volume. On Ubuntu, Duet combines the two Bluetooth outputs and makes the shared pair the system playback destination. A browser or video player using the system default follows that route.

[Watch the 17-second product demo](docs/duet-demo.mp4) · [Get a build](releases/) · [Launch guide](docs/LAUNCH.md)

[![Duet sharing audio with separate volume controls for two simulated headsets](releases/Desktop-preview.png)](docs/duet-demo.mp4)

The captioned demo uses the desktop interface with two simulated headphones. It shows device selection, starting a session, adjusting one listener’s volume, testing the route and stopping. The video is silent.

## Try it on Ubuntu

```sh
git clone https://github.com/Muhammad-Hamza-dev-1899/duet-audio.git
cd duet-audio
./portable/install-ubuntu.sh
```

1. Turn on both headphones and pair them in Ubuntu Bluetooth settings.
2. Open **Duet 2** from Applications. To run the portable build without installing it, extract the entire Linux zip and open `Duet` from the extracted folder.
3. Choose one headset for each listener and click **Connect & share** or **Start sharing**. Select **Test sound**, then play a video normally.
4. Adjust either listener’s slider or use **+** and **−**. Keep the control tab open during playback.
5. Click **Stop sharing** to release the temporary route. Duet restores the earlier Ubuntu output preference unless the user has selected a new output.

Ubuntu needs a Bluetooth adapter that can maintain both connections, BlueZ, PipeWire with the combine-stream module, WirePlumber, system Python 3 with PyGObject, and the PipeWire command-line tools. The settings shortcut targets GNOME. The original GTK edition remains available through `./duet.py` or `./install.sh`. End its sharing session before starting Duet 2.

## Choose an edition

| Device | Playback behavior | Release status |
|---|---|---|
| Ubuntu x64 | System audio to two Bluetooth sinks with independent volume | Desktop UI and routing tested with simulated devices. Original routing engine also verified with two physical headsets. |
| Linux ARM64 | Same backend and dependencies | Cross-compiled. Hardware validation pending. |
| Windows x64 / ARM64 | Set the first headset as the Windows default. Duet mirrors its shared-mode mix to the second output using WASAPI loopback. | Experimental, unsigned builds. Hardware validation pending. |
| Mac, Intel / Apple silicon | Duet requests a Core Audio multi-output device. Hardware volume buttons may be needed on fixed-volume outputs. | Experimental builds. Hardware validation, Developer ID signing and notarization pending. |
| Android 8+ / Samsung | Local player, chime and shortcuts. Select both devices and adjust their levels in the phone’s supported audio-sharing panel. | Test-signed APK. Physical-device validation pending. |
| iPhone / iPad | Player and system route picker. Use Apple Share Audio with compatible devices and headsets. | Xcode source project. Compilation, signing and device tests pending. |
| Browser | Local media player. Compatible browsers can send the file to two selectable outputs. | Standalone HTML and static HTTPS web bundle. Browser and device support varies. |

The [platform guide](releases/README.md) includes installation details and links to device compatibility information.

## How playback works

The Duet 2 desktop executable opens a local control page and owns the session. Ubuntu uses a Python bridge to BlueZ and PipeWire. Windows mirrors the primary output, and macOS creates a temporary combined output. The browser handles controls and optional local media playback. Desktop audio samples stay on the device.

In browser-only mode the user chooses a file or test chime. Output discovery can require microphone permission on some browsers. Duet explains the request and stops the temporary microphone track after device enumeration. Phone editions rely on the operating system for simultaneous Bluetooth playback.

## Troubleshooting

- **One listener hears silence.** Check the two names, individual levels, mute state, headset hardware volume and master volume. Use **Test sound** to distinguish a routing problem from a player problem.
- **A video still uses the speakers.** Choose the system default in the video player. Exclusive or protected playback and explicitly pinned application outputs may bypass mirroring.
- **A headset disconnects.** Turn it on, release its connection to another phone, and use **Reconnect** where available. Restart sharing after a Bluetooth profile change.
- **The listeners hear different timing.** Bluetooth codecs and headset buffers introduce delay. Stereo playback and the laptop microphone can help avoid headset call mode. Exact synchronization is device-dependent.
- **The desktop control tab stopped responding.** Reopen the desktop application to obtain a fresh local session URL.

## Build and verify

| Location | Purpose |
|---|---|
| `portable/` | Go desktop launcher, platform backends and packaging |
| `portable/web/` | Responsive player, desktop controls and offline web assets |
| `portable/android/`, `portable/ios/` | Mobile wrappers, build scripts and signing instructions |
| `audio.py`, `headphones.py` | Linux routing and Bluetooth device discovery |
| `tests/` | Device selection, isolated audio playback and packaged HTTP boundary checks |
| `releases/` | Platform builds, checksums, screenshots and compatibility notes |

From the repository root:

```sh
/usr/bin/python3 -m unittest discover -s tests
(cd portable && go test -buildvcs=false ./... && go vet -buildvcs=false ./...)
(cd releases && sha256sum -c SHA256SUMS)
```

On Ubuntu x64, run `python3 tests/check_desktop_release.py` to exercise the packaged server with a dummy audio bridge. For real PipeWire processing with private virtual outputs, run `dbus-run-session -- /usr/bin/python3 tests/playback.py` with FFmpeg and mpv installed. See the [build instructions](portable/README.md) for platform packages.

## Reporting a problem

Open an [issue](https://github.com/Muhammad-Hamza-dev-1899/duet-audio/issues). Include the Duet edition, OS version, two headset models, which listener heard audio, and whether the test chime worked. Keep local session URLs, Bluetooth addresses, recordings and signing keys out of public reports.

## License

You may install and run Duet unchanged. Modifying or redistributing it requires prior written permission. See the [license](LICENSE). Earlier MIT releases retain their original terms.

 The desktop builds contain third-party Go packages under their own licenses, listed in [NOTICE.txt](portable/NOTICE.txt).
