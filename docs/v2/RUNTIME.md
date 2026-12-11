# Jellyfin runtime lifecycle (experimental)

The module `v2/runtime.py` is the foundation of the future one-click launcher.

- Finds one staged Jellyfin executable for a selected platform; requires a matching Gift Builder receipt.
- Creates a per-device profile on the external drive, with Jellyfin data, config, cache and logs kept there.
- Uses Jellyfin's command-line options `--datadir`, `--configdir`, `--cachedir` and `--logdir`.
- Probes the local port 8096, refuses to start over an already running Jellyfin, starts a managed process and stops only the process it created.
- Tests use mocks; there has been **no real Jellyfin server startup**.

Still needed: verified Jellyfin Server archives for all operating systems, installation workflow, first-run account creation, media libraries, FFmpeg configuration, port collision handling, database durability tests, signed macOS packaging, GUI, and actual playback verification.

Official server path documentation: https://jellyfin.org/docs/general/administration/configuration/
