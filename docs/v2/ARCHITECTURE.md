# Streaming Platform v2 — Portable foundation

Status: **experimental**, NOT ready to give as a gift. The current v1 files
are preserved unchanged; all new implementation lives in `v2/`.

## Scope

- A single external drive holds movies, TV, metadata, Jellyfin state, and backups.
- An automatic launcher will select the Windows x64, macOS Intel, or macOS
  Apple Silicon runtime. Recipients should not need Python or Terminal.
- Jellyfin Server and compatible FFmpeg distributions will be obtained from
  official releases, verified and staged by a future Gift Builder.
- Initial user account is created privately during recipient setup;
  credentials are never bundled or shared.
- Sonarr, Radarr, Prowlarr and qBittorrent are **out of scope** for v2.
- An Italian online discovery catalog, provider links and a Netflix-style
  Jellyfin Web theme will follow *after* Jellyfin playback works.

## Proposed logical drive layout

```text
STREAMING-PLATFORM/
  Start on Windows.exe                   [future]
  Start on macOS.app                     [future]
  Media/{Movies,TV-Shows,Downloads,Imports}/
  System/Jellyfin/{windows-x64,macos-x64,macos-arm64}/
  System/FFmpeg/{windows-x64,macos-x64,macos-arm64}/
  System/{Web,Themes}/
  Data/Profiles/<target-and-device-id>/{config,data,cache,logs}/
  Data/{Preferences,Manifests}/
  Backups/
  .streaming-platform.json
```

Creating the folder structure **does not install Jellyfin**.
Existing files are never deleted or overwritten by the foundation.

## Storage design risk and release gate

The user wants all persistent Jellyfin state on the external disk. We will
not silently put the database in the computer's application data directory.
exFAT can store cross-platform media, but SQLite database reliability and
locking must be validated on the actual disk and OS combinations. Profiles
are isolated by target and device identifier to prevent Windows/macOS from
sharing a live SQLite database. This alone does NOT prove exFAT safe for
Jellyfin databases.

If the exFAT database test fails, evaluate physically separate filesystem
volumes (exFAT media; NTFS Windows data; APFS macOS data). Both solutions
must keep persistent state on the external physical disk.

An unsigned macOS executable may be rejected by Gatekeeper. We need a
properly prepared app bundle, signatures/notarization and testing on a
clean Mac before gift-ready release.

## Current development API

From a developer checkout (Python 3.12):

```sh
python -m unittest discover -s tests -v
python -m v2.cli --root /path/to/EMPTY-TEST-FOLDER --prepare
python -m v2.cli --root /path/to/EMPTY-TEST-FOLDER
```

The `--prepare` operation intentionally refuses nonempty folders unless
`--allow-nonempty` is given. That switch only permits adding v2 directories;
it **does not** delete any existing files.

No end-user actions are required at this stage.

## Next implementation milestones

1. Official Jellyfin/FFmpeg artifact manifest with pinned compatible versions,
   checksum and platform mapping, followed by verified Gift Builder staging.
2. Runtime lifecycle and health checks, Jellyfin initial user configuration,
   playback tests and safe shutdown.
3. Storage integration tests on external drive in Windows/macOS, including
   forced interruption recovery, locking and database integrity.
4. Sign and notarize the macOS app and test the gift on clean computers.
5. Cinematic Jellyfin UI, online catalog, permitted downloads, and recovery.

Never mark an empty runtime directory as a successful Jellyfin install.
