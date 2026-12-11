# Streaming Platform — Portable PC & TV Streaming

Streaming Platform is a lightweight local web app for **your own videos or videos you are authorized to use**. Run it from an external drive on Windows, macOS, or Linux, and watch on your PC, on a TV connected by HDMI, or on a Smart TV over your local network.

## Quick start

1. Download the project ZIP and extract the contents to an external drive.
2. Copy your video files into `Movies/` and `TV-Shows/`.
3. Run **`Start-Windows.bat`** (Windows), **`Start-macOS.command`** (macOS), or **`./Start-Linux.sh`** (Linux).
4. Select `1` for the PC browser, `2` for **fullscreen HDMI TV mode**, or `3` for **Smart TV access over Wi-Fi/LAN**.
5. Keep the launcher window open while watching. Press Enter in that window to shut down the server.

**Requirements:** Python 3.9+ (with pip) and a web browser. An Internet connection is needed for the initial optional `rich` installation and to check GitHub for updates. Local playback itself works offline.

## First-run dependency setup

The launcher stores the latest compatible versions of packages listed in `requirements.txt` on the external drive, under `_runtime/`. After a successful install it writes `setup-complete.json`. Subsequent launches skip dependency installation until the Python environment or `requirements.txt` changes. If setup fails, the standard launcher menu is still available, and setup will be retried on the next launch.

You can manually refresh dependencies using `Update-Dependencies-Windows.bat`, `Update-Dependencies-macOS.command`, or `python3 bootstrap.py --update` on Linux. Python itself and the browser are not installed automatically.

## Optional updates from GitHub tags

At launch, `updater.py` checks the numeric Git tags in **[AleCrocetta2604/Streaming-Platform](https://github.com/AleCrocetta2604/Streaming-Platform)** and compares them with `version.txt` (initial version: **1**). When a newer version is available, the launcher asks:

```text
*** NEW UPDATE AVAILABLE: 1 -> 2 ***
Would you like to update now? [y/N]:
```

Only when you enter `y` or `yes` does it download the source archive associated with the newer tag. It updates **application files only**, preserving `Movies/`, `TV-Shows/`, `online.json`, and `_runtime/` (including cached dependencies and the successful-setup marker). If offline, it runs the installed version.

### Publishing version 1

Upload the **contents** of this folder to the **repository root** on the `main` branch, excluding personal videos and `_runtime/`. Then create Git tag `1` on the commit containing `version.txt = 1`. The update checker needs a Git tag, not necessarily a GitHub Release.

For subsequent versions:

1. Make your changes on `main` and update `version.txt` (for example to `2`).
2. Commit and push the changes.
3. Create and push a tag with the exact same version (for example `git tag 2 && git push origin 2`).

Do not move or recreate tags that have already been distributed. The app checks numeric version tags such as `1`, `2`, `v1.1`, and `v2.0.3`.

## TV playback options

- **HDMI:** Connect the PC to the TV, mirror the display if needed, and select launcher option `2` to open a fullscreen browser on the PC/TV.
- **Wi-Fi/LAN:** Select option `3` and enter the displayed address (for example `http://192.168.1.20:8765`) in your TV browser. PC and TV must be on the same network.

The default port is `8765`. **Do not expose it directly to the Internet**: this local server does not have authentication.

## Online sources

You can edit `online.json` to add links to authorized content. `mode: "external"` opens the original provider website, while `mode: "video"` attempts to play a browser-compatible direct video URL. This app does not supply commercial films, paid catalog access, or DRM bypasses.

The built-in player does not transcode video: MP4/H.264/AAC and WebM are generally safer choices than unsupported browser codecs.

## Troubleshooting

See `README.txt` for detailed Windows, macOS, Linux, HDMI, network, and updater instructions.
