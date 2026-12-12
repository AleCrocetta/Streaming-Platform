# Streaming Platform v2 (in development)

This document describes the NEW project under `v2/` on the
`redesign/v2` branch. The current v1 application remains unchanged.

**Nothing needs to be downloaded manually right now.** The experimental Gift
Builder can download and stage pinned Jellyfin and FFmpeg archives. Binaries
are not committed to this repository. Native startup, direct-stream decoding and authenticated shutdown passed on all three platforms in run 48963717067. The project is not ready for gift recipients.

Technical decisions, storage risks and developer test commands are documented
in [docs/v2/ARCHITECTURE.md](docs/v2/ARCHITECTURE.md).

The experimental Gift Builder can retrieve official Windows/macOS Jellyfin and
matching Jellyfin-FFmpeg builds, validate the downloads and prepare both
system-specific runtimes on the external drive. No Sonarr/Radarr/Prowlarr/
qBittorrent installation is planned for v2.

## Gift Builder (experimental)

See [Gift Builder documentation](docs/v2/GIFT-BUILDER.md). All six archives are now pinned for verified staging. Native extraction and startup have passed in CI.

## Experimental graphical packages

The **V2 experimental launcher packages** workflow builds a standalone Windows executable and separate Intel/Apple Silicon macOS apps with Python and Tcl/Tk included. Artifacts are experimental, not releases; the packaged binary self-test checks native architecture, Tcl loading and machine identity, not interactive GUI behavior or playback. Runtime files must be staged separately using Gift Builder. macOS bundles contain symbolic links: extract to APFS for now, not exFAT. The app is not notarized. Choose a prepared disposable test folder on the external disk; no valuable data. Profiles remain per device, and media path relocation and physical SQLite durability are not yet verified.
