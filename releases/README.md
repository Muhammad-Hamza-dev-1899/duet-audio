# Duet 2 builds

On Ubuntu, run `portable/install-ubuntu.sh`, then search Applications for **Duet 2**. If the original Duet app is currently sharing, stop that session before starting another.

## Desktop

Extract the complete zip and run Duet. Choose amd64 for Intel or AMD 64-bit processors, arm64 for Apple silicon or Windows on Arm. Linux arm64 also requires the Ubuntu audio stack described below.

1. Connect the two headphones in Bluetooth settings.
2. Choose the two outputs in Duet and select **Start sharing**. On Windows, set the first pair as the Windows default first. The second selector chooses the recipient. Check the names before starting, since speakers and wired outputs can appear too.
3. Use the individual sliders or ± buttons, then **Test sound**. Keep the control tab open while listening. Audio files and video files can also be opened directly in Duet.
4. Use **Stop sharing** before closing. Once the last tab disconnects, the desktop helper normally exits after ten seconds.

The desktop interface runs in your browser using a temporary local address. No account or external server is needed. Reopen it from the application, since that address changes.

- **Ubuntu** uses PipeWire, WirePlumber, BlueZ, GNOME Settings, system Python 3 with PyGObject, and setpriv. Keep the companion Python files beside the executable. Tested on Ubuntu 26.04 with simulated headsets and the existing PipeWire engine. The original engine was also checked with two physical headsets.
- **Windows** mirrors the shared default mix using [WASAPI loopback](https://learn.microsoft.com/en-us/windows/win32/coreaudio/loopback-recording). Protected media, exclusive mode or an explicitly selected application output may bypass sharing. One headset may lag slightly.
- **macOS** requests a temporary [multi-output device](https://support.apple.com/en-hk/guide/audio-midi-setup/ams7c093f372/mac) and restores the earlier default when you stop. Some devices only support hardware volume control.

Windows and Mac builds are experimental. Their formats were checked on Linux, and they still need testing on those operating systems. They lack publisher signing and Apple notarization, so the operating system may block them. No build guarantees perfect synchronization or adds support to a Bluetooth adapter that cannot maintain both connections.

## Phones, tablets and browsers

**Duet-Android.apk** is a locally test-signed Android 8+ package. It plays files you choose, shows detected Bluetooth media outputs, opens Bluetooth settings and the volume panel, and includes a test chime. Its APK signature was verified. Android hardware playback has not been tested.

**Duet-iOS-source.zip** is an iPhone/iPad source project. Its README covers XcodeGen, Xcode and signing. It has not been compiled or tested on iOS.

The phone apps use the operating system for dual routing and individual volume. Start sharing in the system panel, then use the Duet player or another media app.

- [Samsung Galaxy Dual Audio](https://www.samsung.com/us/support/answer/ANS10003436/) uses **Media output** in Quick Settings. Select both connected pairs.
- [Apple Audio Sharing](https://support.apple.com/en-gb/guide/beats/devbb3350239/26/web/26) needs supported devices and compatible AirPods or Beats. Use **Share Audio** in Control Center.
- [Pixel audio sharing](https://support.google.com/pixelphone/answer/16483797?hl=en) needs a supported phone and LE Audio headphones. Check **Bluetooth → Share audio**.

**Duet.html** opens directly in compatible browsers. **Duet-Web.zip** is the installable web version for deployment on HTTPS. It has not been published. For iPhone, use Safari with the hosted version or build the iOS project. Opening an HTML attachment in a file preview may not run the app.

Browser mode uses the system route. In browsers supporting [output selection](https://developer.mozilla.org/en-US/docs/Web/API/HTMLMediaElement/setSinkId), the optional two-output mode sends files played inside Duet to distinct outputs. It can require permission to enumerate audio devices. If microphone access is needed, Duet asks first and stops those tracks immediately. Only the desktop apps route other applications directly.

The desktop and mobile previews show simulated devices and browser layouts. They are not evidence of playback on physical phones.
