# Streaming Platform v2 (in development)

This document describes the NEW project under `v2/` on the
`redesign/v2` branch. The current v1 application remains unchanged.

**Nothing needs to be downloaded manually right now.** The experimental Gift
Builder can download and stage pinned Jellyfin and FFmpeg archives. Binaries
are not committed to this repository. Real native startup and playback tests
are still required; the project is not ready for gift recipients.

Technical decisions, storage risks and developer test commands are documented
in [docs/v2/ARCHITECTURE.md](docs/v2/ARCHITECTURE.md).

The experimental Gift Builder can retrieve official Windows/macOS Jellyfin and
matching Jellyfin-FFmpeg builds, validate the downloads and prepare both
system-specific runtimes on the external drive. No Sonarr/Radarr/Prowlarr/
qBittorrent installation is planned for v2.

## Gift Builder (experimental)

See [Gift Builder documentation](docs/v2/GIFT-BUILDER.md). All six archives are now pinned for verified staging. Real extraction and startup still need verification.
