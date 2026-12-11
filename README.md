# Streaming Platform — One-click gift apps

Streaming Platform is a personal media player for videos you own or are authorized to use. It can play local videos from an external disk on a PC, on an HDMI-connected TV, or through a Smart TV browser on your local Wi-Fi network.

## Download a no-Python app for your computer

Open the [Releases page](https://github.com/AleCrocetta/Streaming-Platform/releases) and download the archive for your device:

- **Windows:** `StreamingPlatform-Windows.zip` (includes `StreamingPlatform.exe`)
- **Mac with Intel processor:** `StreamingPlatform-macOS-Intel.zip` (includes `StreamingPlatform.app`)
- **Mac with Apple Silicon (M1/M2/M3/M4 and newer):** `StreamingPlatform-macOS-AppleSilicon.zip` (includes `StreamingPlatform.app`)

Extract the archive to your hard disk. Double-click **StreamingPlatform.exe** or **StreamingPlatform.app**. The first-time wizard guides the recipient, explains their operating system, asks if this is their first visit, and offers a tutorial. **Python and the required Python modules are built into the app.** No dependency downloads are necessary.

Copy your personal media into the `Movies/` and `TV-Shows/` folders beside the app. Keep `online.json` there as well. The application stores files created at runtime on the same drive, not inside the compiled application.

### Watching on the TV

- **HDMI:** Connect the PC to the TV by HDMI, mirror the display if needed, and select fullscreen TV mode in the wizard.
- **Wi-Fi:** Select Smart TV mode, keep the computer running, and type the displayed local address in the TV's browser. Both devices must be on the same local network.

The server is meant for a trusted home network only. Do **not** expose port `8765` to the Internet; there is no authentication. Online links in `online.json` must point to content you are allowed to use.

### macOS security notice

The free GitHub Actions build is **not Apple Developer ID signed or notarized**. macOS Gatekeeper may block opening the downloaded app. For recipients, distributing a properly signed and notarized app is recommended. An initial right-click → Open may be possible on supported versions of macOS; follow Apple's current security guidance. Windows may also display SmartScreen warnings for an unsigned executable. Do not instruct recipients to disable security protections.

## Building the apps automatically on GitHub

Open **Actions → Build gift apps → Run workflow** on `main` to build Windows, Mac Intel and Mac Apple Silicon packages. Find them under the workflow run's **Artifacts** section. This manual build does **not** create a Release.

To publish a version that the packaged app can detect:

1. Update `scripts/version.txt` (currently `1.2.0`), commit all changes to `main`.
2. Create and push a new matching tag, e.g. `v1.2.0`.
3. GitHub Actions runs tests and native builds, then publishes three downloadable packages to a GitHub Release.

**Only create the tag after the code is ready.** A tagged release must contain a matching `scripts/version.txt`. Existing tags should not be moved or reused.

## Updates

The compiled app checks for **published GitHub Releases**, so an unbuilt tag does not create a false alert. When a newer binary is available, the wizard offers to open its download page. Close the app and replace only the old executable/app bundle; preserve `Movies/`, `TV-Shows/` and `online.json`. **Compiled app updates are not applied silently or in-place.**

The source version uses `Start-Windows.bat` or `Start-macOS.command` and still requires Python 3.9+. It retains the consent-based source updater and optional first-use `rich` installation. App code and the web UI live under `scripts/` rather than the drive root.

No commercial movies or streaming subscriptions are included.

## Jellyfin streaming integration (optional)

In **Streaming**, select **Open Jellyfin** to access the official Jellyfin web player. Streaming Platform detects a Jellyfin server on the same PC at `http://localhost:8096`. A server on your home LAN can be used by entering its address. Sign in to Jellyfin itself; Streaming Platform never stores Jellyfin passwords or API tokens. Jellyfin is a separate open-source server that streams the movies and series **you own or have permission to access**; it does not supply films or subscriptions.

To set up:
1. Install Jellyfin Server from https://jellyfin.org/downloads/ on the PC that holds your media.
2. Open Jellyfin at `http://localhost:8096` and finish its initial account setup. Add the absolute paths to the `Movies/` and `TV-Shows/` folders as Jellyfin media libraries.
3. In Streaming Platform choose **Streaming → Open Jellyfin**. Log in using your Jellyfin account and play from the official web player.

On **Windows only**, you may instead extract the official **portable Windows Jellyfin server** to `Jellyfin/system/jellyfin.exe` on your external drive. Streaming Platform starts it automatically when you choose to start streaming and stores Jellyfin's own configuration in `Jellyfin/data/`. Jellyfin's files are **not included** in the GitHub source or gift app downloads, and must be obtained separately from Jellyfin's official download pages. The portable Windows server layout follows Jellyfin's official documentation: https://jellyfin.org/docs/general/installation/advanced/manual/

**Catalog** shows local and authorized online links, **Streaming** offers Jellyfin and configured online links, and **Downloads** shows only your saved offline files. Downloads does not download media from online services.

To publish this update to the standalone Windows/macOS apps, rebuild them in GitHub Actions on `main` or create a release tag that matches `scripts/version.txt`.
