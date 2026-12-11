# Streaming Platform v2 (in development)

This document describes the NEW project under `v2/` on the
`redesign/v2` branch. The current v1 application remains unchanged.

**Nothing needs to be downloaded manually right now.** The current foundation
creates a safe folder structure and reports missing Jellyfin components.
It does not contain Jellyfin binaries, does not start a media server, and is
not ready for gift recipients.

Technical decisions, storage risks and developer test commands are documented
in [docs/v2/ARCHITECTURE.md](docs/v2/ARCHITECTURE.md).

The planned Gift Builder will retrieve official Windows/macOS Jellyfin and
matching Jellyfin-FFmpeg builds, validate the downloads and prepare both
system-specific runtimes on the external drive. No Sonarr/Radarr/Prowlarr/
qBittorrent installation is planned for v2.

## Gift Builder (experimental)

See [Gift Builder documentation](docs/v2/GIFT-BUILDER.md). Verified FFmpeg archive staging is available; complete Jellyfin Server staging is not yet available.
