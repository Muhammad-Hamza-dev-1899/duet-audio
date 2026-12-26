# Launching Duet

Start with an Ubuntu beta and a hosted browser player. The Ubuntu edition addresses system-wide sharing. The web player gives visitors a way to try local playback before installing anything. Keep platform maturity visible on the downloads page.

## Publish the player

1. In your Cloudflare account, open Workers & Pages and create a static site using the dashboard’s asset upload option. Extract `releases/Duet-Web.zip` and upload its contents with `index.html` at the site root. For an existing Pages project, Direct Upload accepts the web assets. Follow the current [Cloudflare deployment guide](https://developers.cloudflare.com/pages/get-started/direct-upload/).
2. Open the assigned HTTPS address in a fresh browser. Play a local file, test sound, check mobile layout, and verify offline reload after initial caching. When updating assets, bump the cache version in `portable/web/worker.js` and rebuild the bundle.
3. Add a custom domain if desired. Publish a short privacy statement covering actual hosting access logs, the local file workflow and browser permissions. Verify it against the chosen host’s configuration.
4. Publish the demo MP4 and a link to the desktop downloads alongside the player. Host only the static web assets on the public site. The desktop control server belongs on loopback on the listener’s own computer.

## Distribute desktop builds

Create a repository or download page under your publisher account. A GitHub Release with a version tag is a practical first distribution channel. Upload the tested platform archives, SHA256SUMS, release notes and demo. Publish a private contact for vulnerability reports. Choose a license for your own code before offering source reuse. Preserve third-party notices.

Test each advertised architecture on its OS with two physical headsets. Record OS version, adapter, codecs, default player, independent volume, reconnection, sleep/wake and output restoration. Promote each platform separately. Use a Windows code-signing identity and a Mac Developer ID plus notarization before broad distribution. [Apple Developer ID](https://developer.apple.com/developer-id/)

## Distribute mobile builds

Use a private Android test track first. Select your permanent application ID, manage a production signing identity, build a store-ready Android App Bundle, complete the listing and privacy declarations, and test on real Samsung and other supported devices. The current APK uses a test key. On Apple hardware, open the iOS project with Xcode, set the bundle ID and team, archive a signed build and test it on devices via TestFlight. Validate two compatible headsets before an App Store submission.

## What the publisher supplies

- Hosting and repository accounts, product name, license choice and a monitored support address.
- Access to physical Windows, Mac, Android and iOS hardware and two compatible sets per test.
- Platform developer accounts and signing credentials under your control. Keep credentials outside source archives.
- Approval of the privacy disclosures, support commitments, screenshots and store copy. State exactly which devices and routing modes were tested.
- An ongoing release process. Check advisories, rerun tests, increment the version, regenerate checksums, verify downloaded artifacts, and retain the last working build for rollback.

No service subscription or payment backend is required for the current product. Publishing a public site, distributing signed native packages and taking store submissions live are owner actions.
